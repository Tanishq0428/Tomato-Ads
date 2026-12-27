select city,
       case when city in ('Bengaluru','Hyderabad','Pune','Chennai') then 'early' else 'late' end as launch_cohort,
       case when city in ('Bengaluru','Hyderabad','Pune','Chennai') then date '2026-06-01' else date '2026-07-27' end as boost_launch_date
from (select distinct city from {{ ref('stg_restaurants') }})
