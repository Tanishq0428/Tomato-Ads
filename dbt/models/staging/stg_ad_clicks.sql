select click_id, restaurant_id, customer_id, click_ts, campaign_id, cost_inr, platform
from {{ raw('ad_clicks') }}
