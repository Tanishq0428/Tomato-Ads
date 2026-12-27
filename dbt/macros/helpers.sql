{% macro raw(name) %} read_csv_auto('{{ var("data_dir") }}/{{ name }}.csv.gz', sample_size=-1) {% endmacro %}

{% macro clean_city(col) %}
  case {{ col }} when 'Bangalore' then 'Bengaluru' when 'Bombay' then 'Mumbai'
       when 'Calcutta' then 'Kolkata' when 'New Delhi' then 'Delhi' else {{ col }} end
{% endmacro %}

{# Data week: week 1 starts Monday 6 April 2026 (first day of data) #}
{% macro week_no(col) %} (date_diff('day', date '2026-04-06', cast({{ col }} as date)) // 7 + 1) {% endmacro %}
