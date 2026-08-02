"""Dataset manifests — what each publisher says about its own data.

Gates G3 and G4 cannot be computed. They have to be read off the documentation
and recorded, once, with a citation. That is what a manifest is: the part of
data quality that lives in a PDF instead of in the file.

Both manifests here were written by reading the publisher's own manual, and
both quotes are verbatim.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DatasetManifest:
    key: str
    name: str
    publisher: str
    url: str
    license: str
    # G3: does the publisher say inter-variable relationships survive?
    covariation_preserved: bool | None
    covariation_evidence: str
    # G4: is the reference standard independent of the scored signals?
    reference_standard: str
    reference_independent: bool
    reference_evidence: str


DESYNPUF = DatasetManifest(
    key="desynpuf",
    name="CMS 2008–2010 Data Entrepreneurs' Synthetic Public Use File (DE-SynPUF), Sample 1",
    publisher="Centers for Medicare & Medicaid Services",
    url=("https://www.cms.gov/data-research/statistics-trends-and-reports/"
         "medicare-claims-synthetic-public-use-files/"
         "cms-2008-2010-data-entrepreneurs-synthetic-public-use-file-de-synpuf"),
    license="Public domain, free download, no DUA",
    covariation_preserved=False,
    covariation_evidence=(
        'DE-SynPUF User Manual, Appendix A: "much of the interdependence and '
        'co-variation among variables has been altered on purpose to reduce the '
        'risk of re-identification, which significantly diminishes the true '
        'analytic utility of the file to produce reliable univariate and '
        'multivariate statistics such as conditional correlations and '
        'regression coefficients." Section 6 adds that "analyses using the '
        'DE-SynPUF to draw inferences about Medicare beneficiaries, providers, '
        'or the Medicare program will be misleading and often incorrect."'),
    reference_standard="CCW chronic condition flag SP_DIABETES in the beneficiary summary",
    reference_independent=False,
    reference_evidence=(
        "The CCW chronic condition indicators are themselves claims-derived "
        "algorithms — CMS describes them as searching administrative claims for "
        "specific diagnosis, MS-DRG or procedure codes as a proxy for treatment. "
        "They are not chart-validated truth, so scoring a claims phenotype "
        "against them compares two algorithms over the same source data."),
)


SYNTHEA = DatasetManifest(
    key="synthea",
    name="Synthea sample synthetic patient records (CSV, latest)",
    publisher="MITRE Corporation",
    url="https://synthetichealth.github.io/synthea/",
    license="Apache 2.0, free download",
    covariation_preserved=True,
    covariation_evidence=(
        "Synthea generates records forward from disease modules rather than by "
        "perturbing real records, so relationships between a condition and its "
        "downstream labs, medications and encounters are generated intact. "
        "Published validation nonetheless found it models demographics and "
        "service probability well but heterogeneous outcomes poorly "
        "(Chen et al., JAMIA Open / PMC6416981)."),
    reference_standard="conditions.csv onset record emitted by the disease module",
    reference_independent=True,
    reference_evidence=(
        "The condition record is emitted by the generative module itself rather "
        "than inferred from claims, so it is independent of the observable "
        "signals a phenotype would use. This is the one gate Synthea passes "
        "cleanly, and it is why the dataset is attractive for this work before "
        "you measure G1 and G2."),
)


ALL: dict[str, DatasetManifest] = {d.key: d for d in (DESYNPUF, SYNTHEA)}
