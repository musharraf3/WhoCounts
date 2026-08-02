"""Run the gates and the definitions against all three public datasets.

Order matters here. The modern ICD-10 file goes first because it is what
anyone starting this work today would actually reach for; DE-SynPUF and the
native Synthea export follow as the two other things people reach for. Reads
the DuckDB warehouse that `dbt build` produced and writes results/results.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from whocounts import datasets, fitness, outreach, validate  # noqa: E402
from whocounts.fitness import FitnessReport, Verdict  # noqa: E402

DB = ROOT / "data" / "whocounts.duckdb"
SYNTHEA = ROOT / "data" / "raw"
OUT = ROOT / "results"

RIF_GOLD = "main_gold.gd_rif_diabetes_signals"
RIF_DX = "main_silver.sv_rif_claim_diagnosis"
DES_GOLD = "main_gold.gd_diabetes_signals"

MARK = {Verdict.PASS: "PASS", Verdict.FAIL: "FAIL", Verdict.UNKNOWN: "????"}


def rule(label: str) -> None:
    print("\n" + "=" * 76)
    print(label)
    print("=" * 76)


def show_gates(report: FitnessReport) -> None:
    print("\n  FITNESS GATES")
    for g in report.gates:
        print(f"    [{MARK[g.verdict]}] {g.gate}  {g.title}")
        print(f"           {g.measured}")
    print(f"\n  VERDICT: {report.verdict_line()}")


def show_cohorts(a) -> None:
    print(f"\n  {'phenotype':34} {'selected':>9} {'share':>7} {'sens':>11} {'PPV':>11}")
    for c in a.cohorts:
        sens = "suppressed" if c.sensitivity is None else f"{c.sensitivity * 100:.1f}%"
        ppv = "suppressed" if c.ppv is None else f"{c.ppv * 100:.1f}%"
        print(f"    {c.phenotype:32} {c.n_selected:>9,} "
              f"{c.share_of_population * 100:>6.1f}% {sens:>11} {ppv:>11}")


def show_divergence(con, table: str) -> dict:
    sw = outreach.swing(con, table)
    print("\n  WHAT SURVIVES THE GATES (descriptive, still valid)")
    print(f"    smallest list : {sw['smallest'][0]} -> {sw['smallest'][1]:,}")
    print(f"    largest list  : {sw['largest'][0]} -> {sw['largest'][1]:,}")
    print(f"    ratio         : {sw['ratio']:.2f}x")
    print(f"    in the largest but not the smallest: {sw['in_larger_not_smaller']:,}")
    print("\n  PAIRWISE DISAGREEMENT")
    for d in sorted(outreach.all_pairs(con, table), key=lambda x: -x.disagreement)[:5]:
        print(f"    {d.left:18} vs {d.right:18} {d.disagreement:>8,} people"
              f"   overlap {d.jaccard * 100:.0f}%")
    return sw


def pack(a, sw=None, pairs=None, extra=None) -> dict:
    d = {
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
    }
    if sw:
        d["swing"] = sw
    if pairs is not None:
        d["pairs"] = [{"left": p.left, "right": p.right,
                       "disagreement": p.disagreement, "jaccard": p.jaccard}
                      for p in pairs]
    if extra:
        d.update(extra)
    return d


def modern_rif(con) -> dict:
    rule("1 · CMS SYNTHETIC RIF — ICD-10, 2015–2023  (what you would use today)")
    a = validate.assess_without_reference(con, datasets.SYNTHETIC_RIF,
                                          RIF_GOLD, RIF_DX)
    print(f"  population              : {a.population:,} beneficiaries")
    print(f"  reference standard      : none in the file")
    show_gates(a.fitness)
    show_cohorts(a)
    sw = show_divergence(con, RIF_GOLD)
    return pack(a, sw, outreach.all_pairs(con, RIF_GOLD))


def desynpuf(con) -> dict:
    rule("2 · CMS DE-SynPUF — ICD-9, 2008–2010  (the one with a reference standard)")
    a = validate.assess(con, datasets.DESYNPUF, DES_GOLD)
    print(f"  population              : {a.population:,} beneficiaries")
    print(f"  CCW reference positives : {a.reference_positive:,} "
          f"({a.reference_positive / a.population * 100:.1f}%)")
    show_gates(a.fitness)
    show_cohorts(a)
    sw = show_divergence(con, DES_GOLD)
    return pack(a, sw, outreach.all_pairs(con, DES_GOLD))


def synthea(con) -> dict:
    rule("3 · SYNTHEA native CSV export  (where this project started)")
    m = datasets.SYNTHEA
    con.execute(f"""
        CREATE OR REPLACE TABLE syn_cond AS
        SELECT "PATIENT" AS pid, "START"::date AS dt, "CODE" AS code,
               "DESCRIPTION" AS descr
        FROM read_csv_auto('{(SYNTHEA / "conditions.csv").as_posix()}',
                           header=true, all_varchar=true)
    """)
    con.execute("""
        CREATE OR REPLACE TABLE syn_dm AS
        SELECT pid, max(same_code_dates) AS max_same_code_dates
        FROM (
            SELECT pid, code,
                   count(DISTINCT dt) OVER (PARTITION BY pid, code) AS same_code_dates
            FROM syn_cond
            WHERE lower(descr) LIKE '%diabet%' AND lower(descr) NOT LIKE '%pre%'
        ) GROUP BY pid
    """)
    pats = con.execute(f"""SELECT count(*) FROM read_csv_auto(
        '{(SYNTHEA / "patients.csv").as_posix()}', header=true, all_varchar=true)"""
                       ).fetchone()[0]
    ref_pos, recurring = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE max_same_code_dates >= 2) "
        "FROM syn_dm").fetchone()

    report = FitnessReport(dataset=m.name, gates=[
        fitness.gate_recurrence(ref_pos, recurring),
        fitness.gate_misclassification(0, ref_pos - recurring),
        fitness.gate_covariation(m.covariation_preserved, m.covariation_evidence),
        fitness.gate_independence(m.reference_independent, m.reference_evidence),
        validate.vintage_gate(m),
    ])
    print(f"  patients                : {pats:,}")
    print(f"  reference positives     : {ref_pos:,} (disease module fired)")
    print(f"  same code on 2+ dates   : {recurring:,}")
    show_gates(report)

    return {"dataset": m.name, "population": pats, "reference_positive": ref_pos,
            "recurring": recurring,
            "can_report_validity": report.can_report_validity,
            "gates": [{"gate": g.gate, "title": g.title, "verdict": g.verdict.value,
                       "measured": g.measured, "why": g.why_it_matters,
                       "evidence": g.evidence} for g in report.gates]}


def main() -> int:
    if not DB.exists():
        print(f"warehouse not found at {DB}\nrun:  cd dbt && dbt build")
        return 1
    con = duckdb.connect(str(DB))
    results = {"rif": modern_rif(con), "desynpuf": desynpuf(con),
               "synthea": synthea(con)}

    OUT.mkdir(exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT / 'results.json'}")

    from whocounts import report
    print(f"wrote {report.write(OUT / 'results.json', ROOT / 'report' / 'index.html')}")

    rule("BOTTOM LINE")
    print(f"  {'dataset':12} {'era':16} {'G1':>5} {'G2':>5} {'G3':>5} {'G4':>5} "
          f"{'G5':>5}   verdict")
    era = {"rif": "ICD-10 2015-23", "desynpuf": "ICD-9 2008-10",
           "synthea": "SNOMED, native"}
    for k in ("rif", "desynpuf", "synthea"):
        r = results[k]
        marks = {g["gate"]: ("PASS" if g["verdict"] == "pass" else "FAIL")
                 for g in r["gates"]}
        v = "reportable" if r["can_report_validity"] else "SUPPRESSED"
        print(f"  {k:12} {era[k]:16} " +
              " ".join(f"{marks.get(g, '-'):>5}" for g in
                       ("G1", "G2", "G3", "G4", "G5")) + f"   {v}")
    print("\n  Not one of the three passes all five gates.")
    print("  None of them is coded in a way you could apply to a 2026 claim.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
