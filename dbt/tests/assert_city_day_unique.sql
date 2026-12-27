select city, date from {{ ref('fct_city_day') }} group by 1,2 having count(*) > 1
