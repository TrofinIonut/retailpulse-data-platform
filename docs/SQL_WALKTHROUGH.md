# SQL and dbt walkthrough

## 1. Source and staging

The Python loader owns the raw schema and rejects malformed batches before loading. dbt's `sources.yml` treats `raw.*` as upstream inputs. Staging models cast numeric values, normalize casing and trim text, but do not change source grain.

## 2. Line-item economics

`int_order_items_enriched` joins order lines to the latest product catalog row and computes:

- gross line amount = quantity × unit price
- discount = gross line amount × discount percentage
- net item amount = gross line amount − discount
- item cost = quantity × product unit cost

## 3. Incremental order fact

`fct_orders` aggregates line-item amounts to one row per order and joins payment state. The model uses `delete+insert` with `order_id` as the unique key. During incremental runs it reprocesses a three-day lookback from the latest stored timestamp. This handles late-arriving rows in the recent window without rebuilding the complete fact table each day.

## 4. Marts

- `mart_daily_sales` groups order facts by order date, region and channel.
- `mart_product_performance` aggregates product sales and computes revenue contribution.
- `mart_customer_lifetime_value` summarizes orders and captured spend by customer.

## 5. Tests

Schema tests verify uniqueness, nullability, accepted values and relationships. Singular tests assert financial constraints and that the daily-sales mart reconciles to the order fact. `dbt build` executes model builds and tests together, so failed data-quality tests fail the Airflow task and prevent report publication.
