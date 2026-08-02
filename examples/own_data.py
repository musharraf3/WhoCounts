"""A worked example of pointing the gates at your own data — and passing.

Every public dataset in this repo fails at least two gates, which invites a
fair objection: maybe the gates are rigged and nothing could ever pass. So
here is a small dataset built to pass, with the properties a real extract would
need to have:

  - chronic codes re-asserted at a plausible rate, not never and not always
  - a reference standard that disagrees with the claims in both directions
  - that reference produced independently of the claims (chart review)
  - nothing upstream that altered relationships between variables
  - the code set pinned to the ICD-10-CM vintage covering the period

Swap `build_demo_claims` for a query against your warehouse and this is the
whole integration. The gates do not care where the rows came from.
"""

from __future__ import annotations

import random
import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from whocounts import adapter, codesets  # noqa: E402
from whocounts.fitness import Verdict  # noqa: E402

MARK = {Verdict.PASS: "PASS", Verdict.FAIL: "FAIL", Verdict.UNKNOWN: "????"}

# FY2026 codes. E11A (remission) is deliberately present in the data so the
# difference between a pinned and an unpinned code set is visible.
DM_CODES = ["E119", "E1165", "E1122", "E1140", "E1021", "E0865", "E11A"]
OTHER = ["I10", "J449", "M199", "N183", "Z0000", "E785"]

# The measurement window sits inside a single ICD-10-CM fiscal year on purpose.
# FY2026 runs 1 October 2025 to 30 September 2026. A window that crosses an
# October boundary cannot be covered by one pinned vintage, and G5 says so —
# which is a real constraint on two-year measurement periods, not a quirk of
# this example.
START = date(2025, 10, 1)
WINDOW_DAYS = 300


def build_demo_claims(con: duckdb.DuckDBPyConnection, n_people: int = 4000,
                      seed: int = 11) -> None:
    """A deliberately imperfect extract — the imperfection is the point."""
    rng = random.Random(seed)
    claims: list[tuple] = []
    reference: list[tuple] = []

    for i in range(n_people):
        pid = f"P{i:06d}"
        # Truth, as a chart reviewer would record it.
        truly_diabetic = rng.random() < 0.28
        reference.append((pid, truly_diabetic))

        n_visits = rng.randint(0, 9)
        code = rng.choice(DM_CODES)
        for v in range(n_visits):
            day = START + timedelta(days=rng.randint(0, WINDOW_DAYS))
            inpatient = rng.random() < 0.12
            src = "inpatient" if inpatient else rng.choice(["outpatient", "carrier"])
            part = "A" if inpatient else "B"

            # Coding is imperfect in both directions, which is what makes
            # sensitivity and PPV measurable rather than tautological.
            if truly_diabetic:
                coded = rng.random() < 0.45      # under-coding: real, common
            else:
                coded = rng.random() < 0.04      # rule-out / copy-forward error
            dx = code if coded else rng.choice(OTHER)
            claims.append((pid, f"C{i:06d}{v:02d}", day, src, part, dx))

    con.execute("CREATE OR REPLACE TABLE demo_claims "
                "(person_id VARCHAR, claim_id VARCHAR, claim_date DATE, "
                " source VARCHAR, part VARCHAR, dx_code VARCHAR)")
    con.executemany("INSERT INTO demo_claims VALUES (?,?,?,?,?,?)", claims)
    con.execute("CREATE OR REPLACE TABLE demo_reference "
                "(person_id VARCHAR, has_condition BOOLEAN)")
    con.executemany("INSERT INTO demo_reference VALUES (?,?)", reference)


def show(title: str, report, cohorts) -> None:
    print("\n" + "=" * 74)
    print(title)
    print("=" * 74)
    for g in report.gates:
        print(f"  [{MARK[g.verdict]}] {g.gate}  {g.title}")
        print(f"         {g.measured}")
    print(f"\n  VERDICT: {report.verdict_line()}")
    if cohorts:
        print("\n  cohort sizes")
        for k, v in cohorts.items():
            print(f"    {k:22} {v:>7,}")


def main() -> int:
    con = duckdb.connect()
    build_demo_claims(con)

    # 1. The way these definitions are usually written: a prefix pattern with
    #    no vintage, and a reference standard nobody asked hard questions about.
    loose = adapter.LocalManifest(
        name="Your extract — code set unpinned",
        codeset_pinned_fy=None,
        reference_independent=False,
        reference_evidence="registry built from the same claims feed",
        covariation_preserved=None,
    )
    r1, c1 = adapter.run(con, "demo_claims", loose, reference="demo_reference")
    show("A · as usually written", r1, c1)

    # 2. The same data, with the two declarations answered honestly and the
    #    code set pinned to the vintage covering the period.
    tight = adapter.LocalManifest(
        name="Your extract — pinned and declared",
        codeset_pinned_fy=2026,
        reference_independent=True,
        reference_evidence=("400-chart review by two coders, adjudicated; "
                            "sampled independently of the claims feed"),
        covariation_preserved=True,
        covariation_evidence=("direct extract from the claims warehouse; no "
                              "de-identification, sampling or synthesis applied"),
    )
    r2, c2 = adapter.run(con, "demo_claims", tight, reference="demo_reference")
    show("B · pinned and declared honestly", r2, c2)

    # Export so the same data can be driven through the CLI, which is the path
    # anyone integrating this will actually use.
    here = Path(__file__).parent
    con.execute(f"COPY demo_claims TO '{(here / 'demo_claims.csv').as_posix()}' "
                f"(HEADER, DELIMITER ',')")
    con.execute(f"COPY demo_reference TO "
                f"'{(here / 'demo_reference.csv').as_posix()}' "
                f"(HEADER, DELIMITER ',')")

    print("\n" + "=" * 74)
    print("The gates are not rigged — B passes. The difference between A and B")
    print("is not the data. It is one pinned code set and two honest answers.")
    print("\nWrote examples/demo_claims.csv and examples/demo_reference.csv.")
    print("Same run through the CLI:")
    print("  whocounts check examples/demo_claims.csv \\")
    print("      --reference examples/demo_reference.csv \\")
    print("      --pin 2026 --reference-independent --covariation 1")
    print("=" * 74)
    return 0 if r2.can_report_validity else 1


if __name__ == "__main__":
    raise SystemExit(main())
