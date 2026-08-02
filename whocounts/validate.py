"""Score the definitions — then decide whether the score is allowed to be shown.

The arithmetic here is ordinary. The part that matters is `assess`, which runs
the fitness gates first and, when any of them fails, returns a result whose
validity fields are None rather than numbers. Suppressing a number you are able
to compute feels wrong until you notice that publishing it is how the field got
here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import duckdb

from . import codesets, datasets, fitness, icd, phenotypes
from .fitness import FitnessReport, Verdict


def vintage_gate(manifest: datasets.DatasetManifest,
                 pinned_fy: int | None = None) -> fitness.GateResult:
    """G5 for a published dataset.

    A dataset whose claims are not ICD-10-CM cannot have an ICD-10-CM code set
    checked against it at all, so the gate reports the code system rather than
    pretending to compare vintages.
    """
    if not manifest.code_system.startswith("ICD-10"):
        return fitness.GateResult(
            gate="G5",
            title="Code set is pinned to an ICD-10-CM vintage",
            verdict=Verdict.FAIL,
            measured=f"claims are coded in {manifest.code_system}, "
                     f"not ICD-10-CM",
            why_it_matters=("A phenotype is only transferable to claims coded "
                            "the same way. Work done against a retired or "
                            "non-billing code system does not carry over to a "
                            "claim submitted today, however sound it is."),
            evidence=manifest.code_system_retired,
        )
    drift = icd.prefix_drift(codesets.DIABETES_ICD10.prefixes, 2025, 2026)
    note = (f"the same prefix pattern drifts FY2025 → FY2026: "
            f"{drift.describe()}" if drift else "")
    return fitness.gate_code_vintage(
        pinned_fy, manifest.data_start, manifest.data_end,
        drift_note=note, pattern_based=pinned_fy is None)


# The present-data window is measured under FY2022, so the code set is pinned
# there. Pinning is what makes G5 answerable rather than automatically failed.
PINNED_FY: dict[str, int | None] = {"rif": 2022, "desynpuf": None}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval — behaves at the extremes where normal-approx does not."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


@dataclass
class CohortResult:
    """One phenotype, run. Validity fields are None when the gates blocked them."""

    phenotype: str
    version: str
    label: str
    n_selected: int
    n_population: int
    # descriptive — always safe to report
    share_of_population: float
    overlap_with_reference: int
    # validity — populated only when fitness gates pass
    sensitivity: float | None = None
    specificity: float | None = None
    ppv: float | None = None
    ppv_ci: tuple[float, float] | None = None
    sens_ci: tuple[float, float] | None = None
    suppressed_reason: str = ""
    # raw confusion counts. Kept even when suppressed, because they are counts
    # of rows in a file -- factual -- and only their interpretation as validity
    # is in question.
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0

    @property
    def is_suppressed(self) -> bool:
        return self.sensitivity is None


@dataclass
class Assessment:
    dataset_key: str
    dataset_name: str
    fitness: FitnessReport
    cohorts: list[CohortResult] = field(default_factory=list)
    population: int = 0
    reference_positive: int = 0

    @property
    def spread(self) -> tuple[int, int]:
        sizes = [c.n_selected for c in self.cohorts]
        return (min(sizes), max(sizes)) if sizes else (0, 0)


# --------------------------------------------------------------------------

_RULES: dict[str, str] = {
    # Each rule is a HAVING-style predicate over gd_diabetes_signals. Keeping
    # them as expressions over one materialised table means two cohorts can
    # only differ because their rule differs.
    "ccw_official":     "ip_dx_days >= 1 OR pb_dx_days >= 2",
    "any_one_claim":    "any_dx_days >= 1",
    "two_outpatient":   "pb_dx_days >= 2",
    "inpatient_only":   "ip_dx_days >= 1",
    "ccw_narrow_codes": "ip_dx_days_narrow >= 1 OR pb_dx_days_narrow >= 2",
}


def run_phenotypes(con: duckdb.DuckDBPyConnection,
                   table: str = "main_gold.gd_diabetes_signals") -> dict[str, dict]:
    """Confusion counts for every phenotype, in one pass per rule."""
    out: dict[str, dict] = {}
    total, ref_pos = con.execute(
        f"SELECT count(*), count(*) FILTER (WHERE ccw_diabetes) FROM {table}"
    ).fetchone()

    for pid, rule in _RULES.items():
        tp, fp, fn, tn = con.execute(f"""
            SELECT
              count(*) FILTER (WHERE ({rule}) AND ccw_diabetes),
              count(*) FILTER (WHERE ({rule}) AND NOT ccw_diabetes),
              count(*) FILTER (WHERE NOT ({rule}) AND ccw_diabetes),
              count(*) FILTER (WHERE NOT ({rule}) AND NOT ccw_diabetes)
            FROM {table}
        """).fetchone()
        out[pid] = {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
                    "n": tp + fp, "population": total, "reference_positive": ref_pos}
    return out


def measure_gates(con: duckdb.DuckDBPyConnection, counts: dict[str, dict],
                  manifest: datasets.DatasetManifest,
                  table: str = "main_gold.gd_diabetes_signals") -> FitnessReport:
    """G1/G2 from the warehouse, G3/G4 from the manifest."""
    ref_pos = con.execute(
        f"SELECT count(*) FILTER (WHERE ccw_diabetes) FROM {table}").fetchone()[0]
    # Re-assertion is a property of a single code, so it is measured on the
    # claim-diagnosis grain rather than the per-beneficiary summary.
    recurring = con.execute("""
        WITH per_code AS (
            SELECT bene_id, dx_code, count(DISTINCT claim_date) AS n_dates
            FROM main_silver.sv_claim_diagnosis
            WHERE is_diabetes_ccw
            GROUP BY bene_id, dx_code
        )
        SELECT count(DISTINCT p.bene_id)
        FROM per_code p
        JOIN main_gold.gd_diabetes_signals g ON g.bene_id = p.bene_id
        WHERE p.n_dates >= 2 AND g.ccw_diabetes
    """).fetchone()[0]

    ccw = counts["ccw_official"]
    return FitnessReport(
        dataset=manifest.name,
        gates=[
            fitness.gate_recurrence(ref_pos, recurring),
            fitness.gate_misclassification(ccw["fp"], ccw["fn"]),
            fitness.gate_covariation(manifest.covariation_preserved,
                                     manifest.covariation_evidence),
            fitness.gate_independence(manifest.reference_independent,
                                      manifest.reference_evidence),
            vintage_gate(manifest, PINNED_FY.get(manifest.key)),
        ],
    )


def recurrence_share(con: duckdb.DuckDBPyConnection, dx_table: str,
                     denom_sql: str,
                     window: tuple[object, object] | None = None) -> tuple[int, int]:
    """(condition-positive, of whom same code on 2+ dates) — the G1 numerator.

    The window is not optional in spirit. Measuring recurrence across several
    years inflates it badly: over eight years almost anyone with a chronic
    diagnosis has been coded twice, so the figure describes the length of the
    extract rather than the coding behaviour. Recurrence has to be measured
    over the same period the phenotype runs on.
    """
    positive = con.execute(denom_sql).fetchone()[0]
    clause = ""
    if window:
        lo, hi = window
        clause = f"AND claim_date BETWEEN DATE '{lo}' AND DATE '{hi}'"
    recurring = con.execute(f"""
        WITH per_code AS (
            SELECT bene_id, dx_code, count(DISTINCT claim_date) AS n_dates
            FROM {dx_table} WHERE is_diabetes_ccw {clause}
            GROUP BY bene_id, dx_code
        )
        SELECT count(DISTINCT bene_id) FROM per_code WHERE n_dates >= 2
    """).fetchone()[0]
    return positive, recurring


def assess_without_reference(con: duckdb.DuckDBPyConnection,
                             manifest: datasets.DatasetManifest,
                             table: str,
                             dx_table: str) -> Assessment:
    """For a dataset that ships no reference standard.

    Nothing here is a degraded version of the scored path. Sensitivity is not
    computed with wide error bars; it is not computed at all, because the
    quantity is undefined. Cohort sizes and pairwise divergence still hold.
    """
    population = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    positive, recurring = recurrence_share(
        con, dx_table, f"SELECT count(*) FROM {table} WHERE any_dx_days >= 1",
        window=(manifest.data_start, manifest.data_end))

    report = FitnessReport(dataset=manifest.name, gates=[
        fitness.gate_recurrence(positive, recurring),
        fitness.gate_no_reference(manifest.reference_evidence),
        fitness.gate_covariation(manifest.covariation_preserved,
                                 manifest.covariation_evidence),
        fitness.gate_independence(manifest.reference_independent,
                                  manifest.reference_evidence),
        vintage_gate(manifest, PINNED_FY.get(manifest.key)),
    ])
    reason = report.verdict_line()

    result = Assessment(dataset_key=manifest.key, dataset_name=manifest.name,
                        fitness=report, population=population,
                        reference_positive=0)
    for pid, rule in _RULES.items():
        p = phenotypes.BY_ID[pid]
        n = con.execute(f"SELECT count(*) FROM {table} WHERE {rule}").fetchone()[0]
        result.cohorts.append(CohortResult(
            phenotype=p.id, version=p.version, label=p.label,
            n_selected=n, n_population=population,
            share_of_population=n / population if population else 0.0,
            overlap_with_reference=0, suppressed_reason=reason))
    return result


def assess(con: duckdb.DuckDBPyConnection, manifest: datasets.DatasetManifest,
           table: str = "main_gold.gd_diabetes_signals") -> Assessment:
    counts = run_phenotypes(con, table)
    report = measure_gates(con, counts, manifest)
    allowed = report.can_report_validity
    reason = "" if allowed else report.verdict_line()

    result = Assessment(
        dataset_key=manifest.key,
        dataset_name=manifest.name,
        fitness=report,
        population=counts["ccw_official"]["population"],
        reference_positive=counts["ccw_official"]["reference_positive"],
    )

    for pid, c in counts.items():
        p = phenotypes.BY_ID[pid]
        cohort = CohortResult(
            phenotype=p.id, version=p.version, label=p.label,
            n_selected=c["n"], n_population=c["population"],
            share_of_population=c["n"] / c["population"] if c["population"] else 0.0,
            overlap_with_reference=c["tp"],
            tp=c["tp"], fp=c["fp"], fn=c["fn"], tn=c["tn"],
            suppressed_reason=reason,
        )
        if allowed:
            ref_pos = c["reference_positive"]
            neg = c["tn"] + c["fp"]
            cohort.sensitivity = c["tp"] / ref_pos if ref_pos else 0.0
            cohort.specificity = c["tn"] / neg if neg else 0.0
            cohort.ppv = c["tp"] / c["n"] if c["n"] else 0.0
            cohort.ppv_ci = wilson(c["tp"], c["n"])
            cohort.sens_ci = wilson(c["tp"], ref_pos)
        result.cohorts.append(cohort)

    return result
