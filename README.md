# WhoCounts

**Before you trust a patient list, check whether your data can tell you it's right.**

Weekend Builds in Healthcare AI · #8

![WhoCounts architecture](docs/architecture.png)

---

## The question

A care-management team asks for something reasonable every quarter:

> "Call every member with diabetes who hasn't had an A1c this year."

Someone writes it as SQL. A list of names comes out. The calls go out that week. Two questions almost never get asked:

1. **How many people on this list don't have diabetes?** They get a call about a condition they don't have.
2. **How many people with diabetes aren't on it?** They needed the call and never got one. Nobody sees this one.

The standard answer is to score the definition against a reference standard and report sensitivity and PPV. This repo does that. It also does the part that gets skipped: **it checks whether the data can support that score at all, and refuses to print the metric when it can't.**

## The five gates

| | gate | how |
|---|---|---|
| **G1** | The same diagnosis code recurs at a plausible rate | computed |
| **G2** | Reference standard and signal actually disagree | computed |
| **G3** | Inter-variable relationships preserved by the publisher | declared |
| **G4** | Reference standard independent of the signals being scored | declared |
| **G5** | Code set is pinned to an ICD-10-CM vintage covering the period | computed |

G1, G2 and G5 are measured from the data. **G3 and G4 cannot be** — no amount of staring at the file reveals them. They are read off the publisher's documentation and recorded in a manifest with a citation ([`whocounts/datasets.py`](whocounts/datasets.py)).

When any gate fails, sensitivity, specificity and PPV come back as `None` and the report prints *suppressed* with the reason. Confusion counts still print, because those are counts of rows in a file and stay factual — what's suppressed is their interpretation as a measure of how well a definition finds real patients.

## Why G5 exists — a live example, this year

ICD-10-CM is republished every 1 October, so a code list is a dated artifact rather than a constant. CMS added 487 codes and retired 28 for FY2026, and one of them lands inside the diabetes family:

```
E11.A   Type 2 diabetes mellitus without complications, in remission
        effective 1 October 2025 — E08–E13 went from 431 codes to 432
```

The definition in this repo was written `dx_code LIKE 'E11%'`. That pattern matches `E11A`. So on 1 October 2025 every cohort built on it **silently began counting patients in remission as active diabetics**, and no code review caught it because no code changed. For a care-gap call list that is a clinical decision nobody made.

Code sets here are therefore loaded from CMS's own published files and pinned to a fiscal year, not typed into a constant:

```bash
whocounts codeset --fy 2026
# diabetes_ccw_icd10 @ FY2026 — 432 codes
# drift FY2025 -> FY2026: +E11A (Type 2 diabetes mellitus without complications in remission)
```

A second consequence falls out of the same gate: **any measurement window longer than a year crosses at least one 1 October revision**, so a single pinned vintage is wrong at one end. The CCW two-year reference period always straddles a boundary. G5 says so instead of letting it pass.

## What happened when I ran them

Two datasets, one deliberate misuse, and a control that has to pass.

| subject | G1 | G2 | G3 | G4 | G5 | passed |
|---|---|---|---|---|---|---|
| **PRESENT** — CMS Synthetic RIF, ICD-10, FY2022 | PASS — 83.0% | FAIL — no reference in file | FAIL | FAIL | PASS — pinned FY2022 | **2/5** |
| — *same file, measured wrong* (2015–2023 span) | FAIL — 98.1%, saturated | FAIL | FAIL | FAIL | FAIL — spans 8 revisions | **0/5** |
| **PREVIOUS** — CMS DE-SynPUF, ICD-9, 2008–2009 | PASS — 27.7% | PASS — 2,738 FP / 29,329 FN | FAIL | FAIL | FAIL — ICD-9, retired 2015 | **2/5** |
| **CONTROL** — properly built extract | PASS — 51.4% | PASS — 111 FP / 469 FN | PASS | PASS | PASS — pinned FY2026 | **5/5** |

**Every gate both fires and passes somewhere.** That check runs in the harness itself: a gate that never passes is a rule with no evidence behind it, and a gate that never fails is decoration. A checker that failed everything would be indistinguishable from a broken one, and there'd be no way to tell from the output which you had — so the control runs on every commit and has to pass all five. That's what makes the failures mean something.

### The present-day file — 2 of 5

It passes G1 (recurrence 83.0%, plausible) and G5 (code set pinned to FY2022, which covers the window). It fails G2 **by absence**: the release ships the MBSF *Base* segment — 185 columns of enrollment, entitlement, plan and dual-status detail, and not one chronic-condition indicator. There is no standard in the file, so sensitivity isn't uncertain, it's undefined. G3 and G4 follow from that and from CMS stating these files have "very limited inferential research value and should not be used draw conclusions about Medicare beneficiaries."

So you can build cohorts on it and measure how far they move. You cannot say how accurate any of them is.

### The middle row is my own mistake

Same file, same rules, window set to the whole 2015–2023 extract instead of one fiscal year. Recurrence jumps from **83% to 98% purely because the window got longer** — over eight years almost anyone with a chronic diagnosis has been coded twice, so the figure describes the length of the extract rather than the coding behaviour. And no single code-set vintage can span eight ICD-10-CM revisions.

I made exactly this mistake and reported the 98% as a property of the dataset. It isn't. Catching it is what the gates are for, so it stays in as a row.

### The previous-generation file — 2 of 5

DE-SynPUF has real Medicare claim structure and CMS's own CCW chronic-condition flags, and it passes both data-measured gates that need a reference. Then it fails the declared ones. From the DE-SynPUF User Manual, CMS's own words:

> "much of the interdependence and co-variation among variables has been altered on purpose to reduce the risk of re-identification, which significantly diminishes the true analytic utility of the file"

The covariation a validity measurement depends on is *deliberately broken*, and it says so on page 16. G4 fails separately: the CCW flag is itself a claims-derived algorithm, so scoring a claims rule against it measures the distance between two algorithms, not the distance from either one to the patient. And G5 fails for the reason that matters most in 2026 — **ICD-9-CM was retired for US claims on 1 October 2015**, so nothing built here transfers to a claim submitted since.

That last point is the whole reason to look at both files. The previous generation is where most published work in this space still sits.

## What the definitions cost

Five defensible definitions over the same population, same window, only the rule changing.

**Present file, FY2022** — 8,671 beneficiaries:

| definition | selected | share |
|---|---:|---:|
| Any single claim carrying the code | 3,117 | 35.9% |
| **CCW official** | 2,612 | 30.1% |
| CCW rule, narrowed code list | 2,609 | 30.1% |
| Outpatient claims only | 2,569 | 29.6% |
| Inpatient claims only | 791 | 9.1% |

**3.94×** between widest and narrowest; **2,326 people** sit in one list and not the other.

**Previous file, 2008–2009** — 114,538 beneficiaries:

| definition | selected | share |
|---|---:|---:|
| Any single claim carrying the code | 38,050 | 33.2% |
| **CCW official** — 1 inpatient, or 2 Part B 1+ day apart | 21,118 | 18.4% |
| CCW rule, narrowed code list (250.xx only) | 20,530 | 17.9% |
| Outpatient claims only | 12,661 | 11.1% |
| Inpatient claims only | 11,264 | 9.8% |

**26,786 people** — 23% of the population — change status between the widest and narrowest rule. Every one of them is a phone call made or not made.

The part I didn't expect: narrowing the **code list** while holding the rule fixed moved 588 people. Changing the **rule** moved 26,786. Code lists are what analysts argue about in review meetings. The rule moves 45× more and usually arrives as an unexamined line of SQL.

## What you can still say honestly

Suppressing accuracy doesn't leave you with nothing. Two definitions run over the same population disagree by a countable number of people, and that count is a fact about the file rather than an inference about medicine.

- **2.48× / 3.38×** spread between widest and narrowest definition on the current and older file
- **26,786** people whose status flips between two defensible rules — nameable, samplable, and the right input to a twenty-chart review by an actual clinician
- **0 of 2** public datasets that can support a published sensitivity figure. If you need one, you need chart review. There is no free substitute, and knowing that before you spend a month building on one of them is the point.

## Use it on your own data

The public datasets are the demonstration. **The gates are the product**, and they are worth more pointed at a warehouse that actually pays claims.

Give it one table of claims — `person_id, claim_id, claim_date, source, part, dx_code` — and optionally a reference standard of `person_id, has_condition`:

```bash
pip install whocounts

whocounts check claims.csv \
    --reference chart_review.csv \
    --pin 2026 \
    --reference-independent \
    --covariation 1
```

`--pin` is the ICD-10-CM fiscal year. The last two flags are the declared gates — the two things nobody can compute for you:

- `--reference-independent` — was the standard produced independently of these claims? Chart review by a human: yes. A vendor risk model, a registry built from the same feed, another claims algorithm: no.
- `--covariation` — did anything upstream alter relationships between variables? De-identification, synthesis, differential privacy, a sampled or masked extract. Omit the flag if you don't know, and the gate reports *not established* rather than guessing in your favour.

Answer those honestly and the gates are worth running. Answer them the way you wish they were and you've built a machine for producing numbers you can't defend, which is the thing this project exists to argue against.

### The gates are not rigged

Every public dataset here fails, which invites a fair objection: maybe nothing could ever pass. [`examples/own_data.py`](examples/own_data.py) is a worked case that does, and it **runs in CI on every commit** — a green build means a dataset really can clear all five.

```
A · a definition as it is usually written        B · same data, pinned and declared
  G1 recurrence 51.4%              PASS            G1 recurrence 51.4%           PASS
  G2 111 FP · 469 FN               PASS            G2 111 FP · 469 FN            PASS
  G3 nobody asked                  UNKNOWN         G3 direct extract             PASS
  G4 reference from same claims    FAIL            G4 400-chart review           PASS
  G5 unpinned E11% pattern         FAIL            G5 pinned FY2026              PASS
  → accuracy suppressed                            → all five pass
```

Identical rows in A and B. The only differences are one pinned code set and two honest answers.

## Run the public-dataset study

```bash
git clone https://github.com/musharraf3/WhoCounts && cd WhoCounts
pip install -e ".[pipeline,dev]"
python scripts/fetch_data.py        # ~1 GB from CMS and MITRE, no account needed
cd dbt && DBT_PROFILES_DIR=. dbt build
cd .. && whocounts gates
```

Then open `report/index.html`. CI runs the whole thing monthly from a clean machine — unit tests, the worked example, the pipeline contracts, and a re-pin of the code sets against CMS's published files. If CMS renames a file or republishes a code set, the build goes red and I find out.

```bash
python -m pytest tests/ -q     # 15 tests over the gate logic
```

## How it's built

| layer | tool | why |
|---|---|---|
| Source | 3 CMS / MITRE public datasets | Real Medicare file structure, public domain, no data-use agreement, byte-identical re-download |
| Bronze | DuckDB + dbt views | Files read as published — pipe-delimited RIF, `DD-MON-YYYY` dates, no casting. If a number disagrees with CMS, the bug is downstream |
| Silver | dbt models + tests | Up to 25 diagnosis columns per claim unpivoted to rows across inpatient, outpatient and carrier feeds |
| Gold | dbt tables | Every signal a phenotype needs, counted once, so definitions differ only in the rule |
| Code sets | [`whocounts/icd.py`](whocounts/icd.py) | Loaded from CMS's published FY files and pinned, so a vintage is a fact about a download rather than a claim in a comment |
| Gates | [`whocounts/fitness.py`](whocounts/fitness.py) | The contribution |
| Your data | [`whocounts/adapter.py`](whocounts/adapter.py) | Six columns in, five gates out — no dependency on the public datasets |
| Output | self-contained HTML + CLI | Suppressed metrics shown as suppressed, never quietly omitted |

Two transforms in silver are worth calling out because both fail silently. "Diagnosis in any position" — the phrase in every CCW algorithm — is only true if every diagnosis column survives the flattening; reading `ICD_DGNS_CD1` shrinks the cohort and errors nothing. And CMS codes the DE-SynPUF chronic-condition flags `1 = yes, 2 = no`, so treating the raw value as truthy inverts the entire reference standard while every downstream number stays the right order of magnitude. Both are tested.

35 data contracts run on every build. The full rebuild takes about five minutes, most of it flattening 23.7M diagnosis rows.

## Limits

**This is not a validity study, and that's the finding rather than a caveat.** No number in this repository estimates how well a phenotype performs on real patients. That measurement requires either chart review or a dataset that passes all five gates, and I have neither.

The claim I *am* making is narrow and checkable: neither of these public datasets can support phenotype validation, for reasons their own publishers document, and the gates that detect this are worth running before you publish a sensitivity figure. The control is a generated extract built to pass — it demonstrates the checker discriminates and claims nothing about medicine.

Other limits: carrier claims aren't published at the DE-SynPUF path used here, so on that dataset the Part B arm sees institutional outpatient claims only. One condition, diabetes, is implemented; the gates are condition-agnostic but only the diabetes code sets ship. The G1 band (10–90%) is a judgement call, not a derived threshold — the failures here are at 0.0% and 99.6%, far enough from the edges that the exact cut doesn't decide them, but a dataset landing near 90% would deserve an argument rather than a verdict. G5 checks that a pin exists and covers the period; it does not yet resolve a code set *per fiscal year* across a multi-year window, which is the correct fix for the straddling problem it reports.

Four things I got wrong, all in the git history. I measured G1 as set-level recurrence at first, which is flattered by complications that onset on different dates. I wrote G1 as a one-sided floor check, which would have waved through a saturated dataset. I built the whole thing on ICD-9 data from 2008 before asking whether the codes were still current — they were not, and E11.A is why G5 exists. And **I measured recurrence across an eight-year extract and reported 98% as a property of the data**; at the correct one-year grain it is 83%, and the gate passes. That last one is in the results as its own row rather than quietly corrected, because a checker that only ever fails is a checker you cannot trust.

I also started with a hypothesis that Medicare Advantage enrollment would explain who gets missed: 27.7% HMO among found versus 26.3% among missed. No signal. It isn't in the results because it isn't there.

## Data and sources

- **CMS Synthetic Medicare Enrollment, Fee-for-Service Claims, and Prescription Drug Event** (2015–2023, ICD-10) — public, no DUA · [collection](https://data.cms.gov/collection/synthetic-medicare-enrollment-fee-for-service-claims-and-prescription-drug-event) · [user guide](https://data.cms.gov/sites/default/files/2023-05/d51e1218-68c3-4c7c-9598-0b81f22fe903/User%20Guide%20-%20CMS%20Synthetic%20RIF%20Files%20May%202023_AM508_v2.pdf)
- **CMS 2008–2010 Data Entrepreneurs' Synthetic Public Use File (DE-SynPUF)**, Sample 1 — public domain · [download](https://www.cms.gov/data-research/statistics-trends-and-reports/medicare-claims-synthetic-public-use-files) · [user manual](https://www.cms.gov/Research-Statistics-Data-and-Systems/Downloadable-Public-Use-Files/SynPUFs/Downloads/SynPUF_DUG.pdf)
- **CMS Chronic Conditions Data Warehouse** chronic-condition algorithms · [reference list](https://www2.ccwdata.org/documents/10280/19139421/ccw-chronic-condition-algorithms.pdf)

- **ICD-10-CM code descriptions**, FY2022 and FY2026 — CMS · [ICD-10 files](https://www.cms.gov/medicare/coding-billing/icd-10-codes)

Synthetic data throughout. No patient information of any kind is in this repository.

## License

MIT. Personal project — not affiliated with, endorsed by, or representing any employer.
