{#
  The modern CMS synthetic file uses real RIF layout: pipe-delimited, dates as
  DD-MON-YYYY, and diagnosis codes in ICD_DGNS_CD1..N. Inpatient and outpatient
  carry 25 positions, carrier 12.

  Same principle as the DE-SynPUF macro: "diagnosis in any position" is only
  true if every position survives the flattening.
#}
{% macro unpivot_rif_diagnoses(path, n_dx, source_name, part) %}
    {% for i in range(1, n_dx + 1) %}
    select
        "BENE_ID"                                        as bene_id,
        "CLM_ID"                                         as claim_id,
        try_strptime("CLM_FROM_DT", '%d-%b-%Y')::date    as claim_date,
        '{{ source_name }}'                              as source,
        '{{ part }}'                                     as part,
        'ICD_DGNS_CD{{ i }}'                             as dx_position,
        upper(trim("ICD_DGNS_CD{{ i }}"))                as dx_code
    from read_csv_auto('{{ var("rif_dir") }}/{{ path }}', delim = '|',
                       header = true, all_varchar = true, sample_size = -1)
    where "ICD_DGNS_CD{{ i }}" is not null and trim("ICD_DGNS_CD{{ i }}") <> ''
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
{% endmacro %}
