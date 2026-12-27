select o.order_id, o.restaurant_id, o.customer_id, r.city, cast(o.order_ts as date) as order_date,
       {{ week_no('o.order_ts') }} as week_no, o.order_ts, o.platform, o.app_version, o.payment_method,
       o.items_value_inr, o.delivery_fee_inr, o.discount_inr, o.status,
       o.status = 'delivered' as is_delivered,
       case when o.status = 'delivered' then o.items_value_inr else 0 end as gmv_inr,
       a.click_id is not null as is_ad_attributed, a.click_id as attributed_click_id, a.campaign_id as attributed_campaign_id
from {{ ref('stg_orders') }} o
join {{ ref('stg_restaurants') }} r using (restaurant_id)
left join {{ ref('int_attribution') }} a using (order_id)
