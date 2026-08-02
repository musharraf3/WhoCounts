"""Command line entry point.

    whocounts gates                 run the five gates on the public datasets
    whocounts check <claims.csv>    run them on your own extract
    whocounts codeset --fy 2026     show a pinned code set and its drift
    whocounts report                rebuild the HTML report from results.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MARK = {"pass": "PASS", "fail": "FAIL", "unknown": "????"}


def _print_report(report) -> None:
    for g in report.gates:
        print(f"  [{MARK[g.verdict.value]}] {g.gate}  {g.title}")
        print(f"         {g.measured}")
    print(f"\n  {report.verdict_line()}")


def cmd_gates(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    from evals import run_all
    return run_all.main()


def cmd_check(args: argparse.Namespace) -> int:
    import duckdb

    from . import adapter

    manifest = adapter.LocalManifest(
        name=args.name or Path(args.claims).stem,
        codeset_pinned_fy=args.pin,
        reference_independent=args.reference_independent,
        reference_evidence=args.reference_evidence or "",
        covariation_preserved=(None if args.covariation is None
                               else bool(args.covariation)),
        has_reference=bool(args.reference),
    )
    con = duckdb.connect(args.db or ":memory:")
    report, cohorts = adapter.run(con, args.claims, manifest,
                                  reference=args.reference)
    print(f"\n{manifest.name}\n" + "=" * len(manifest.name))
    _print_report(report)
    print("\n  cohort sizes")
    for k, v in cohorts.items():
        print(f"    {k:22} {v:>9,}")
    if not report.can_report_validity:
        print("\n  Validity metrics are suppressed. Cohort sizes above still "
              "count rows and remain valid.")
    return 0 if report.can_report_validity else 2


def cmd_codeset(args: argparse.Namespace) -> int:
    from . import codesets, icd

    cs = codesets.DIABETES_ICD10.pin(args.fy)
    codes = cs.resolve()
    if codes is None:
        print(f"FY{args.fy} not available. Run scripts/fetch_data.py, "
              f"or use a pinned year (2025, 2026).")
        return 1
    print(f"{cs.name} @ FY{args.fy} — {len(codes)} codes")
    print(f"source: {cs.source}")
    if args.list:
        rel = icd.resolve(args.fy)
        for c in sorted(codes):
            print(f"  {c:10} {rel.descriptions.get(c, '')}")
    drift = icd.prefix_drift(cs.prefixes, args.fy - 1, args.fy)
    if drift:
        print(f"\ndrift FY{args.fy - 1} -> FY{args.fy}: {drift.describe()}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from . import report
    src = ROOT / "results" / "results.json"
    if not src.exists():
        print("no results.json — run `whocounts gates` first")
        return 1
    print(report.write(src, ROOT / "report" / "index.html"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="whocounts", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("gates", help="run the gates on the public datasets"
                   ).set_defaults(fn=cmd_gates)

    c = sub.add_parser("check", help="run the gates on your own extract")
    c.add_argument("claims", help="CSV/parquet path or table name: person_id, "
                                  "claim_id, claim_date, source, part, dx_code")
    c.add_argument("--reference", help="CSV/parquet or table: person_id, has_condition")
    c.add_argument("--db", help="DuckDB file (default in-memory)")
    c.add_argument("--name", help="label for the report")
    c.add_argument("--pin", type=int, metavar="FY",
                   help="ICD-10-CM fiscal year to pin the code set to, e.g. 2026")
    c.add_argument("--reference-independent", action="store_true",
                   help="the reference standard was produced independently of "
                        "these claims (e.g. chart review)")
    c.add_argument("--reference-evidence", help="how the reference was produced")
    c.add_argument("--covariation", type=int, choices=[0, 1], default=None,
                   help="1 if nothing upstream altered relationships between "
                        "variables; 0 if something did; omit if unknown")
    c.set_defaults(fn=cmd_check)

    s = sub.add_parser("codeset", help="show a pinned code set and its drift")
    s.add_argument("--fy", type=int, default=2026)
    s.add_argument("--list", action="store_true", help="print every code")
    s.set_defaults(fn=cmd_codeset)

    sub.add_parser("report", help="rebuild the HTML report"
                   ).set_defaults(fn=cmd_report)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
