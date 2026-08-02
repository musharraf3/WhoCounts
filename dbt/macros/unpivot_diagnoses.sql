{#
  Medicare claims carry up to ten diagnosis codes in numbered columns plus an
  admitting diagnosis. "Diagnosis in any position" -- the phrase in every CCW
  algorithm -- means all of them count, not just the first.

  Flattening the columns into rows is the single most consequential transform
  in this pipeline. Reading only ICD9_DGNS_CD_1 is a common and quiet mistake:
  the cohort shrinks, nothing errors, and the number still looks plausible.
#}
{% macro unpivot_diagnoses(relation, source_name, part) %}
    {% set cols = [] %}
    {% for i in range(1, 11) %}
        {% do cols.append("ICD9_DGNS_CD_" ~ i) %}
    {% endfor %}
    {% do cols.append("ADMTNG_ICD9_DGNS_CD") %}

    {% for col in cols %}
    select
        "DESYNPUF_ID"                                  as bene_id,
        "CLM_ID"                                       as claim_id,
        try_strptime("CLM_FROM_DT", '%Y%m%d')::date    as claim_date,
        '{{ source_name }}'                            as source,
        '{{ part }}'                                   as part,
        '{{ col }}'                                    as dx_position,
        upper(trim("{{ col }}"))                       as dx_code
    from {{ relation }}
    where "{{ col }}" is not null and trim("{{ col }}") <> ''
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
{% endmacro %}
