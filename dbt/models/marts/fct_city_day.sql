with s as (select city, date, sum(sessions) as sessions from {{ ref('stg_sessions') }} group by 1,2),
o as (select city, order_date as date, count(*) as order_attempts, sum(is_delivered::int) as delivered_orders,
      sum((status='payment_failed')::int) as payment_failed_orders, sum((status='cancelled')::int) as cancelled_orders,
      sum(gmv_inr) as gmv_inr from {{ ref('fct_orders') }} group by 1,2)
select c.date, {{ week_no('c.date') }} as week_no, c.city, c.rain_mm, c.is_festival, c.festival_name,
       s.sessions, o.order_attempts, o.delivered_orders, o.payment_failed_orders, o.cancelled_orders, o.gmv_inr
from {{ ref('stg_calendar') }} c left join s using (city, date) left join o using (city, date)
