select order_id, gross_revenue, discount_amount, net_revenue, payment_status
from {{ ref('fct_orders') }}
where gross_revenue < discount_amount
   or net_revenue < 0
   or (payment_status <> 'captured' and net_revenue <> 0)
