{{ config(severity='warn') }}
select * from {{ ref('fct_ad_daily') }} where over_budget_inr > 0.01 * daily_budget_inr
