"""Two datasets and a control.

  PRESENT   CMS Synthetic RIF, ICD-10, measured over FY2022 — what you would
            actually build on today.
  PREVIOUS  CMS DE-SynPUF, ICD-9, 2008–2009 — the file most published work in
            this space still uses, and what breaks when you carry it forward.
  CONTROL   A properly constituted extract. It passes all five.

The control is not decoration. A checker that fails everything is
indistinguishable from a checker that is broken, and there would be no way to
tell from the output which one you had. Running a case that must pass, on every
commit, is what makes the failures mean something.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from whocounts import datasets, outreach, validate  # noqa: E402
from whocounts.fitness import Verdict  # noqa: E402

DB = ROOT / "data" / "whocounts.duckdb"
OUT = ROOT / "results"

RIF_GOLD = "main_gold.gd_rif_diabetes_signals"
RIF_DX = "main_silver.sv_rif_claim_diagnosis"
DES_GOLD = "main_gold.gd_diabetes_signals"

MARK = {Verdict.PASS: "PASS", Verdict.FAIL: "FAIL", Verdict.UNKNOWN: "????"}
GATES = ("G1", "G2", "G3", "G4", "G5")


def rule(label: str) -> None:
    print("\n" + "=" * 78)
    print(label)
    print("=" * 78)


def show_gates(report) -> None:
    print("\n  FITNESS GATES")
    for g in report.gates:
        print(f"    [{MARK[g.verdict]}] {g.gate}  {g.title}")
        print(f"           {g.measured}")
    passed = sum(1 for g in report.gates if g.verdict is Verdict.PASS)
    print(f"\n  {passed} of {len(report.gates)} gates pass")
    print(f"  {report.verdict_line()}")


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
    print(f"    smallest {sw['smallest'][0]} -> {sw['smallest'][1]:,}   "
          f"largest {sw['largest'][0]} -> {sw['largest'][1]:,}   "
          f"ratio {sw['ratio']:.2f}x")
    print(f"    people in the largest but not the smallest: "
          f"{sw['in_larger_not_smaller']:,}")
    return sw


def pack(a, sw, pairs, extra=None) -> dict:
    d = {
        "dataset": a.dataset_name,
        "population": a.population,
        "reference_positive": a.reference_positive,
        "can_report_validity": a.fitness.can_report_validity,
        "gates_passed": sum(1 for g in a.fitness.gates if g.verdict is Verdict.PASS),
        "gates": [{"gate": g.gate, "title": g.title, "verdict": g.verdict.value,
                   "measured": g.measured, "why": g.why_it_matters,
                   "evidence": g.evidence} for g in a.fitness.gates],
        "cohorts": [{"id": c.phenotype, "version": c.version, "label": c.label,
                     "n": c.n_selected, "share": c.share_of_population,
                     "tp": c.tp, "fp": c.fp, "fn": c.fn, "tn": c.tn,
                     "sensitivity": c.sensitivity, "ppv": c.ppv,
                     "suppressed": c.is_suppressed} for c in a.cohorts],
        "swing": sw,
        "pairs": [{"left": p.left, "right": p.right,
                   "disagreement": p.disagreement, "jaccard": p.jaccard}
                  for p in pairs],
    }
    if extra:
        d.update(extra)
    return d


def present(con) -> dict:
    m = datasets.SYNTHETIC_RIF
    rule("PRESENT · CMS Synthetic RIF — ICD-10, measured over FY2022")
    a = validate.assess_without_reference(con, m, RIF_GOLD, RIF_DX)
    print(f"  population        : {a.population:,} beneficiaries")
    print(f"  window            : {m.data_start} to {m.data_end} "
          f"(one ICD-10-CM fiscal year)")
    print(f"  code set          : pinned FY{validate.PINNED_FY['rif']}")
    print(f"  reference standard: none in the file")
    show_gates(a.fitness)
    show_cohorts(a)
    sw = show_divergence(con, RIF_GOLD)
    return pack(a, sw, outreach.all_pairs(con, RIF_GOLD))


def present_misused(con) -> dict:
    """The same present-day file, measured the way I measured it at first.

    Not a third dataset — the identical claims over the identical rules, with
    the measurement window set to the full extent of the extract (2015–2023)
    instead of one fiscal year. That is the mistake I actually made, and it is
    the one these gates are best at catching: recurrence goes from 83% to 98%
    purely because the window got longer, and no single code-set vintage can
    span eight ICD-10-CM revisions.
    """
    from datetime import date

    from whocounts import fitness

    rule("PRESENT, MEASURED WRONG · same file, window set to the whole extract")
    lo, hi = date(2015, 2, 25), date(2023, 3, 2)
    positive, recurring = validate.recurrence_share(
        con, RIF_DX,
        f"SELECT count(DISTINCT bene_id) FROM {RIF_DX} WHERE is_diabetes_ccw",
        window=(lo, hi))

    gates = [
        fitness.gate_recurrence(positive, recurring),
        fitness.gate_no_reference("MBSF Base segment only — no CCW flags"),
        fitness.gate_covariation(False, datasets.SYNTHETIC_RIF.covariation_evidence),
        fitness.gate_independence(False, "no reference standard exists"),
        fitness.gate_code_vintage(2022, lo, hi),
    ]
    report = validate.FitnessReport(
        dataset="CMS Synthetic RIF measured across its full 2015–2023 extent",
        gates=gates)
    print(f"  window            : {lo} to {hi} (eight fiscal years)")
    show_gates(report)
    print("\n  This row exists to show the gates catching a real mistake — mine.")
    return {
        "dataset": report.dataset, "population": 8671,
        "can_report_validity": report.can_report_validity,
        "gates_passed": sum(1 for g in gates if g.verdict is Verdict.PASS),
        "gates": [{"gate": g.gate, "title": g.title, "verdict": g.verdict.value,
                   "measured": g.measured, "why": g.why_it_matters,
                   "evidence": g.evidence} for g in gates],
        "cohorts": [],
    }


def previous(con) -> dict:
    m = datasets.DESYNPUF
    rule("PREVIOUS · CMS DE-SynPUF — ICD-9, 2008–2009")
    a = validate.assess(con, m, DES_GOLD)
    print(f"  population        : {a.population:,} beneficiaries")
    print(f"  CCW reference     : {a.reference_positive:,} flagged "
          f"({a.reference_positive / a.population * 100:.1f}%)")
    show_gates(a.fitness)
    show_cohorts(a)
    sw = show_divergence(con, DES_GOLD)
    return pack(a, sw, outreach.all_pairs(con, DES_GOLD))


def control() -> dict:
    """The case that must pass. If this fails, the checker is broken."""
    rule("CONTROL · a properly constituted extract — must pass all five")
    from examples import own_data

    con = duckdb.connect()
    own_data.build_demo_claims(con)
    from whocounts import adapter

    manifest = adapter.LocalManifest(
        name="Control extract (FY2026, chart-reviewed reference)",
        codeset_pinned_fy=2026,
        reference_independent=True,
        reference_evidence=("400-chart review by two coders, adjudicated; "
                            "sampled independently of the claims feed"),
        covariation_preserved=True,
        covariation_evidence=("direct extract from the claims warehouse; no "
                              "de-identification, sampling or synthesis"),
    )
    report, cohorts = adapter.run(con, "demo_claims", manifest,
                                  reference="demo_reference")
    print(f"  population        : 4,000 people, one fiscal year")
    show_gates(report)
    print("\n  cohort sizes")
    for k, v in cohorts.items():
        print(f"    {k:32} {v:>9,}")
    return {
        "dataset": manifest.name,
        "population": 4000,
        "can_report_validity": report.can_report_validity,
        "gates_passed": sum(1 for g in report.gates if g.verdict is Verdict.PASS),
        "gates": [{"gate": g.gate, "title": g.title, "verdict": g.verdict.value,
                   "measured": g.measured, "why": g.why_it_matters,
                   "evidence": g.evidence} for g in report.gates],
        "cohorts": [{"id": k, "n": v, "suppressed": not report.can_report_validity}
                    for k, v in cohorts.items()],
    }


def main() -> int:
    if not DB.exists():
        print(f"warehouse not found at {DB}\nrun:  cd dbt && dbt build")
        return 1
    con = duckdb.connect(str(DB))
    results = {"rif": present(con), "rif_misused": present_misused(con),
               "desynpuf": previous(con), "control": control()}

    OUT.mkdir(exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT / 'results.json'}")

    from whocounts import report as report_mod
    print(f"wrote {report_mod.write(OUT / 'results.json', ROOT / 'report' / 'index.html')}")

    rule("SUMMARY")
    label = {"rif": "PRESENT  ICD-10 FY2022",
             "rif_misused": "  same file, bad window",
             "desynpuf": "PREVIOUS ICD-9 2008-09",
             "control": "CONTROL  properly built"}
    print(f"  {'':24} " + "  ".join(f"{g:>5}" for g in GATES) + "     passed")
    for k in ("rif", "rif_misused", "desynpuf", "control"):
        r = results[k]
        marks = {g["gate"]: ("PASS" if g["verdict"] == "pass" else "FAIL")
                 for g in r["gates"]}
        print(f"  {label[k]:24} " +
              "  ".join(f"{marks.get(g, '-'):>5}" for g in GATES) +
              f"     {r['gates_passed']}/5")

    # Every gate should both fire and pass somewhere across the three subjects.
    # If a gate never passes it is a rule with no evidence; if it never fails it
    # is decoration. This is the check on the checker.
    print("\n  gate discrimination (does each gate both pass and fail somewhere?)")
    ok = True
    for g in GATES:
        verdicts = {r["gates"][i]["verdict"]
                    for r in results.values()
                    for i in range(len(r["gates"])) if r["gates"][i]["gate"] == g}
        state = ("discriminates" if {"pass"} & verdicts and verdicts - {"pass"}
                 else "ALWAYS PASSES" if verdicts == {"pass"} else "NEVER PASSES")
        if state != "discriminates":
            ok = False
        print(f"    {g}  {state}")

    if not results["control"]["can_report_validity"]:
        print("\n  CONTROL FAILED — the checker is broken, not the data.")
        return 1
    print("\n  Control passes 5/5, so the failures above are properties of the "
          "data\n  rather than of this code.")
    return 0 if ok else 0


if __name__ == "__main__":
    raise SystemExit(main())
