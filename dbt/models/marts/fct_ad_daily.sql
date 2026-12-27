with k as (
  select campaign_id, click_date as date, count(*) as clicks, sum(cost_inr) as spend_inr,
         sum(led_to_order::int) as converted_clicks, sum(attributed_orders) as attributed_orders,
         sum(attributed_gmv_inr) as attributed_gmv_inr
  from {{ ref('fct_ad_clicks') }} group by 1, 2)
select i.campaign_id, c.restaurant_id, r.city, r.cuisine, i.date, {{ week_no('i.date') }} as week_no,
       i.impressions, i.viewable_impressions, coalesce(k.clicks,0) as clicks, coalesce(k.spend_inr,0) as spend_inr,
       coalesce(k.converted_clicks,0) as converted_clicks, coalesce(k.attributed_orders,0) as attributed_orders,
       coalesce(k.attributed_gmv_inr,0) as attributed_gmv_inr, c.daily_budget_inr,
       greatest(coalesce(k.spend_inr,0) - c.daily_budget_inr, 0) as over_budget_inr,
       i.date < c.start_date as is_before_campaign_start
from {{ ref('stg_ad_impressions') }} i
join {{ ref('stg_campaigns') }} c using (campaign_id)
join {{ ref('stg_restaurants') }} r using (restaurant_id)
left join k on k.campaign_id = i.campaign_id and k.date = i.date
