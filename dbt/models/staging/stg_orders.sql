select
    order_id,
    customer_id,
    order_ts,
    order_ts::date as order_date,
    lower(trim(status)) as order_status,
    lower(trim(channel)) as channel,
    upper(trim(currency)) as currency,
    source_batch_id,
    loaded_at
from {{ source('raw', 'orders') }}
