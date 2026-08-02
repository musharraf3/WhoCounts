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
    """A named set of diagnosis codes plus the citation that justifies it."""

    name: str
    system: str
    prefixes: tuple[str, ...]
    source: str
    source_url: str
    notes: str = ""

    def matches(self, code: str | None) -> bool:
        c = (code or "").strip().upper()
        return bool(c) and c.startswith(self.prefixes)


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
