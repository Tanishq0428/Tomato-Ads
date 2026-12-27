select restaurant_id, name, {{ clean_city('city') }} as city, cuisine, rating, avg_item_price, onboarded_at
from {{ raw('restaurants') }}
