"""Code sets, with their provenance attached.

A value set with no provenance is an opinion. Every set here records where the
rule came from so a reviewer can go read the source and disagree with it.

ICD-9 codes appear without the decimal point, which is how they are stored on
Medicare claims: 250.00 is "25000", 362.01 is "36201".
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CodeSet:
    """A named set of diagnosis codes, its citation, and its vintage.

    `pinned_fy` is the part that is easy to leave off and expensive to leave
    off. A code set with no fiscal year is a prefix pattern whose membership
    changes every 1 October when CMS republishes ICD-10-CM. With a fiscal year,
    the set can be resolved to an explicit list of codes that does not move.
    """

    name: str
    system: str
    prefixes: tuple[str, ...]
    source: str
    source_url: str
    notes: str = ""
    pinned_fy: int | None = None

    @property
    def is_pinned(self) -> bool:
        return self.pinned_fy is not None and self.system.startswith("ICD-10")

    def matches(self, code: str | None) -> bool:
        c = (code or "").strip().upper()
        return bool(c) and c.startswith(self.prefixes)

    def resolve(self) -> frozenset[str] | None:
        """Explicit codes under the pinned vintage, or None if unpinned."""
        if not self.is_pinned:
            return None
        from . import icd
        release = icd.resolve(self.pinned_fy)
        return release.match_prefix(self.prefixes) if release else None

    def pin(self, fiscal_year: int) -> "CodeSet":
        return CodeSet(self.name, self.system, self.prefixes, self.source,
                       self.source_url, self.notes, fiscal_year)


# The CCW diabetes algorithm looks for these diagnosis codes in any position.
# Reference list: CCW Chronic Conditions Algorithms (see source_url). The code
# family is 250.xx (diabetes mellitus) plus the four complication codes CCW
# names explicitly.
DIABETES_ICD9 = CodeSet(
    name="diabetes_ccw_icd9",
    system="ICD-9-CM",
    prefixes=("250", "3572", "3620", "36641", "6480"),
    source="CMS Chronic Conditions Data Warehouse — Chronic Condition Algorithms",
    source_url="https://www2.ccwdata.org/documents/10280/19139421/ccw-chronic-condition-algorithms.pdf",
    notes=("250.xx diabetes mellitus; 357.2 polyneuropathy in diabetes; "
           "362.0x diabetic retinopathy; 366.41 diabetic cataract; "
           "648.0x diabetes complicating pregnancy."),
)

# Deliberately narrower: the bare 250 family only. A reasonable analyst might
# write this and never think about the complication codes. Keeping it as a
# first-class definition is the whole point -- it is defensible and it is
# different, and the difference is measurable.
DIABETES_ICD9_NARROW = CodeSet(
    name="diabetes_core_only_icd9",
    system="ICD-9-CM",
    prefixes=("250",),
    source="Common simplification — 250.xx only",
    source_url="",
    notes="No complication codes. Defensible, narrower, and quietly different.",
)

# Synthea speaks SNOMED, not ICD-9, so the same clinical concept needs a
# separate set. That translation step is itself a place cohorts diverge.
DIABETES_SNOMED = CodeSet(
    name="diabetes_snomed",
    system="SNOMED CT",
    prefixes=("44054006", "127013003", "90781000119102", "157141000119108",
              "1551000119108", "368581000119106", "422034002", "4855003"),
    source="SNOMED CT concepts emitted by Synthea's diabetes module",
    source_url="https://github.com/synthetichealth/synthea",
    notes="Type 2 diabetes and its Synthea-modelled complications.",
)


# ICD-10 diabetes, the code family the CCW algorithm names. Deliberately left
# UNPINNED to match how these definitions are written in practice — a prefix
# pattern in a SQL WHERE clause with no vintage on it. G5 fails it for exactly
# that reason, and .pin(2026) is the fix.
DIABETES_ICD10 = CodeSet(
    name="diabetes_ccw_icd10",
    system="ICD-10-CM",
    prefixes=("E08", "E09", "E10", "E11", "E13"),
    source="CMS Chronic Conditions Data Warehouse — Chronic Condition Algorithms",
    source_url="https://www2.ccwdata.org/documents/10280/19139421/ccw-chronic-condition-algorithms.pdf",
    notes=("E08 diabetes due to underlying condition; E09 drug- or "
           "chemical-induced; E10 type 1; E11 type 2; E13 other specified. "
           "431 codes under FY2025, 432 under FY2026 — the difference is "
           "E11.A, type 2 in remission, effective 1 October 2025."),
)

DIABETES_ICD10_T2_ONLY = CodeSet(
    name="diabetes_type2_only_icd10",
    system="ICD-10-CM",
    prefixes=("E11",),
    source="Common simplification — type 2 only",
    source_url="",
    notes="The pattern that quietly absorbed E11.A on 1 October 2025.",
)

# ICD-9 is here only because DE-SynPUF is, and it is worth being explicit that
# this code system was retired for US claims on 1 October 2015. Nothing built
# on it can be applied to a current claim.
ICD9_RETIRED_ON = "2015-10-01"


@dataclass(frozen=True)
class ClaimSource:
    """Where a claim came from. The CCW rule treats these differently."""

    name: str
    part: str
    ccw_role: str


INPATIENT = ClaimSource("inpatient", "A", "single claim is sufficient")
OUTPATIENT = ClaimSource("outpatient", "B institutional", "needs two, 1+ day apart")
CARRIER = ClaimSource("carrier", "B non-institutional", "needs two, 1+ day apart")

ALL_SOURCES: tuple[ClaimSource, ...] = (INPATIENT, OUTPATIENT, CARRIER)
