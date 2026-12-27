with a as (
  select a.click_id, count(*) as attributed_orders, sum(o.items_value_inr) as attributed_gmv_inr
  from {{ ref('int_attribution') }} a join {{ ref('stg_orders') }} o using (order_id) group by 1)
select k.click_id, k.campaign_id, k.restaurant_id, r.city, k.customer_id, k.click_ts,
       cast(k.click_ts as date) as click_date, {{ week_no('k.click_ts') }} as week_no, k.platform, k.cost_inr,
       a.click_id is not null as led_to_order, coalesce(a.attributed_orders, 0) as attributed_orders,
       coalesce(a.attributed_gmv_inr, 0) as attributed_gmv_inr,
       cast(k.click_ts as date) < c.start_date as is_before_campaign_start
from {{ ref('stg_ad_clicks') }} k
join {{ ref('stg_restaurants') }} r using (restaurant_id)
join {{ ref('stg_campaigns') }} c using (campaign_id)
left join a using (click_id)
