select
    order_date,
    region,
    channel,
    count(*)::bigint as total_orders,
    count(*) filter (where payment_status = 'captured')::bigint as paid_orders,
    count(*) filter (where payment_status = 'refunded')::bigint as refunded_orders,
    count(*) filter (where order_status = 'cancelled')::bigint as cancelled_orders,
    sum(units)::bigint as units_sold,
    sum(gross_revenue)::numeric(16,2) as gross_revenue,
    sum(discount_amount)::numeric(16,2) as discount_amount,
    sum(net_revenue)::numeric(16,2) as net_revenue,
    sum(cost_of_goods_sold)::numeric(16,2) as cost_of_goods_sold,
    sum(gross_profit)::numeric(16,2) as gross_profit,
    case when count(*) filter (where net_revenue > 0) > 0
         then sum(net_revenue) / count(*) filter (where net_revenue > 0)
         else 0 end::numeric(16,2) as average_order_value
from {{ ref('fct_orders') }}
group by order_date, region, channel
