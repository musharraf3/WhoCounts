-- Gold: everything a diabetes phenotype needs, one row per beneficiary.
--
-- Every phenotype in whocounts/phenotypes.py is a different HAVING clause over
-- these same columns. Materialising the counts once means the definitions
-- differ only in the rule, never in the plumbing -- so a difference between
-- two cohorts is attributable to the definition and nothing else.
with dx as (
    select *
    from {{ ref('sv_claim_diagnosis') }}
    where claim_date between date '{{ var("window_start") }}'
                         and date '{{ var("window_end") }}'
),
ccw as (
    select
        bene_id,
        count(*) filter (where source = 'inpatient')                    as ip_dx_rows,
        count(distinct claim_date) filter (where source = 'inpatient')  as ip_dx_days,
        count(distinct claim_date) filter (where part = 'B')            as pb_dx_days,
        count(distinct claim_date)                                      as any_dx_days,
        count(distinct claim_id)                                        as any_dx_claims,
        min(claim_date)                                                 as first_dx_date,
        max(claim_date)                                                 as last_dx_date
    from dx
    where is_diabetes_ccw
    group by bene_id
),
narrow as (
    select
        bene_id,
        count(distinct claim_date) filter (where source = 'inpatient')  as ip_dx_days_narrow,
        count(distinct claim_date) filter (where part = 'B')            as pb_dx_days_narrow
    from dx
    where is_diabetes_narrow
    group by bene_id
)
select
    b.bene_id,
    b.ccw_diabetes,
    b.hmo_months,
    b.part_a_months,
    b.part_b_months,
    b.sex_code,
    b.race_code,
    coalesce(c.ip_dx_rows, 0)          as ip_dx_rows,
    coalesce(c.ip_dx_days, 0)          as ip_dx_days,
    coalesce(c.pb_dx_days, 0)          as pb_dx_days,
    coalesce(c.any_dx_days, 0)         as any_dx_days,
    coalesce(c.any_dx_claims, 0)       as any_dx_claims,
    coalesce(n.ip_dx_days_narrow, 0)   as ip_dx_days_narrow,
    coalesce(n.pb_dx_days_narrow, 0)   as pb_dx_days_narrow,
    c.first_dx_date,
    c.last_dx_date,
    -- G1 evidence: does this person's chronic code recur on separate days?
    (coalesce(c.any_dx_days, 0) >= 2)  as has_recurring_dx
from {{ ref('sv_beneficiary') }} b
left join ccw    c on c.bene_id = b.bene_id
left join narrow n on n.bene_id = b.bene_id
