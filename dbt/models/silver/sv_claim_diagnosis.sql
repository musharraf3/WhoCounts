-- Silver: one row per claim per diagnosis position, across every claim feed.
--
-- The `part` column matters more than it looks. The CCW rule treats a single
-- Part A claim as sufficient and requires two Part B claims on separate days,
-- so collapsing the feeds together here would quietly change the definition.
with unioned as (
    {{ unpivot_diagnoses(ref('br_inpatient_claims'), 'inpatient', 'A') }}
    union all
    {{ unpivot_diagnoses(ref('br_outpatient_claims'), 'outpatient', 'B') }}
)
select
    bene_id,
    claim_id,
    claim_date,
    source,
    part,
    dx_position,
    dx_code,
    -- Code sets live in Python (whocounts/codesets.py) with their citations.
    -- The prefixes are repeated here only so the warehouse can filter without
    -- a round trip; the tests below assert the two stay in step.
    (dx_code like '250%' or dx_code like '3572%' or dx_code like '3620%'
     or dx_code like '36641%' or dx_code like '6480%') as is_diabetes_ccw,
    (dx_code like '250%')                              as is_diabetes_narrow
from unioned
where claim_date is not null
