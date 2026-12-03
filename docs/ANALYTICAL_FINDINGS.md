# Analytical findings — synthetic bootstrap run

## Scope and method

This analysis uses the RetailPulse synthetic bootstrap report generated on **3 December 2026**, covering **4 November–3 December 2026**. The report contains all-time mart summaries and daily aggregates at date × region × channel grain. The current bootstrap generator creates 5,000 orders, 1,000 customers and 60 products. It is deliberately synthetic and should be used to demonstrate analytical workflow and metric interpretation, not to infer real retail behavior.

## KPI snapshot

| Metric | Value | Definition / note |
|---|---:|---|
| Net revenue | €1,495,401.03 | Merchandise value recognized for captured payments in this model |
| Gross profit | €604,372.69 | Net revenue less cost of goods sold for captured payments |
| Gross margin | 40.4% | Gross profit ÷ net revenue |
| Orders | 5,000 | All placed orders represented in the fact |
| Paid orders | 3,870 | Orders whose selected payment status is captured |
| Paid-order rate | 77.4% | Paid orders ÷ all orders |
| Units sold | 8,884 | Units on captured orders |
| Average order value | €386.41 | Net revenue ÷ captured orders with positive revenue |
| Refunded orders | 425 | Count where payment status is `refunded` |
| Cancelled orders | 503 | Count where order status is `cancelled` |
| Daily aggregate rows | 1,174 | Non-empty date × region × channel groups across the 30-day range |

## Customer segment mix

| Segment | Customers | Orders | Net revenue | Revenue share | Average lifetime value | Repeat-customer rate |
|---|---:|---:|---:|---:|---:|---:|
| Consumer | 740 | 3,712 | €1,115,771.85 | 74.6% | €1,507.80 | 95.0% |
| Business | 168 | 803 | €246,791.47 | 16.5% | €1,469.00 | 95.2% |
| Student | 92 | 485 | €132,837.71 | 8.9% | €1,443.89 | 97.8% |
| **Total** | **1,000** | **5,000** | **€1,495,401.03** | **100.0%** | — | — |

**Interpretation:** consumer customers contribute the largest share of revenue (about three quarters), broadly aligned with their share of the customer base. The student cohort has the highest repeat-customer rate in this generated sample, although it is also the smallest segment. This is a descriptive observation about generated records, not evidence of a real-world segment tendency.

## Product concentration

The top ten products sum to approximately **€465,205.16**, or **31.1%** of total net revenue. The leading product contributes approximately **4.3%**. This indicates that the generated portfolio's revenue is distributed across more than just one or two SKUs. The top-10 report is intentionally limited to ten products; it is not the full product catalog.

## Questions the dashboard supports

- How does net revenue and gross profit change across the 30-day date range?
- Which regions and channels contribute the most within a selected date window?
- How do product-level revenue and gross margin compare?
- How do customer segments differ in revenue contribution, average lifetime value and repeat-customer rate?
- Does the published report cover the expected date range, have duplicate aggregate keys, and reconcile customer-segment revenue to the all-time total?

The dashboard's date/region/channel filters apply to daily sales aggregates. The product and customer segment views use their all-time report summaries and do not change with those filters.

## Interpretation caveats

1. **Synthetic data:** customer attributes, product names, statuses and transactions are generated. No statistical or commercial conclusion should be generalized to actual consumers or retailers.
2. **Refunds and cancellations are separate:** refunds are identified from payment status; cancellations are identified from order status. A record may satisfy both conditions, so the two counts must not be added to estimate unique affected orders.
3. **Revenue convention:** pending, failed, refunded or missing payments contribute zero recognized net revenue in the current fact model. Tax, shipping, partial refunds and payment settlement timing are outside scope.
4. **Repeat-customer definition:** the current mart flags a customer when their total order count is greater than one; this is not a cohort-retention calculation.
5. **AOV definition:** the daily mart divides net revenue by the number of orders with positive net revenue, rather than by all placed orders.
6. **Snapshot date:** the values above describe the bootstrap report from 3 December 2026. A later pipeline run may extend the date range and change all-time totals.
