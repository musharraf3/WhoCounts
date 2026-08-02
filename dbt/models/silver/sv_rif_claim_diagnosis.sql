-- Silver, modern file: one row per claim per diagnosis position, ICD-10.
--
-- Carrier claims are included here and absent from the DE-SynPUF path, because
-- CMS publishes them for this release and not for that one. That difference is
-- itself worth knowing: the Part B arm of every CCW-style rule sees physician
-- office visits here and only institutional outpatient there.
with unioned as (
    {{ unpivot_rif_diagnoses('inpatient.csv',  25, 'inpatient',  'A') }}
    union all
    {{ unpivot_rif_diagnoses('outpatient.csv', 25, 'outpatient', 'B') }}
    union all
    {{ unpivot_rif_diagnoses('carrier.csv',    12, 'carrier',    'B') }}
)
select
    bene_id,
    claim_id,
    claim_date,
    source,
    part,
    dx_position,
    dx_code,
    -- CCW ICD-10 diabetes: the E08–E13 family. Citation lives with the code set
    -- in whocounts/codesets.py; repeated here so the warehouse can filter.
    (dx_code like 'E08%' or dx_code like 'E09%' or dx_code like 'E10%'
     or dx_code like 'E11%' or dx_code like 'E13%')     as is_diabetes_ccw,
    -- Narrowed: type 2 only, the single most common simplification.
    (dx_code like 'E11%')                                as is_diabetes_narrow
from unioned
where claim_date is not null
