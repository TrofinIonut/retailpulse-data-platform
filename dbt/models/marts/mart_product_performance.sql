with product_sales as (
    select
        p.product_id,
        p.product_name,
        p.category,
        sum(case when f.payment_status = 'captured' then i.quantity else 0 end)::bigint as units_sold,
        count(distinct i.order_id) filter (where f.payment_status = 'captured')::bigint as orders,
        sum(case when f.payment_status = 'captured' then i.net_item_amount else 0 end)::numeric(16,2) as merchandise_revenue,
        sum(case when f.payment_status = 'captured' then i.item_cost else 0 end)::numeric(16,2) as product_cost,
        sum(case when f.payment_status = 'captured' then i.net_item_amount else 0 end)::numeric(16,2) as net_revenue,
        sum(case when f.payment_status = 'captured' then i.net_item_amount - i.item_cost else 0 end)::numeric(16,2) as gross_profit
    from {{ ref('int_order_items_enriched') }} as i
    inner join {{ ref('fct_orders') }} as f using (order_id)
    inner join {{ ref('dim_products') }} as p using (product_id)
    group by p.product_id, p.product_name, p.category
)
select
    *,
    case when sum(net_revenue) over () > 0
         then net_revenue / sum(net_revenue) over ()
         else 0 end::numeric(10,4) as revenue_share
from product_sales
