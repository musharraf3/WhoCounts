{#
  A local stand-in for dbt_utils.accepted_range so the project has no package
  dependencies to resolve. Same contract: fail if any row falls outside range.
#}
{% test dbt_utils_accepted_range(model, column_name, min_value, max_value) %}
select *
from {{ model }}
where {{ column_name }} < {{ min_value }} or {{ column_name }} > {{ max_value }}
{% endtest %}
