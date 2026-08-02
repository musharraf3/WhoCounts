-- Silver, modern file: the 2022 enrollment segment.
--
-- Note what is NOT selected here, because there is nothing to select: this
-- release ships the MBSF Base segment, which carries 185 columns of
-- enrollment, entitlement, plan and dual-status detail and not one
-- chronic-condition indicator. The CCW flags live in the MBSF Chronic
-- Conditions segment, which CMS did not include. That absence is the reason
-- no validity metric can be produced from this dataset.
select
    "BENE_ID"                                            as bene_id,
    try_strptime("BENE_BIRTH_DT", '%d-%b-%Y')::date      as birth_date,
    nullif(trim("BENE_DEATH_DT"), '')                    as death_date_raw,
    "SEX_IDENT_CD"                                       as sex_code,
    "BENE_RACE_CD"                                       as race_code,
    "STATE_CODE"                                         as state_code,
    coalesce(try_cast("AGE_AT_END_REF_YR" as int), 0)    as age,
    coalesce(try_cast("BENE_HI_CVRAGE_TOT_MONS"  as int), 0) as part_a_months,
    coalesce(try_cast("BENE_SMI_CVRAGE_TOT_MONS" as int), 0) as part_b_months,
    coalesce(try_cast("BENE_HMO_CVRAGE_TOT_MONS" as int), 0) as hmo_months
from read_csv_auto('{{ var("rif_dir") }}/beneficiary_2022.csv', delim = '|',
                   header = true, all_varchar = true, sample_size = -1)
