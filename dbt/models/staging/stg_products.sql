select
    product_id,
    initcap(trim(product_name)) as product_name,
    initcap(trim(category)) as category,
    unit_cost::numeric(12,2) as unit_cost,
    list_price::numeric(12,2) as list_price,
    source_batch_id,
    loaded_at
from {{ source('raw', 'products') }}
