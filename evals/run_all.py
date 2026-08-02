"""Run the gates and the definitions against both public datasets.

Reads the DuckDB warehouse that `dbt build` produced, and reads the Synthea
CSVs directly. Writes results/results.json for the report and the README.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from whocounts import datasets, fitness, outreach, phenotypes, validate  # noqa: E402
from whocounts.fitness import FitnessReport, Verdict  # noqa: E402

DB = ROOT / "data" / "whocounts.duckdb"
SYNTHEA = ROOT / "data" / "raw"
OUT = ROOT / "results"


def rule(label: str) -> None:
    print("\n" + "=" * 74)
    print(label)
    print("=" * 74)


def desynpuf(con) -> dict:
    rule("DE-SynPUF — CMS synthetic Medicare claims, Sample 1")
    a = validate.assess(con, datasets.DESYNPUF)

    print(f"  population              : {a.population:,} beneficiaries")
    print(f"  CCW reference positives : {a.reference_positive:,} "
          f"({a.reference_positive / a.population * 100:.1f}%)")

    print("\n  FITNESS GATES")
    for g in a.fitness.gates:
        mark = {Verdict.PASS: "PASS", Verdict.FAIL: "FAIL",
                Verdict.UNKNOWN: "????"}[g.verdict]
        print(f"    [{mark}] {g.gate}  {g.title}")
        print(f"           {g.measured}")
    print(f"\n  VERDICT: {a.fitness.verdict_line()}")

    print(f"\n  {'phenotype':34} {'selected':>9} {'share':>7} "
          f"{'sens':>10} {'PPV':>10}")
    for c in a.cohorts:
        sens = "suppressed" if c.sensitivity is None else f"{c.sensitivity * 100:.1f}%"
        ppv = "suppressed" if c.ppv is None else f"{c.ppv * 100:.1f}%"
        print(f"    {c.phenotype:32} {c.n_selected:>9,} "
              f"{c.share_of_population * 100:>6.1f}% {sens:>10} {ppv:>10}")

    sw = outreach.swing(con)
    print(f"\n  WHAT SURVIVES THE GATES (descriptive, still valid):")
    print(f"    smallest list : {sw['smallest'][0]} -> {sw['smallest'][1]:,}")
    print(f"    largest list  : {sw['largest'][0]} -> {sw['largest'][1]:,}")
    print(f"    ratio         : {sw['ratio']:.2f}x")
    print(f"    people in the largest but not the smallest: "
          f"{sw['in_larger_not_smaller']:,}")

    print(f"\n  PAIRWISE DISAGREEMENT (people who change status between definitions)")
    for d in sorted(outreach.all_pairs(con), key=lambda x: -x.disagreement)[:5]:
        print(f"    {d.left:20} vs {d.right:20} "
              f"{d.disagreement:>8,} people   overlap {d.jaccard * 100:.0f}%")

    return {
        "dataset": a.dataset_name,
        "population": a.population,
        "reference_positive": a.reference_positive,
        "can_report_validity": a.fitness.can_report_validity,
        "gates": [{"gate": g.gate, "title": g.title, "verdict": g.verdict.value,
                   "measured": g.measured, "why": g.why_it_matters,
                   "evidence": g.evidence} for g in a.fitness.gates],
        "cohorts": [{"id": c.phenotype, "version": c.version, "label": c.label,
                     "n": c.n_selected, "share": c.share_of_population,
                     "tp": c.tp, "fp": c.fp, "fn": c.fn, "tn": c.tn,
                     "sensitivity": c.sensitivity, "ppv": c.ppv,
                     "suppressed": c.is_suppressed} for c in a.cohorts],
        "swing": sw,
        "pairs": [{"left": d.left, "right": d.right, "disagreement": d.disagreement,
                   "jaccard": d.jaccard} for d in outreach.all_pairs(con)],
    }


def synthea(con) -> dict:
    """Same gates, applied to the dataset this project originally targeted."""
    rule("SYNTHEA — MITRE synthetic patient records")
    m = datasets.SYNTHEA

    con.execute(f"""
        CREATE OR REPLACE TABLE syn_cond AS
        SELECT "PATIENT" AS pid, "START"::date AS dt, "CODE" AS code,
               "DESCRIPTION" AS descr
        FROM read_csv_auto('{(SYNTHEA / "conditions.csv").as_posix()}', header=true,
                           all_varchar=true)
    """)
    con.execute("""
        CREATE OR REPLACE TABLE syn_dm AS
        SELECT pid,
               count(DISTINCT dt) AS dx_days,
               count(*)           AS dx_rows,
               -- re-assertion: the SAME code on more than one date
               max(same_code_dates) AS max_same_code_dates
        FROM (
            SELECT pid, dt, code,
                   count(DISTINCT dt) OVER (PARTITION BY pid, code) AS same_code_dates
            FROM syn_cond
            WHERE lower(descr) LIKE '%diabet%' AND lower(descr) NOT LIKE '%pre%'
        )
        GROUP BY pid
    """)
    pats = con.execute(f"""
        SELECT count(*) FROM read_csv_auto(
          '{(SYNTHEA / "patients.csv").as_posix()}', header=true, all_varchar=true)
    """).fetchone()[0]
    ref_pos, recurring = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE max_same_code_dates >= 2) "
        "FROM syn_dm").fetchone()

    # A "2+ claims" rule against a reference standard drawn from the same rows:
    # every positive is a true positive, and there are no false positives at all.
    two_plus = con.execute(
        "SELECT count(*) FROM syn_dm WHERE dx_days >= 2").fetchone()[0]
    fp, fn = 0, ref_pos - two_plus

    report = FitnessReport(dataset=m.name, gates=[
        fitness.gate_recurrence(ref_pos, recurring),
        fitness.gate_misclassification(fp, fn),
        fitness.gate_covariation(m.covariation_preserved, m.covariation_evidence),
        fitness.gate_independence(m.reference_independent, m.reference_evidence),
    ])

    print(f"  patients                  : {pats:,}")
    print(f"  reference positives       : {ref_pos:,} (disease module fired)")
    print(f"  same code on 2+ dates     : {recurring:,}")
    print("\n  FITNESS GATES")
    for g in report.gates:
        mark = {Verdict.PASS: "PASS", Verdict.FAIL: "FAIL",
                Verdict.UNKNOWN: "????"}[g.verdict]
        print(f"    [{mark}] {g.gate}  {g.title}")
        print(f"           {g.measured}")
    print(f"\n  VERDICT: {report.verdict_line()}")

    return {
        "dataset": m.name, "population": pats, "reference_positive": ref_pos,
        "recurring": recurring,
        "can_report_validity": report.can_report_validity,
        "gates": [{"gate": g.gate, "title": g.title, "verdict": g.verdict.value,
                   "measured": g.measured, "why": g.why_it_matters,
                   "evidence": g.evidence} for g in report.gates],
    }


def main() -> int:
    if not DB.exists():
        print(f"warehouse not found at {DB}\nrun:  cd dbt && dbt build")
        return 1
    con = duckdb.connect(str(DB), read_only=False)
    results = {"desynpuf": desynpuf(con), "synthea": synthea(con)}

    OUT.mkdir(exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT / 'results.json'}")

    from whocounts import report
    page = report.write(OUT / "results.json", ROOT / "report" / "index.html")
    print(f"wrote {page}")

    rule("BOTTOM LINE")
    for k in ("desynpuf", "synthea"):
        r = results[k]
        failed = [g["gate"] for g in r["gates"] if g["verdict"] != "pass"]
        print(f"  {k:10} validity reportable: {str(r['can_report_validity']):5}   "
              f"failed gates: {', '.join(failed) if failed else 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
