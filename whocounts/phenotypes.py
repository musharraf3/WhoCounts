"""Versioned cohort definitions.

Each one is defensible. Each one is different. An analyst asked to pull "our
diabetic members" could reasonably write any of them, and nothing in a
dashboard would reveal which one produced the number on screen.

A definition carries its logic, its code set, where the rule came from, and --
in plain language a care manager can check -- who it includes and who it leaves
out. The plain-language fields are not documentation garnish. They are the only
part most reviewers will actually read.
"""

from __future__ import annotations

from dataclasses import dataclass

from .codesets import DIABETES_ICD9, DIABETES_ICD9_NARROW, CodeSet


@dataclass(frozen=True)
class Phenotype:
    id: str
    version: str
    label: str
    codeset: CodeSet
    sql: str
    provenance: str
    includes: str
    excludes: str

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"


# The measurement window is two calendar years, matching the CCW reference
# period. It is passed in rather than hard-coded so the same definition can be
# re-run for a different year without editing the rule.
_WINDOW = "claim_date BETWEEN $start AND $end"

CCW_OFFICIAL = Phenotype(
    id="ccw_official",
    version="1.0.0",
    label="CCW official — 1 inpatient/SNF/HH claim, or 2 Part B claims 1+ day apart",
    codeset=DIABETES_ICD9,
    sql=f"""
    SELECT bene_id
    FROM claims
    WHERE has_dx AND {_WINDOW}
    GROUP BY bene_id
    HAVING
        COUNT(*) FILTER (WHERE source IN ('inpatient','snf','home_health')) >= 1
        OR COUNT(DISTINCT claim_date) FILTER (WHERE part = 'B') >= 2
    """,
    provenance=("CMS Chronic Conditions Data Warehouse chronic condition "
                "algorithms; two-year reference period, diagnosis in any position."),
    includes="Anyone with one hospital-type claim, or two separate outpatient/"
             "physician visits that both coded diabetes.",
    excludes="Anyone whose diabetes was coded on only one outpatient visit in "
             "two years, and anyone with no Medicare fee-for-service claims.",
)

ANY_ONE_CLAIM = Phenotype(
    id="any_one_claim",
    version="1.0.0",
    label="Loose — any single claim carrying the code",
    codeset=DIABETES_ICD9,
    sql=f"SELECT bene_id FROM claims WHERE has_dx AND {_WINDOW} GROUP BY bene_id",
    provenance="Common simplification when an analyst is asked for a quick list.",
    includes="Anyone with the code on any claim, once, anywhere.",
    excludes="Nobody who was ever coded. Picks up rule-out and "
             "suspected-diagnosis coding as if confirmed.",
)

TWO_OUTPATIENT = Phenotype(
    id="two_outpatient",
    version="1.0.0",
    label="Outpatient-only — 2 Part B claims 1+ day apart, ignoring inpatient",
    codeset=DIABETES_ICD9,
    sql=f"""
    SELECT bene_id FROM claims
    WHERE has_dx AND part = 'B' AND {_WINDOW}
    GROUP BY bene_id HAVING COUNT(DISTINCT claim_date) >= 2
    """,
    provenance="What you get when the inpatient feed is missing or late.",
    includes="People managed in the outpatient setting who were coded twice.",
    excludes="People whose only diabetes coding came from a hospital stay — "
             "often the sickest members in the population.",
)

INPATIENT_ONLY = Phenotype(
    id="inpatient_only",
    version="1.0.0",
    label="Inpatient-only — 1 Part A claim",
    codeset=DIABETES_ICD9,
    sql=f"""
    SELECT bene_id FROM claims
    WHERE has_dx AND source = 'inpatient' AND {_WINDOW} GROUP BY bene_id
    """,
    provenance="What you get from a hospital feed alone.",
    includes="People who were admitted and coded during the stay.",
    excludes="Everyone whose diabetes is managed entirely in the community.",
)

NARROW_CODES = Phenotype(
    id="ccw_narrow_codes",
    version="1.0.0",
    label="CCW rule, narrowed code set — 250.xx only, no complication codes",
    codeset=DIABETES_ICD9_NARROW,
    sql=CCW_OFFICIAL.sql,
    provenance=("Identical rule to ccw_official with the complication codes "
                "(357.2, 362.0x, 366.41, 648.0x) dropped."),
    includes="People coded with the core diabetes family.",
    excludes="People coded only for diabetic neuropathy, retinopathy, cataract "
             "or diabetes in pregnancy — a change to the code list alone, with "
             "the rule untouched.",
)

ALL: tuple[Phenotype, ...] = (
    CCW_OFFICIAL, ANY_ONE_CLAIM, TWO_OUTPATIENT, INPATIENT_ONLY, NARROW_CODES,
)

BY_ID: dict[str, Phenotype] = {p.id: p for p in ALL}
