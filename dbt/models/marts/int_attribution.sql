-- Last-click attribution: a delivered order is credited to the latest click by the same customer
-- on the same restaurant in the previous {{ var('attribution_hours') }} hours.
select o.order_id, arg_max(k.click_id, k.click_ts) as click_id, arg_max(k.campaign_id, k.click_ts) as campaign_id,
       date_diff('minute', max(k.click_ts), any_value(o.order_ts)) as minutes_from_click
from {{ ref('stg_orders') }} o
join {{ ref('stg_ad_clicks') }} k
  on k.customer_id = o.customer_id and k.restaurant_id = o.restaurant_id
 and o.order_ts >= k.click_ts and o.order_ts <= k.click_ts + interval {{ var('attribution_hours') }} hour
where o.status = 'delivered'
group by o.order_id
