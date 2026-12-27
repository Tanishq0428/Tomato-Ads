select * from {{ ref('fct_city_day') }} where sessions is null or gmv_inr is null
