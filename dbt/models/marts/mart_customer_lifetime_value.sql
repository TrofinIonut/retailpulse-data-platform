with customer_orders as (
    select
        customer_id,
        count(*)::bigint as total_orders,
        count(*) filter (where payment_status = 'captured')::bigint as paid_orders,
        sum(net_revenue)::numeric(16,2) as net_revenue,
        sum(gross_profit)::numeric(16,2) as gross_profit,
        min(order_date) as first_order_date,
        max(order_date) as last_order_date
    from {{ ref('fct_orders') }}
    group by customer_id
)
select
    c.customer_id,
    c.customer_segment,
    c.country,
    coalesce(o.total_orders, 0)::bigint as total_orders,
    coalesce(o.paid_orders, 0)::bigint as paid_orders,
    coalesce(o.net_revenue, 0)::numeric(16,2) as net_revenue,
    coalesce(o.gross_profit, 0)::numeric(16,2) as gross_profit,
    case when coalesce(o.paid_orders, 0) > 0 then o.net_revenue / o.paid_orders else 0 end::numeric(16,2) as average_order_value,
    o.first_order_date,
    o.last_order_date,
    (coalesce(o.total_orders, 0) > 1) as is_repeat_customer
from {{ ref('dim_customers') }} as c
left join customer_orders as o using (customer_id)
