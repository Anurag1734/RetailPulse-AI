# RetailPulse AI --- KPI Definitions

Every KPI has one definition, one grain and one source fact table. Facts
and dimensions are described in [`star_schema.md`](star_schema.md).
Figures in brackets are full-history values from the Olist source used
to sanity-check the definitions, not targets.

## Decisions

| Question | Decision | Why |
|----------|----------|-----|
| Does GMV include freight? | **Yes.** GMV = `price + freight_value`. Product revenue = `price` only. | GMV is what the customer pays for the order. Freight is ~14% of GMV, so we report both and never mix them. |
| Which order statuses count as a sale? | Every status **except `canceled` and `unavailable`**: `delivered`, `shipped`, `invoiced`, `processing`, `approved`, `created`. Exposed as `fact_orders.is_sale`. | These orders were placed and not called off. 603 `unavailable` and 164 `canceled` orders have no items at all. |
| Which date assigns revenue to a month? | **Purchase date** (`order_purchase_timestamp`). | Always filled. `order_approved_at` is NULL for 14 delivered orders, and 1,684 orders change month between purchase and approval. |
| What is "on time"? | Delivered **on or before** the estimated date, compared as dates: `delivered_date <= estimated_date`. | The estimate has no time part, so delivery any time on that day counts as on time. |
| Who is a customer? | `customer_unique_id`, not `customer_id`. | `customer_id` is a new ID on every order (99,441 IDs for 96,096 people). |

**Common filters.** Unless a KPI says otherwise: sale orders only
(`is_sale = true`), grouped by purchase month, analysis window
2017-01 to 2018-08.

## KPIs

### Sales

**GMV**
- Formula: `SUM(price + freight_value)`
- Grain: computed from item lines, usually reported by month, state,
  category or seller
- Filters: sale orders
- Source: `fact_order_items`
- Edge cases: orders without items add 0. Do not use payment totals:
  249 orders differ from items + freight by more than R$1 (interest,
  vouchers). 383 lines have free shipping (freight = 0); that is valid.

**Product revenue**
- Formula: `SUM(price)`
- Grain: item line
- Filters: sale orders
- Source: `fact_order_items`
- Edge cases: no prices ≤ 0 in the source. Excludes freight by design.

**Orders**
- Formula: `COUNT(*)` of order rows
- Grain: order
- Filters: sale orders (show all statuses separately if needed)
- Source: `fact_orders`
- Edge cases: never `COUNT(*)` on `fact_order_items`; that counts lines.
  If you must, use `COUNT(DISTINCT order_id)`.

**AOV (average order value)**
- Formula: `GMV / Orders`
- Grain: order
- Filters: sale orders that have at least one item (`item_count > 0`)
- Source: `fact_orders` (`order_gmv`)
- Edge cases: 775 orders have no items; excluding them avoids a fake
  dip in AOV. Use the order-level total, not an average of item prices.

**Items per order**
- Formula: `SUM(item_count) / COUNT(*)`
- Grain: order
- Filters: sale orders with `item_count > 0`
- Source: `fact_orders`
- Edge cases: an item line is one unit (the source has no quantity
  column). [1.14 across all orders with items]

**Freight share of revenue**
- Formula: `SUM(freight_value) / SUM(price + freight_value)`
- Grain: item line, reported at any level
- Filters: sale orders
- Source: `fact_order_items`
- Edge cases: compute as a ratio of sums, not an average of per-order
  ratios. [14.2%]

### Customers

**Active customers**
- Formula: `COUNT(DISTINCT customer_unique_id)` with ≥ 1 sale order in
  the period
- Grain: customer per period
- Filters: sale orders
- Source: `fact_orders` joined to `dim_customer`
- Edge cases: count `customer_unique_id`, never `customer_key`. With
  SCD2, one customer who moved has several `customer_key`s.

**Repeat customer rate**
- Formula: customers with ≥ 2 sale orders / customers with ≥ 1 sale
  order
- Grain: customer
- Filters: sale orders; all history up to the end of the period
  (cumulative, not per month)
- Source: `fact_orders` joined to `dim_customer`
- Edge cases: count distinct orders per `customer_unique_id`. Two orders
  placed seconds apart are still 2 orders. [~3.1% on all orders]

### Orders

**Cancellation rate**
- Formula: orders with `order_status = 'canceled'` / all orders
- Grain: order
- Filters: **all statuses** (this KPI must not apply the sale filter)
- Source: `fact_orders`
- Edge cases: `unavailable` (609) is reported as its own rate, not
  folded in. 6 canceled orders have a delivered date; they still count
  as canceled.

### Delivery

All delivery KPIs use only delivered orders with a delivered date:
`order_status = 'delivered' AND delivered_date_key` is not the unknown
member. That excludes the 8 delivered orders with no delivered date
and the 6 canceled orders that have one.

**On-time delivery rate**
- Formula: orders with `is_late = false` / delivered orders
- Grain: **order** (not item; an order with 3 items counts once)
- Filters: delivered orders with a delivered date
- Source: `fact_orders`
- Edge cases: compare dates, not timestamps. [93.2%]

**Average delivery days**
- Formula: `AVG(delivery_days)`, where `delivery_days` = days from
  purchase to customer delivery
- Grain: order
- Filters: delivered orders with a delivered date
- Source: `fact_orders`
- Edge cases: measured from purchase, not approval (approval can be
  NULL). 166 orders have a carrier date before the purchase date; this
  doesn't affect this KPI, but don't use the carrier date for lead
  times without a fix. [12.5 days]

**Average delay for late orders**
- Formula: `AVG(delay_days)` where `is_late = true`; `delay_days` =
  delivered date − estimated date
- Grain: order
- Filters: late delivered orders only
- Source: `fact_orders`
- Edge cases: on-time orders have negative `delay_days` (early). They
  must be excluded, not counted as 0. [10.6 days]

### Reviews

**Average review score**
- Formula: `AVG(review_score)`
- Grain: one review per order (latest review)
- Filters: orders with a review; group by purchase month of the order
- Source: `fact_reviews`
- Edge cases: 768 orders have no review. They are left out, not scored
  0. 547 orders had several reviews; only the latest counts (see
  `fact_reviews`).

**Share of 1--2 star reviews**
- Formula: reviews with `review_score <= 2` / all reviews
- Grain: one review per order
- Filters: as average review score
- Source: `fact_reviews`
- Edge cases: same as above. To split by late vs. on time, join to
  `fact_orders` on `order_id`.

### Sellers

**Seller GMV**
- Formula: `SUM(price + freight_value)` grouped by `seller_key`
- Grain: item line
- Filters: sale orders
- Source: `fact_order_items`
- Edge cases: 1,278 orders have more than one seller. Seller GMV is
  split by line, so it adds up correctly. Do not attribute order-level
  delivery KPIs to a seller with a join from `fact_orders`; see the
  coverage check in `star_schema.md`.

### Payments

**Payment type mix**
- Formula: `SUM(payment_value)` by `payment_type` / `SUM(payment_value)`.
  Also report a count-based mix (payment rows by type / all rows).
- Grain: payment row
- Filters: sale orders
- Source: `fact_payments`
- Edge cases: one order can use several types (for example a card plus
  a voucher). 3 rows are `not_defined` with value 0; show them as their
  own bucket. 9 rows have `payment_value = 0`.

**Average installments**
- Formula: `AVG(payment_installments)`
- Grain: payment row
- Filters: `payment_type = 'credit_card'`, sale orders
- Source: `fact_payments`
- Edge cases: other payment types always have 1 installment, so
  including them only dilutes the number. 2 card rows have 0
  installments; treat them as 1. [3.5 for credit card]
