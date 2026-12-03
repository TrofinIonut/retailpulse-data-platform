select
    customer_id,
    first_name,
    last_name,
    email,
    city,
    region,
    country,
    customer_segment,
    signup_date
from {{ ref('stg_customers') }}
