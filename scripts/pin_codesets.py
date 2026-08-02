"""Extract the committed code-set subsets from the full CMS releases.

The full ICD-10-CM file is ~4 MB per fiscal year and belongs to CMS, so it is
downloaded rather than committed. What IS committed is the diabetes family for
each vintage — a few hundred lines a reviewer can read in a minute and check
against CMS themselves. Regenerate with:

    python scripts/fetch_data.py && python scripts/pin_codesets.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from whocounts import icd  # noqa: E402

# Family prefixes are deliberately broad here: the pin captures the whole
# E08-E13 block so a narrower phenotype can be resolved against it later
# without another download.
FAMILIES = {"diabetes": ("E08", "E09", "E10", "E11", "E13")}
# FY2022 is the vintage the present-data window is measured under; FY2025 and
# FY2026 are the pair that shows the drift.
YEARS = (2022, 2025, 2026)


def main() -> int:
    out = ROOT / "codesets"
    out.mkdir(exist_ok=True)
    wrote = 0
    for family, prefixes in FAMILIES.items():
        for year in YEARS:
            rel = icd.load(year)
            if rel is None:
                print(f"  skip  FY{year} — not downloaded "
                      f"(run scripts/fetch_data.py)")
                continue
            codes = sorted(rel.match_prefix(prefixes))
            path = out / f"{family}_icd10cm_fy{year}.txt"
            body = "\n".join(f"{c} {rel.descriptions[c]}" for c in codes)
            path.write_text(body + "\n", encoding="utf-8")
            print(f"  wrote {path.name}  ({len(codes)} codes)")
            wrote += 1
    if not wrote:
        print("nothing pinned")
        return 1

    a, b = YEARS[0], YEARS[-1]
    drift = icd.prefix_drift(FAMILIES["diabetes"], a, b)
    if drift:
        print(f"\ndrift FY{a} -> FY{b}: {drift.describe()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
