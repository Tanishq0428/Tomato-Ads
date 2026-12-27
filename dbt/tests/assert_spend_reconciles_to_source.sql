select * from (select (select sum(spend_inr) from {{ ref('fct_ad_daily') }}) as daily,
                      (select sum(cost_inr) from {{ ref('stg_ad_clicks') }}) as raw) where abs(daily - raw) > 0.01
