"""Download the public datasets. Nothing here needs an account or a key.

Two CMS files and the ICD-10-CM code releases they are measured under:

  present   Synthetic Medicare Enrollment, FFS Claims and Part D Events —
            ICD-10, claims 2015–2023. About 840 MB, mostly carrier claims.
  previous  DE-SynPUF Sample 1 — ICD-9, claims 2008–2010. About 200 MB.
  codes     ICD-10-CM code descriptions, one file per fiscal year.

Everything is public domain or free with no data use agreement, and all of it
is gitignored so the repository stays small and nobody is redistributing
someone else's file.
"""

from __future__ import annotations

import io
import shutil
import tempfile
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RIF = ROOT / "data" / "rif"
ICD = ROOT / "data" / "icd"

# ICD-10-CM is republished every 1 October. FY2022 is the vintage the present
# window is measured under; FY2025 and FY2026 are the pair that shows the
# drift. The committed subsets under codesets/ are derived from these, so the
# gates still run if this download fails.
ICD_YEARS = (2022, 2025, 2026)

CMS = ("https://www.cms.gov/Research-Statistics-Data-and-Systems/"
       "Downloadable-Public-Use-Files/SynPUFs/Downloads")
DCMS = "https://data.cms.gov/sites/default/files/2023-04"

# The current ICD-10 release, 2015-2023. These are content-addressed paths, so
# they change if CMS republishes; the collection page is linked in the error
# path below. About 840 MB unpacked, mostly carrier claims.
RIF_DOWNLOADS = [
    (f"{DCMS}/831cfb41-3a7a-4ce0-b02f-04d27df56b31/beneficiary_2022.csv",
     "beneficiary_2022.csv"),
    (f"{DCMS}/67157de9-d962-4af0-bf0e-3578b3afec58/inpatient.csv",
     "inpatient.csv"),
    (f"{DCMS}/c3d8a962-c6b8-4a59-adb5-f0495cc81fda/Outpatient.zip",
     "outpatient.csv"),
    (f"{DCMS}/b6fe03a8-82e2-49b7-a9fe-9eb68c8ac4d0/Carrier.zip",
     "carrier.csv"),
]

DOWNLOADS = [
    # The 2009 summary carries the CCW flags covering the 2008-09 reference
    # period, which is the window every phenotype here runs over.
    (f"{CMS}/DE1_0_2009_Beneficiary_Summary_File_Sample_1.zip",
     "DE1_0_2009_Beneficiary_Summary_File_Sample_1.csv"),
    (f"{CMS}/DE1_0_2008_to_2010_Inpatient_Claims_Sample_1.zip",
     "DE1_0_2008_to_2010_Inpatient_Claims_Sample_1.csv"),
    (f"{CMS}/DE1_0_2008_to_2010_Outpatient_Claims_Sample_1.zip",
     "DE1_0_2008_to_2010_Outpatient_Claims_Sample_1.csv"),
]

FALLBACKS: dict[str, str] = {}


MAX_ARCHIVE_BYTES = 2 * 1024**3
MAX_MEMBER_BYTES = 2 * 1024**3


def _read_bounded(response):
    data = response.read(MAX_ARCHIVE_BYTES + 1)
    if len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("Download exceeds the size limit")
    return data


def _extract_expected(z: zipfile.ZipFile, dest: Path, name: str) -> None:
    # Copy only the file this pipeline actually consumes, never archive paths.
    matches = [
        item for item in z.infolist()
        if not item.is_dir() and PurePosixPath(item.filename).name.casefold() == name.casefold()
    ]
    if len(matches) != 1 or matches[0].file_size > MAX_MEMBER_BYTES:
        raise ValueError("Archive does not contain exactly one expected, bounded file")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest, delete=False) as output:
            temp = Path(output.name)
            with z.open(matches[0]) as source:
                shutil.copyfileobj(source, output)
        temp.replace(dest / name)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def fetch(url: str, sentinel: str, dest: Path) -> bool:
    if (dest / sentinel).exists():
        print(f"  have    {sentinel}")
        return True
    for candidate in (url, FALLBACKS.get(url)):
        if not candidate:
            continue
        try:
            print(f"  get     {candidate.rsplit('/', 1)[-1]} …", end="", flush=True)
            with urllib.request.urlopen(candidate, timeout=600) as resp:
                blob = _read_bounded(resp)
            if candidate.lower().endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(blob)) as z:
                    _extract_expected(z, dest, sentinel)
            else:
                (dest / sentinel).write_bytes(blob)
            print(f" ok ({len(blob) / 1e6:.0f} MB)")
            return True
        except Exception as exc:  # noqa: BLE001 — report and try the fallback
            print(f" failed ({type(exc).__name__})")
    return False


def fetch_icd() -> list[str]:
    """Official CMS code description files, one per fiscal year."""
    missing = []
    ICD.mkdir(parents=True, exist_ok=True)
    for year in ICD_YEARS:
        dest = ICD / f"fy{year}"
        if (dest / f"icd10cm_codes_{year}.txt").exists():
            print(f"  have    ICD-10-CM FY{year}")
            continue
        url = (f"https://www.cms.gov/files/zip/"
               f"{year}-code-descriptions-tabular-order.zip")
        dest.mkdir(parents=True, exist_ok=True)
        try:
            print(f"  get     ICD-10-CM FY{year} …", end="", flush=True)
            with urllib.request.urlopen(url, timeout=300) as resp:
                blob = _read_bounded(resp)
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                _extract_expected(z, dest, f"icd10cm_codes_{year}.txt")
            print(f" ok ({len(blob) / 1e6:.1f} MB)")
        except Exception as exc:  # noqa: BLE001
            print(f" failed ({type(exc).__name__})")
            missing.append(f"icd10cm_fy{year}")
    return missing


def main() -> int:
    missing: list[str] = []

    print(f"ICD-10-CM code releases -> {ICD}")
    icd_missing = fetch_icd()
    if icd_missing:
        print("  (gates still run — codesets/ ships the pinned diabetes subset)")

    RIF.mkdir(parents=True, exist_ok=True)
    print(f"current ICD-10 release (2015–2023) -> {RIF}")
    missing += [s for url, s in RIF_DOWNLOADS if not fetch(url, s, RIF)]

    RAW.mkdir(parents=True, exist_ok=True)
    print(f"\nhistorical comparators -> {RAW}")
    missing += [s for url, s in DOWNLOADS if not fetch(url, s, RAW)]

    if missing:
        print("\ncould not fetch:", ", ".join(missing))
        print("These are content-addressed paths and CMS does republish them.")
        print("Current file lists live at:")
        print("  https://data.cms.gov/collection/synthetic-medicare-enrollment-"
              "fee-for-service-claims-and-prescription-drug-event")
        print("  https://www.cms.gov/data-research/statistics-trends-and-reports/"
              "medicare-claims-synthetic-public-use-files")
        return 1
    print("\nall data present. next:  cd dbt && dbt build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
