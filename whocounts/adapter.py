"""Run the gates on your own data.

The three public datasets in this repo are the demonstration. The gates are the
product, and they are worth more pointed at a warehouse that actually pays
claims. This module is the contract for doing that.

You supply two things:

  claims     one row per claim per diagnosis position, with columns
             person_id, claim_id, claim_date, source, part, dx_code
             `part` is 'A' or 'B'. `source` is free text ('inpatient',
             'carrier', 'encounter', whatever your feeds are called) and only
             the values you name in the phenotype rules have to match.

  reference  optional, one row per person: person_id, has_condition (boolean)
             This is the standard the phenotype is scored against. If you do
             not have one, say so — G2 will fail honestly rather than being
             quietly skipped.

Plus a LocalManifest, which is where you write down the two things nobody can
compute: whether your reference standard was produced independently of the
claims, and whether anything upstream altered the relationships between
variables (de-identification, sampling, synthesis, a masked extract).

Answer those two honestly and the gates are worth running. Answer them the way
you wish they were and you have built a machine for producing numbers you
cannot defend, which is the thing this project exists to argue against.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import duckdb

from . import codesets, fitness, validate
from .fitness import FitnessReport


@dataclass
class LocalManifest:
    """What you are asserting about your own data. Two declared gates."""

    name: str
    code_system: str = "ICD-10-CM"
    codeset_pinned_fy: int | None = None

    # G4 — was the reference standard produced independently of the claims?
    # Chart review by a human: yes. A vendor's risk model, a registry built
    # from the same claims, another claims algorithm: no.
    reference_independent: bool = False
    reference_evidence: str = ""

    # G3 — did anything upstream alter relationships between variables?
    # De-identification, synthesis, differential privacy, a sampled or masked
    # extract. If you do not know, leave it None; the gate reports "not
    # established" rather than guessing in your favour.
    covariation_preserved: bool | None = None
    covariation_evidence: str = ""

    has_reference: bool = True


def _ensure(con: duckdb.DuckDBPyConnection, name: str, src: str) -> None:
    """Register a CSV/parquet path or an existing table under a stable name."""
    if src.lower().endswith((".csv", ".tsv", ".parquet", ".json")):
        reader = ("read_parquet" if src.lower().endswith(".parquet")
                  else "read_csv_auto")
        con.execute(f"CREATE OR REPLACE VIEW {name} AS "
                    f"SELECT * FROM {reader}('{src}')")
    else:
        con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM {src}")


def run(con: duckdb.DuckDBPyConnection, claims: str,
        manifest: LocalManifest, reference: str | None = None,
        codeset: codesets.CodeSet | None = None,
        window: tuple[date, date] | None = None) -> tuple[FitnessReport, dict]:
    """Run all five gates plus the definitions against your data.

    Returns (report, cohorts). When the report blocks validity, cohort sizes and
    pairwise divergence are still meaningful — those count rows.
    """
    cs = codeset or codesets.DIABETES_ICD10
    _ensure(con, "wc_claims", claims)
    if reference:
        _ensure(con, "wc_reference", reference)

    lo, hi = window or con.execute(
        "SELECT min(claim_date), max(claim_date) FROM wc_claims").fetchone()

    like = " OR ".join(f"dx_code LIKE '{p}%'" for p in cs.prefixes)
    con.execute(f"""
        CREATE OR REPLACE TABLE wc_dx AS
        SELECT person_id AS bene_id, claim_id, claim_date::date AS claim_date,
               source, part, upper(trim(dx_code)) AS dx_code,
               ({like}) AS is_diabetes_ccw
        FROM wc_claims
        WHERE claim_date::date BETWEEN DATE '{lo}' AND DATE '{hi}'
    """)
    con.execute("""
        CREATE OR REPLACE TABLE wc_signals AS
        SELECT bene_id,
          count(DISTINCT claim_date) FILTER (WHERE source = 'inpatient') AS ip_dx_days,
          count(DISTINCT claim_date) FILTER (WHERE part = 'B')           AS pb_dx_days,
          count(DISTINCT claim_date)                                     AS any_dx_days,
          count(DISTINCT claim_date) FILTER (WHERE source = 'inpatient') AS ip_dx_days_narrow,
          count(DISTINCT claim_date) FILTER (WHERE part = 'B')           AS pb_dx_days_narrow
        FROM wc_dx WHERE is_diabetes_ccw GROUP BY bene_id
    """)

    # --- G1, measured on same-code re-assertion ------------------------------
    positive, recurring = validate.recurrence_share(
        con, "wc_dx", "SELECT count(*) FROM wc_signals WHERE any_dx_days >= 1")

    # --- G2, measured against the reference if there is one ------------------
    if manifest.has_reference and reference:
        fp, fn = con.execute("""
            SELECT
              count(*) FILTER (WHERE s.bene_id IS NOT NULL AND NOT r.has_condition),
              count(*) FILTER (WHERE s.bene_id IS NULL AND r.has_condition)
            FROM wc_reference r
            LEFT JOIN wc_signals s
              ON s.bene_id = r.person_id AND (s.ip_dx_days >= 1 OR s.pb_dx_days >= 2)
        """).fetchone()
        g2 = fitness.gate_misclassification(fp, fn)
    else:
        g2 = fitness.gate_no_reference(
            manifest.reference_evidence or "no reference standard supplied")

    # --- G5, code-set vintage against the period actually being measured -----
    if manifest.code_system.startswith("ICD-10"):
        from . import icd
        drift = icd.prefix_drift(cs.prefixes, 2025, 2026)
        g5 = fitness.gate_code_vintage(
            manifest.codeset_pinned_fy, lo, hi,
            drift_note=(f"prefix drift FY2025 → FY2026: {drift.describe()}"
                        if drift else ""),
            pattern_based=manifest.codeset_pinned_fy is None)
    else:
        g5 = fitness.GateResult(
            gate="G5",
            title="Code set is pinned to an ICD-10-CM vintage",
            verdict=fitness.Verdict.FAIL,
            measured=f"claims are coded in {manifest.code_system}, not ICD-10-CM",
            why_it_matters=("A phenotype is only transferable to claims coded "
                            "the same way."),
        )

    report = FitnessReport(dataset=manifest.name, gates=[
        fitness.gate_recurrence(positive, recurring),
        g2,
        fitness.gate_covariation(manifest.covariation_preserved,
                                 manifest.covariation_evidence),
        fitness.gate_independence(manifest.reference_independent,
                                  manifest.reference_evidence),
        g5,
    ])

    cohorts = {
        pid: con.execute(
            f"SELECT count(*) FROM wc_signals WHERE {rule}").fetchone()[0]
        for pid, rule in validate._RULES.items()
    }
    return report, cohorts
