select r.*, c.launch_cohort, k.campaign_id is not null as ran_boost, k.campaign_id, k.start_date as boost_start,
       k.end_date as boost_end, k.cpc_bid_inr, k.daily_budget_inr, k.objective
from {{ ref('stg_restaurants') }} r
join {{ ref('dim_city') }} c using (city)
left join {{ ref('stg_campaigns') }} k using (restaurant_id)
