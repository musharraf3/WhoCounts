-- Silver: one row per beneficiary, with the CCW reference flag decoded.
--
-- CMS codes these flags 1 = yes, 2 = no. Treating the raw value as a boolean
-- inverts the entire cohort, which is the kind of bug that survives review
-- because every downstream number stays the right order of magnitude.
select
    "DESYNPUF_ID"                                       as bene_id,
    try_strptime("BENE_BIRTH_DT", '%Y%m%d')::date       as birth_date,
    nullif("BENE_DEATH_DT", '')                         as death_date_raw,
    "BENE_SEX_IDENT_CD"                                 as sex_code,
    "BENE_RACE_CD"                                      as race_code,
    "SP_STATE_CODE"                                     as state_code,
    coalesce(try_cast("BENE_HI_CVRAGE_TOT_MONS"  as int), 0) as part_a_months,
    coalesce(try_cast("BENE_SMI_CVRAGE_TOT_MONS" as int), 0) as part_b_months,
    coalesce(try_cast("BENE_HMO_CVRAGE_TOT_MONS" as int), 0) as hmo_months,
    ("SP_DIABETES" = '1')                               as ccw_diabetes,
    ("SP_CHF" = '1')                                    as ccw_chf,
    ("SP_CHRNKIDN" = '1')                               as ccw_ckd,
    "SP_DIABETES"                                       as ccw_diabetes_raw
from {{ ref('br_beneficiary_2009') }}
