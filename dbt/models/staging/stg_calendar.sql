select date, {{ clean_city('city') }} as city, rain_mm, is_festival, festival_name from {{ raw('calendar') }}
