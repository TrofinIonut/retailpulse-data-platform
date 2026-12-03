{{
    config(
        materialized='incremental',
        unique_key='order_id',
        incremental_strategy='delete+insert',
        on_schema_change='sync_all_columns'
    )
}}

with item_totals as (
    select
        order_id,
        count(*) as item_count,
        sum(quantity)::bigint as units,
        sum(gross_item_amount)::numeric(14,2) as gross_revenue,
        sum(discount_amount)::numeric(14,2) as discount_amount,
        sum(net_item_amount)::numeric(14,2) as merchandise_value,
        sum(item_cost)::numeric(14,2) as total_product_cost
    from {{ ref('int_order_items_enriched') }}
    group by order_id
), payment_ranked as (
    select *, row_number() over (partition by order_id order by payment_ts desc, payment_id desc) as rn
    from {{ ref('stg_payments') }}
)
select
    o.order_id,
    o.customer_id,
    o.order_ts,
    o.order_date,
    c.region,
    c.country,
    c.customer_segment,
    o.order_status,
    o.channel,
    o.currency,
    coalesce(i.item_count, 0)::integer as item_count,
    case when p.payment_status = 'captured' then coalesce(i.units, 0) else 0 end::bigint as units,
    case when p.payment_status = 'captured' then coalesce(i.gross_revenue, 0) else 0 end::numeric(14,2) as gross_revenue,
    case when p.payment_status = 'captured' then coalesce(i.discount_amount, 0) else 0 end::numeric(14,2) as discount_amount,
    coalesce(i.merchandise_value, 0)::numeric(14,2) as merchandise_value,
    coalesce(p.payment_status, 'missing') as payment_status,
    coalesce(p.payment_method, 'unknown') as payment_method,
    coalesce(p.amount, 0)::numeric(14,2) as payment_amount,
    case when p.payment_status = 'captured' then coalesce(i.merchandise_value, 0) else 0 end::numeric(14,2) as net_revenue,
    case when p.payment_status = 'captured' then coalesce(i.total_product_cost, 0) else 0 end::numeric(14,2) as cost_of_goods_sold,
    case when p.payment_status = 'captured'
         then coalesce(i.merchandise_value, 0) - coalesce(i.total_product_cost, 0)
         else 0 end::numeric(14,2) as gross_profit,
    o.source_batch_id
from {{ ref('stg_orders') }} as o
inner join {{ ref('stg_customers') }} as c using (customer_id)
left join item_totals as i using (order_id)
left join payment_ranked as p on o.order_id = p.order_id and p.rn = 1
{% if is_incremental() %}
where o.order_ts >= (select coalesce(max(order_ts), timestamp '1900-01-01') - interval '3 days' from {{ this }})
{% endif %}
