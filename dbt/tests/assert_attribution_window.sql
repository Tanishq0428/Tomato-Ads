select * from {{ ref('int_attribution') }} where minutes_from_click < 0 or minutes_from_click > {{ var('attribution_hours') }} * 60
