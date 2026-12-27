select * from {{ ref('fct_ad_daily') }} where viewable_impressions > impressions
