"""Download the public datasets. Nothing here needs an account or a key.

DE-SynPUF is CMS's synthetic 5% Medicare sample — public domain, no data use
agreement. Synthea is MITRE's synthetic record generator sample under Apache
2.0. Between them, about 200 MB, and both are gitignored so the repository
stays small and nobody is redistributing someone else's file.
"""

from __future__ import annotations

import io
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

CMS = ("https://www.cms.gov/Research-Statistics-Data-and-Systems/"
       "Downloadable-Public-Use-Files/SynPUFs/Downloads")

DOWNLOADS = [
    # The 2009 summary carries the CCW flags covering the 2008-09 reference
    # period, which is the window every phenotype here runs over.
    (f"{CMS}/DE1_0_2009_Beneficiary_Summary_File_Sample_1.zip",
     "DE1_0_2009_Beneficiary_Summary_File_Sample_1.csv"),
    (f"{CMS}/DE1_0_2008_to_2010_Inpatient_Claims_Sample_1.zip",
     "DE1_0_2008_to_2010_Inpatient_Claims_Sample_1.csv"),
    (f"{CMS}/DE1_0_2008_to_2010_Outpatient_Claims_Sample_1.zip",
     "DE1_0_2008_to_2010_Outpatient_Claims_Sample_1.csv"),
    ("https://synthetichealth.github.io/synthea-sample-data/downloads/latest/"
     "synthea_sample_data_csv_latest.zip",
     "conditions.csv"),
]

FALLBACKS: dict[str, str] = {}


def fetch(url: str, sentinel: str) -> bool:
    if (RAW / sentinel).exists():
        print(f"  have    {sentinel}")
        return True
    for candidate in (url, FALLBACKS.get(url)):
        if not candidate:
            continue
        try:
            print(f"  get     {candidate.rsplit('/', 1)[-1]} …", end="", flush=True)
            with urllib.request.urlopen(candidate, timeout=180) as resp:
                blob = resp.read()
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                z.extractall(RAW)
            print(f" ok ({len(blob) / 1e6:.0f} MB)")
            return True
        except Exception as exc:  # noqa: BLE001 — report and try the fallback
            print(f" failed ({type(exc).__name__})")
    return False


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    print(f"downloading public data into {RAW}")
    missing = [s for url, s in DOWNLOADS if not fetch(url, s)]
    if missing:
        print("\ncould not fetch:", ", ".join(missing))
        print("CMS occasionally renames these files. The download pages are:")
        print("  https://www.cms.gov/data-research/statistics-trends-and-reports/"
              "medicare-claims-synthetic-public-use-files")
        print("  https://synthetichealth.github.io/synthea-sample-data/")
        return 1
    print("\nall data present. next:  cd dbt && dbt build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
