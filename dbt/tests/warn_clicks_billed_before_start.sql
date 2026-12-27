{{ config(severity='warn') }}
select * from {{ ref('fct_ad_clicks') }} where is_before_campaign_start
