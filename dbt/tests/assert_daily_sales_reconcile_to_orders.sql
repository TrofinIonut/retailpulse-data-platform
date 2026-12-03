with order_totals as (
    select sum(net_revenue)::numeric(16,2) as value from {{ ref('fct_orders') }}
), mart_totals as (
    select sum(net_revenue)::numeric(16,2) as value from {{ ref('mart_daily_sales') }}
)
select order_totals.value as fact_revenue, mart_totals.value as mart_revenue
from order_totals cross join mart_totals
where abs(order_totals.value - mart_totals.value) > 0.01
