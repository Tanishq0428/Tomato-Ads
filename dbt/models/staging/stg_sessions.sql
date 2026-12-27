select {{ clean_city('city') }} as city, date, platform, app_version, sum(sessions) as sessions
from {{ raw('sessions') }} group by all
