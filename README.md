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

## What came out

Five defensible definitions of "member with diabetes," run over the same 114,538 CMS beneficiaries, the same claims, the same two-year window. Only the rule changes.

| definition | selected | share |
|---|---:|---:|
| Any single claim carrying the code | 38,050 | 33.2% |
| **CCW official** — 1 inpatient, or 2 Part B 1+ day apart | 21,118 | 18.4% |
| CCW rule, narrowed code list (250.xx only) | 20,530 | 17.9% |
| Outpatient claims only | 12,661 | 11.1% |
| Inpatient claims only | 11,264 | 9.8% |

**26,786 people** — 23% of the whole population — change status between the widest and narrowest rule. Every one of them is a phone call made or not made.

The part I didn't expect: narrowing the **code list** while holding the rule fixed moved 588 people. Changing the **rule** moved 26,786. Code lists are what analysts argue about in review meetings. The rule moves 45× more people and usually arrives as an unexamined line of SQL.

## The part that doesn't exist elsewhere

Scoring a cohort definition is routine. Knowing when the score is meaningless is not. WhoCounts runs four gates before it will report validity:

| | gate | how |
|---|---|---|
| **G1** | The same diagnosis code is re-asserted on separate dates | computed |
| **G2** | Reference standard and signal actually disagree | computed |
| **G3** | Inter-variable relationships preserved by the publisher | declared |
| **G4** | Reference standard independent of the signals being scored | declared |

G1 and G2 are measured from the data. **G3 and G4 cannot be** — no amount of staring at the file reveals them. They are read off the publisher's documentation and recorded in a manifest with a citation ([`whocounts/datasets.py`](whocounts/datasets.py)).

When any gate fails, sensitivity, specificity and PPV come back as `None` and the report prints *suppressed* with the reason. Confusion counts still print, because those are counts of rows in a file and stay factual — what's suppressed is their interpretation as a measure of how well a definition finds real patients.

## What happened when I ran the gates

I built this on Synthea first, because that's what everyone uses.

**Synthea failed G1 at 0.0%.** Not one of its 15 diabetic patients has the same diagnosis code recorded on two different dates. Synthea records a chronic condition once, at onset, and never restates it. So `≥2 claims 30+ days apart` — the most widely used claims phenotype in the industry — identifies **nobody**. It doesn't error. It returns an empty cohort that looks like a bad rule instead of absent data. It also failed G2: zero false positives across every rule tested, so precision is 100% by construction and carries no information.

So I moved to CMS DE-SynPUF, which has real Medicare claim structure and CMS's own CCW chronic-condition flags as a reference standard. It passes G1 (27.7%) and G2 (2,738 false positives, 29,329 false negatives) comfortably.

**Then it fails G3 and G4.** From the DE-SynPUF User Manual, CMS's own words:

> "much of the interdependence and co-variation among variables has been altered on purpose to reduce the risk of re-identification, which significantly diminishes the true analytic utility of the file"

and

> "analyses using the DE-SynPUF to draw inferences about Medicare beneficiaries, providers, or the Medicare program will be misleading and often incorrect"

The covariation a validity measurement depends on is *deliberately broken*, and it says so on page 16. G4 fails separately and for an independent reason: the CCW flag is itself a claims-derived algorithm, so scoring a claims rule against it measures the distance between two algorithms, not the distance from either one to the patient.

**The two datasets fail on opposite gates.** Each has exactly what the other lacks. Neither passes all four. Neither can validate a computable phenotype, and both are routinely used as if they could — including by me, four hours earlier.

## What you can still say honestly

Suppressing accuracy doesn't leave you with nothing. Two definitions run over the same population disagree by a countable number of people, and that count is a fact about the file rather than an inference about medicine.

- **3.38×** between the widest and narrowest defensible definition
- **26,786** people whose status flips between those two rules — nameable, samplable, and the right input to a twenty-chart review by an actual clinician
- **13%–97%** overlap across the ten definition pairs, so which two definitions you happened to compare decides whether they look identical or unrelated

That's a worse answer than "this list is 87% accurate," and a truer one, and still enough to make a decision with.

## Run it

```bash
git clone https://github.com/musharraf3/WhoCounts && cd WhoCounts
pip install -r requirements.txt
python scripts/fetch_data.py        # ~200 MB from CMS and MITRE, no account needed
cd dbt && DBT_PROFILES_DIR=. dbt build
cd .. && python evals/run_all.py
```

Then open `report/index.html`. CI runs the whole thing monthly from a clean machine, so if CMS renames a file the build goes red.

## How it's built

| layer | tool | why |
|---|---|---|
| Source | CMS DE-SynPUF, Synthea | Real Medicare file structure, public domain, no data-use agreement, byte-identical re-download |
| Bronze | DuckDB + dbt views | CSVs read as-is. No casting, no renaming. If a number disagrees with CMS, the bug is downstream |
| Silver | dbt models + tests | 11 diagnosis columns per claim unpivoted to rows; CMS 1/2 flags decoded to booleans |
| Gold | dbt table | Every signal a phenotype needs, counted once, so definitions differ only in the rule |
| Gates | `whocounts/fitness.py` | The contribution |
| Output | self-contained HTML | Suppressed metrics shown as suppressed, never quietly omitted |

Two transforms in silver are worth calling out because both fail silently. "Diagnosis in any position" — the phrase in every CCW algorithm — is only true if all eleven diagnosis columns survive the flattening; reading `ICD9_DGNS_CD_1` shrinks the cohort and errors nothing. And CMS codes the chronic-condition flags `1 = yes, 2 = no`, so treating the raw value as truthy inverts the entire reference standard while every downstream number stays the right order of magnitude. Both are tested.

21 data contracts run on every build.

## Limits

**This is not a validity study, and that's the finding rather than a caveat.** No number in this repository estimates how well a phenotype performs on real patients. That measurement requires either chart review or a dataset that passes all four gates, and I have neither.

The claim I *am* making is narrow and checkable: these two public datasets cannot support phenotype validation, for reasons their own publishers document, and the gates that detect this are worth running before you publish a sensitivity figure.

Other limits: carrier claims (Part B non-institutional, i.e. physician office visits) are not published at the DE-SynPUF path used here, so the Part B arm sees institutional outpatient claims only — every cohort is smaller than it would be with the full feed. The ICD-9 vintage (2008–2010) predates ICD-10. One condition, diabetes, is implemented; the gates are condition-agnostic but only one code set ships.

I also got this wrong twice while building it, and both are in the git history: I first measured G1 as set-level recurrence, which is flattered by complications that onset on different dates and reported Synthea as passing at 66.7% when same-code re-assertion is 0.0%. And I started with a hypothesis that Medicare Advantage enrollment would explain who gets missed — 27.7% HMO among found versus 26.3% among missed. No signal. It's not in the results because it isn't there.

## Data and sources

- **CMS 2008–2010 Data Entrepreneurs' Synthetic Public Use File (DE-SynPUF)**, Sample 1 — public domain, no DUA · [download](https://www.cms.gov/data-research/statistics-trends-and-reports/medicare-claims-synthetic-public-use-files) · [user manual](https://www.cms.gov/Research-Statistics-Data-and-Systems/Downloadable-Public-Use-Files/SynPUFs/Downloads/SynPUF_DUG.pdf)
- **Synthea** synthetic patient records — MITRE, Apache 2.0 · [project](https://synthetichealth.github.io/synthea/)
- **CMS Chronic Conditions Data Warehouse** chronic-condition algorithms · [reference list](https://www2.ccwdata.org/documents/10280/19139421/ccw-chronic-condition-algorithms.pdf)

Synthetic data throughout. No patient information of any kind is in this repository.

## License

MIT. Personal project — not affiliated with, endorsed by, or representing any employer.
