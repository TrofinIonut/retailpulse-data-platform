select
    i.order_item_id,
    i.order_id,
    i.product_id,
    p.product_name,
    p.category,
    i.quantity,
    i.unit_price,
    i.discount_pct,
    (i.quantity * i.unit_price)::numeric(14,2) as gross_item_amount,
    (i.quantity * i.unit_price * i.discount_pct)::numeric(14,2) as discount_amount,
    (i.quantity * i.unit_price * (1 - i.discount_pct))::numeric(14,2) as net_item_amount,
    (i.quantity * p.unit_cost)::numeric(14,2) as item_cost
from {{ ref('stg_order_items') }} as i
inner join {{ ref('stg_products') }} as p using (product_id)
