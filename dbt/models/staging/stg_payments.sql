select
    payment_id,
    order_id,
    payment_ts,
    lower(trim(payment_method)) as payment_method,
    amount::numeric(12,2) as amount,
    lower(trim(payment_status)) as payment_status,
    source_batch_id,
    loaded_at
from {{ source('raw', 'payments') }}
