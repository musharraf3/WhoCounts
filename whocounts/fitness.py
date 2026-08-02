"""The gates. This is the part of WhoCounts that does not exist elsewhere.

Scoring a cohort definition against a reference standard is routine. What is
missing is a check on whether the dataset underneath can support that score at
all. Four ways it can fail to, each one silent in the output:

  G1  RECURRENCE     Chronic diagnosis codes never repeat, so any rule of the
                     form "N claims in a window" is untestable. It will score
                     zero and look like a bad rule instead of absent data.

  G2  MISCLASSIFICATION
                     The reference standard and the observable signal never
                     disagree. With no false positives anywhere, precision is
                     100% by construction and means nothing.

  G3  COVARIATION    The publisher states that relationships between variables
                     were altered during synthesis or de-identification. This
                     is NOT computable from the data -- the file looks fine.
                     You only find it by reading the manual.

  G4  INDEPENDENCE   The reference standard is derived from the same signals as
                     the phenotype being scored, so the comparison is partly
                     circular and the agreement is inflated by construction.

G1 and G2 are measured. G3 and G4 are declared, because no amount of staring at
the data reveals them. A dataset that passes the two measurable gates and fails
a declared one is the dangerous case: everything looks publishable.

When a gate fails, validity metrics are suppressed. Descriptive results still
come through, because those remain honest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Verdict(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"

    @property
    def plain(self) -> str:
        return {
            "pass": "OK to score",
            "fail": "Cannot score validity",
            "unknown": "Not established",
        }[self.value]


@dataclass
class GateResult:
    gate: str
    title: str
    verdict: Verdict
    measured: str
    why_it_matters: str
    evidence: str = ""

    @property
    def blocks_validity(self) -> bool:
        return self.verdict is not Verdict.PASS


@dataclass
class FitnessReport:
    dataset: str
    gates: list[GateResult] = field(default_factory=list)

    @property
    def can_report_validity(self) -> bool:
        return not any(g.blocks_validity for g in self.gates)

    @property
    def blocking(self) -> list[GateResult]:
        return [g for g in self.gates if g.blocks_validity]

    def verdict_line(self) -> str:
        if self.can_report_validity:
            return (f"{self.dataset}: all {len(self.gates)} gates pass — "
                    f"sensitivity, specificity and PPV may be reported.")
        names = ", ".join(g.gate for g in self.blocking)
        return (f"{self.dataset}: validity metrics SUPPRESSED — "
                f"{len(self.blocking)} gate(s) failed ({names}). "
                f"Descriptive counts remain valid.")


# --------------------------------------------------------------------------
# G1 and G2 are computed from the data.
# --------------------------------------------------------------------------

def gate_recurrence(n_condition_positive: int, n_with_reasserted_code: int,
                    min_share: float = 0.10, max_share: float = 0.90) -> GateResult:
    """Is the SAME code re-asserted on separate dates, at a plausible rate?

    Measured on the identical code rather than on the code set, deliberately.
    A set-level count is flattered by complications that onset at different
    times: three different diabetes codes on three dates looks like recurrence
    while no diagnosis was ever restated. Re-assertion of one code is what a
    claims rule actually relies on, so that is what gets measured.

    The check is two-sided, which is the part I got wrong first. Zero
    recurrence makes an N-claims rule untestable. But near-total recurrence
    breaks it just as thoroughly from the other end: if every diagnosed person
    carries the code on dozens of claims, then "1 inpatient or 2 Part B" and
    "any single claim" select the same people, every definition agrees, and the
    data teaches that definition choice does not matter. On real claims it
    matters a great deal. A dataset that saturates is more dangerous than one
    that is empty, because the empty one at least looks broken.
    """
    share = (n_with_reasserted_code / n_condition_positive
             if n_condition_positive else 0.0)
    if share < min_share:
        verdict, note = Verdict.FAIL, "below floor — N-claims rules identify nobody"
    elif share > max_share:
        verdict, note = Verdict.FAIL, ("above ceiling — saturated; every definition "
                                       "collapses onto the same cohort")
    else:
        verdict, note = Verdict.PASS, "inside the plausible band"
    return GateResult(
        gate="G1",
        title="The same diagnosis code recurs at a plausible rate",
        verdict=verdict,
        measured=f"{share * 100:.1f}% of condition-positive people carry the same "
                 f"code on 2+ distinct dates ({n_with_reasserted_code:,} of "
                 f"{n_condition_positive:,}); band "
                 f"{min_share * 100:.0f}–{max_share * 100:.0f}% — {note}",
        why_it_matters=("The most widely used claims phenotypes require two or "
                        "more claims. If the data records a chronic diagnosis "
                        "only once, those rules identify nobody and the output "
                        "looks like a broken rule rather than absent data. If it "
                        "stamps the code on nearly every claim, the rules stop "
                        "discriminating and the data quietly teaches that the "
                        "choice of definition is irrelevant."),
    )


def gate_no_reference(reason: str) -> GateResult:
    """G2 when the file ships no reference standard at all.

    Not a degraded measurement — an absent one. Sensitivity is undefined, not
    unreliable, and no amount of care in the analysis recovers it.
    """
    return GateResult(
        gate="G2",
        title="Reference standard and signal actually disagree",
        verdict=Verdict.FAIL,
        measured="no reference standard ships with this dataset",
        why_it_matters=("Sensitivity and PPV are statements about agreement with "
                        "some standard. With no standard in the file there is "
                        "nothing to agree or disagree with, so these quantities "
                        "are undefined rather than merely uncertain."),
        evidence=reason,
    )


def gate_misclassification(false_positives: int, false_negatives: int) -> GateResult:
    """Does the data contain any disagreement at all?"""
    ok = false_positives > 0 and false_negatives > 0
    return GateResult(
        gate="G2",
        title="Reference standard and signal actually disagree",
        verdict=Verdict.PASS if ok else Verdict.FAIL,
        measured=f"false positives={false_positives:,}, "
                 f"false negatives={false_negatives:,}",
        why_it_matters=("Measuring how wrong a definition is requires the data "
                        "to contain wrongness. When every signal is perfectly "
                        "specific, precision is 100% by construction and "
                        "carries no information about the real world."),
    )


# --------------------------------------------------------------------------
# G3 and G4 are declared, because they are invisible in the data.
# --------------------------------------------------------------------------

def gate_code_vintage(pinned_year: int | None, data_start, data_end,
                      drift_note: str = "", pattern_based: bool = False,
                      evidence: str = "") -> GateResult:
    """G5 — is the code set pinned, and does its vintage cover the data?

    ICD-10-CM is republished every 1 October, so a code list is a dated
    artifact. Two ways this goes wrong, and neither raises an error:

    Unpinned. The definition is a prefix pattern with no vintage attached, so
    its membership changes whenever CMS publishes. `E11%` gained E11.A on
    1 October 2025 — type 2 diabetes in remission — and every cohort built on
    that pattern silently started counting people in remission as active
    diabetics.

    Stale. The code set is pinned, but to a year that does not cover the period
    being measured, so codes valid in the data are missing from the list or
    codes in the list cannot occur in the data.
    """
    if pattern_based or pinned_year is None:
        return GateResult(
            gate="G5",
            title="Code set is pinned to an ICD-10-CM vintage",
            verdict=Verdict.FAIL,
            measured=("code set is an unpinned prefix pattern — membership "
                      "changes every 1 October without an edit"),
            why_it_matters=("A prefix pattern has no vintage. When CMS "
                            "publishes, the cohort changes and no code review "
                            "catches it, because no code changed."),
            evidence=drift_note or evidence,
        )

    def fy(day) -> int:
        # ICD-10-CM fiscal years run 1 October to 30 September.
        return day.year + 1 if (day.month, day.day) >= (10, 1) else day.year

    fy_lo, fy_hi = fy(data_start), fy(data_end)
    span = f"FY{pinned_year} (1 Oct {pinned_year - 1} – 30 Sep {pinned_year})"
    period = f"{data_start.isoformat()} to {data_end.isoformat()}"

    if fy_lo != fy_hi:
        n = fy_hi - fy_lo + 1
        return GateResult(
            gate="G5",
            title="Code set is pinned to an ICD-10-CM vintage",
            verdict=Verdict.FAIL,
            measured=(f"pinned to {span}, but the data spans {period} — "
                      f"{n} ICD-10-CM revisions (FY{fy_lo}–FY{fy_hi}). "
                      f"One vintage cannot cover it."),
            why_it_matters=(
                "Any measurement window longer than a year crosses at least one "
                "1 October revision, so a single pinned code set is wrong at one "
                "end or the other. The fix is a code set resolved per fiscal "
                "year and applied to the claims of that year — not a longer "
                "list, which would apply codes to periods where they did not "
                "yet exist."),
            evidence=drift_note or evidence,
        )

    ok = pinned_year == fy_lo
    return GateResult(
        gate="G5",
        title="Code set is pinned to an ICD-10-CM vintage",
        verdict=Verdict.PASS if ok else Verdict.FAIL,
        measured=(f"pinned to {span}; data spans {period} (FY{fy_lo})"
                  + ("" if ok else " — vintage does not match the data period")),
        why_it_matters=("A code set pinned outside the period it is applied to "
                        "either omits codes that occur in the data or includes "
                        "codes that cannot. Both shift the cohort quietly."),
        evidence=drift_note or evidence,
    )


def gate_covariation(preserved: bool | None, evidence: str) -> GateResult:
    """Did the publisher preserve relationships between variables?"""
    verdict = (Verdict.UNKNOWN if preserved is None
               else Verdict.PASS if preserved else Verdict.FAIL)
    return GateResult(
        gate="G3",
        title="Inter-variable relationships preserved by the publisher",
        verdict=verdict,
        measured={None: "publisher makes no statement",
                  True: "publisher states relationships are preserved",
                  False: "publisher states relationships were altered"}[preserved],
        why_it_matters=("Validity is a statement about the relationship between "
                        "a claim signal and a condition flag. If that "
                        "relationship was deliberately altered for disclosure "
                        "control, the measurement describes the synthesis "
                        "process, not clinical reality. Nothing in the file "
                        "reveals this — only the documentation does."),
        evidence=evidence,
    )


def gate_independence(reference_is_independent: bool, evidence: str) -> GateResult:
    """Is the reference standard derived independently of the phenotype?"""
    return GateResult(
        gate="G4",
        title="Reference standard is independent of the signals being scored",
        verdict=Verdict.PASS if reference_is_independent else Verdict.FAIL,
        measured=("reference derived independently (e.g. chart review)"
                  if reference_is_independent
                  else "reference is itself computed from the same claims"),
        why_it_matters=("Scoring a claims rule against a flag that was itself "
                        "produced by a claims rule measures the distance "
                        "between two algorithms, not the distance from either "
                        "one to the patient. Agreement is inflated and the "
                        "inflation cannot be estimated from within the data."),
        evidence=evidence,
    )
