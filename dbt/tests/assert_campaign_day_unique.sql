select campaign_id, date from {{ ref('fct_ad_daily') }} group by 1,2 having count(*) > 1
