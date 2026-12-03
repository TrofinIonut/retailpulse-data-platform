select
    order_item_id,
    order_id,
    product_id,
    quantity::integer as quantity,
    unit_price::numeric(12,2) as unit_price,
    discount_pct::numeric(5,2) as discount_pct,
    source_batch_id,
    loaded_at
from {{ source('raw', 'order_items') }}
