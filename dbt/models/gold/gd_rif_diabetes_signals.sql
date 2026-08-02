-- Gold, modern file: same shape as gd_diabetes_signals, minus the one column
-- that matters most. There is no ccw_diabetes here because the dataset does
-- not contain one.
with dx as (
    select *
    from {{ ref('sv_rif_claim_diagnosis') }}
    where claim_date between date '{{ var("rif_window_start") }}'
                         and date '{{ var("rif_window_end") }}'
),
ccw as (
    select
        bene_id,
        count(distinct claim_date) filter (where source = 'inpatient') as ip_dx_days,
        count(distinct claim_date) filter (where part = 'B')           as pb_dx_days,
        count(distinct claim_date)                                     as any_dx_days,
        count(distinct claim_id)                                       as any_dx_claims
    from dx
    where is_diabetes_ccw
    group by bene_id
),
narrow as (
    select
        bene_id,
        count(distinct claim_date) filter (where source = 'inpatient') as ip_dx_days_narrow,
        count(distinct claim_date) filter (where part = 'B')           as pb_dx_days_narrow
    from dx
    where is_diabetes_narrow
    group by bene_id
)
select
    b.bene_id,
    b.hmo_months,
    b.age,
    b.sex_code,
    b.race_code,
    coalesce(c.ip_dx_days, 0)        as ip_dx_days,
    coalesce(c.pb_dx_days, 0)        as pb_dx_days,
    coalesce(c.any_dx_days, 0)       as any_dx_days,
    coalesce(c.any_dx_claims, 0)     as any_dx_claims,
    coalesce(n.ip_dx_days_narrow, 0) as ip_dx_days_narrow,
    coalesce(n.pb_dx_days_narrow, 0) as pb_dx_days_narrow
from {{ ref('sv_rif_beneficiary') }} b
left join ccw    c on c.bene_id = b.bene_id
left join narrow n on n.bene_id = b.bene_id
