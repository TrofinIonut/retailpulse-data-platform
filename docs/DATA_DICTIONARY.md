# Data dictionary

All money fields are EUR. Timestamps are generated in UTC. All records are synthetic.

## Source files and raw tables

| Source | Grain | Primary key | Important fields |
|---|---|---|---|
| `customers.csv` / `raw.customers` | One customer | `customer_id` | Name, synthetic `.test` email, city, region, country, segment, signup date |
| `products.csv` / `raw.products` | One product | `product_id` | Product category, unit cost, list price |
| `orders.csv` / `raw.orders` | One order | `order_id` | Customer, timestamp, status, channel, currency |
| `order_items.csv` / `raw.order_items` | One order line | `order_item_id` | Product, quantity, unit price, discount rate |
| `payments.csv` / `raw.payments` | One payment per order | `payment_id` | Method, amount, status, timestamp |

## dbt models

| Model | Grain | Purpose |
|---|---|---|
| `stg_customers` | Customer | Trimmed and normalized customer attributes |
| `stg_products` | Product | Standardized product catalog |
| `stg_orders` | Order | Typed timestamps and normalized status/channel |
| `stg_order_items` | Order line | Typed quantity, unit price and discount |
| `stg_payments` | Payment | Normalized payment method and status |
| `int_order_items_enriched` | Order line | Gross amount, discount, net merchandise amount and cost |
| `fct_orders` | Order | Order-level financials and payment state; incremental |
| `dim_customers` | Customer | Customer attributes for analytics |
| `dim_products` | Product | Product attributes and unit economics |
| `mart_daily_sales` | Date × region × channel | Orders, sales, discounts, profit, units and AOV |
| `mart_product_performance` | Product | Units, orders, net revenue, gross profit and revenue share |
| `mart_customer_lifetime_value` | Customer | Order/spend summaries and repeat-customer flag |

## Revenue definitions

- `gross_revenue`: quantity × unit price before discounts for captured orders only.
- `discount_amount`: discount value for captured orders only.
- `merchandise_value`: order value less discounts, independent of payment outcome. It is retained on `fct_orders` as an order-value diagnostic and is not included in recognized sales until payment is captured.
- `net_revenue`: merchandise value for captured payments; zero for pending, failed, refunded or missing payments.
- `cost_of_goods_sold`: product unit cost × quantity for captured payments.
- `gross_profit`: net revenue less cost of goods sold for captured payments.
- `units_sold`: product units on captured orders only.
- `total_orders`: all placed orders; `paid_orders`: orders with captured payments.
- `average_order_value`: net revenue divided by the number of captured orders with positive revenue.

These are portfolio-project definitions, not an accounting ledger. Tax, shipping, partial refunds and payment settlement timing are outside the current model.

