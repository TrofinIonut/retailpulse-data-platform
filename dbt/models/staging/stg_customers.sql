select
    customer_id,
    nullif(trim(first_name), '') as first_name,
    nullif(trim(last_name), '') as last_name,
    lower(nullif(trim(email), '')) as email,
    initcap(trim(city)) as city,
    initcap(trim(region)) as region,
    upper(trim(country)) as country,
    lower(trim(customer_segment)) as customer_segment,
    signup_date,
    source_batch_id,
    loaded_at
from {{ source('raw', 'customers') }}
