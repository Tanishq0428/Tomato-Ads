select date, {{ week_no('date') }} as week_no, min(date) over (partition by {{ week_no('date') }}) as week_start,
       strftime(date, '%Y-%m') as month, dayname(date) as day_name
from (select distinct date from {{ ref('stg_calendar') }})
