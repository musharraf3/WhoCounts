"""Dataset manifests — what each publisher says about its own data.

Gates G3 and G4 cannot be computed. They have to be read off the documentation
and recorded, once, with a citation. That is what a manifest is: the part of
data quality that lives in a PDF instead of in the file.

Both manifests here were written by reading the publisher's own manual, and
both quotes are verbatim.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class DatasetManifest:
    key: str
    name: str
    publisher: str
    url: str
    license: str
    # G5: what code system the claims speak, and over what period. A phenotype
    # is only applicable to claims coded the same way, in a period the code
    # set's vintage covers.
    code_system: str
    data_start: date
    data_end: date
    # G3: does the publisher say inter-variable relationships survive?
    covariation_preserved: bool | None
    covariation_evidence: str
    # G4: is the reference standard independent of the scored signals?
    reference_standard: str
    reference_independent: bool
    reference_evidence: str
    # Set when the dataset's code system cannot be applied to a current claim.
    code_system_retired: str = ""


DESYNPUF = DatasetManifest(
    key="desynpuf",
    name="CMS 2008–2010 Data Entrepreneurs' Synthetic Public Use File (DE-SynPUF), Sample 1",
    publisher="Centers for Medicare & Medicaid Services",
    url=("https://www.cms.gov/data-research/statistics-trends-and-reports/"
         "medicare-claims-synthetic-public-use-files/"
         "cms-2008-2010-data-entrepreneurs-synthetic-public-use-file-de-synpuf"),
    license="Public domain, free download, no DUA",
    code_system="ICD-9-CM",
    data_start=date(2008, 1, 1),
    data_end=date(2010, 12, 31),
    code_system_retired=("ICD-9-CM was retired for US claims on 1 October 2015. "
                         "A phenotype written against this data cannot be "
                         "applied to any claim submitted since."),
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
    code_system="SNOMED CT",
    data_start=date(2015, 1, 1),
    data_end=date(2026, 12, 31),
    code_system_retired=("Synthea's native export speaks SNOMED CT, not a "
                         "billing code system. Nothing here exercises the "
                         "ICD-10-CM code set a claims phenotype actually runs "
                         "on, so the code list cannot be validated at all."),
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


SYNTHETIC_RIF = DatasetManifest(
    key="rif",
    name="CMS Synthetic Medicare Enrollment, FFS Claims and Part D Events (RIF), 2015–2023",
    publisher="Centers for Medicare & Medicaid Services",
    url=("https://data.cms.gov/collection/synthetic-medicare-enrollment-"
         "fee-for-service-claims-and-prescription-drug-event"),
    license="Public, free download, no DUA",
    code_system="ICD-10-CM",
    data_start=date(2015, 2, 25),
    data_end=date(2023, 3, 2),
    code_system_retired="",
    covariation_preserved=False,
    covariation_evidence=(
        'Synthetic RIF User Guide (May 2023), §1: these files "have very limited '
        'inferential research value and should not be used draw conclusions about '
        'Medicare beneficiaries due to the synthetic processes used to create the '
        'files." §2.1 adds that the data "should not be used for clinical discovery '
        'and scientific inference." CMS\'s own comparison against real claims (§5.1) '
        'found few association rules in common, noting "the synthetic data will '
        'typically only use one code for diabetes while the real data might have '
        'dozens of different diabetes codes indicating various stages of disease."'),
    reference_standard="none — the file ships the MBSF Base segment only",
    reference_independent=False,
    reference_evidence=(
        "The beneficiary file carries 185 columns of enrollment, entitlement, "
        "plan and dual-status detail and not one chronic-condition indicator. "
        "The MBSF Chronic Conditions segment, which is where CCW flags live, is "
        "not part of this release. There is no standard in the file to score a "
        "phenotype against."),
)


ALL: dict[str, DatasetManifest] = {
    d.key: d for d in (SYNTHETIC_RIF, DESYNPUF, SYNTHEA)}
