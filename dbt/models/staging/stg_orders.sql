-- One row per order_id. The export holds 1,200 duplicate rows that differ only in city spelling
-- or a missing customer_id; keep the row with a customer_id and the canonical city.
select order_id, restaurant_id, customer_id, {{ clean_city('city') }} as city, order_ts,
       platform, app_version, payment_method, items_value_inr, delivery_fee_inr, discount_inr, status
from {{ raw('orders') }}
qualify row_number() over (partition by order_id
        order by (customer_id is null), (city in ('Bangalore','Bombay','Calcutta','New Delhi'))) = 1
