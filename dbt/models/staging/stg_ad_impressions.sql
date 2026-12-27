select campaign_id, date, impressions, viewable_impressions from {{ raw('ad_impressions') }}
