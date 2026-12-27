select city, date, {{ week_no('date') }} as week_no, platform, app_version, sessions from {{ ref('stg_sessions') }}
