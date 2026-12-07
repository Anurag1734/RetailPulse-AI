# RetailPulse AI --- Day 1 EDA Findings

**Dataset:** Olist Brazilian E-Commerce Public Dataset\
**Profiling tool:** DuckDB via Python/Jupyter\
**Notebook:** `notebooks/01_EDA.ipynb`\
**Status:** Profiling, key/grain checks, and supplemental candidate-key
checks completed.

## Check log (one line per check: result → decision)

| # | Check | Result | Decision |
|---|-------|--------|----------|
| 1 | `orders`: is `order_id` unique? | 99,441 rows = 99,441 distinct; 0 dupes | `order_id` is the order natural key; orders grain = 1 row per order |
| 2 | `customers`: distinct `customer_id` vs `customer_unique_id`; repeat buyers | 99,441 vs 96,096; 2,997 unique customers (3.1%) have >1 order | `customer_id` is per-order; use `customer_unique_id` as the real customer key for repeat/LTV analysis |
| 3 | `order_items`: is `(order_id, order_item_id)` unique? Items per order | Unique (112,650 = 112,650). 98,666 orders, avg 1.14 items, max 21; 88,863 (90%) single-item | Composite key = fact line grain; never treat `order_items` as 1 row per order |
| 4 | `payments`: rows per order; `sum(payment_value)` vs `sum(price + freight)` | 99,440 orders, avg 1.04 rows, max 29; 2,961 orders have >1 row. 249 of 98,665 orders differ by >R$1 (232 over, 17 under; max R$182.81) | Payments get their own fact at `(order_id, payment_sequential)`; aggregate to order before comparing; never join raw payments to items |
| 5 | `reviews`: duplicated `review_id`s; orders with >1 review | 814 extra rows across 789 repeated `review_id`s; 547 orders have >1 review | Review grain = `(review_id, order_id)`; for an order-level score keep the latest review per order |
| 6 | `geolocation`: rows per ZIP prefix | 19,015 prefixes; max 1,146, avg 52.6, median 29 rows | Collapse to 1 row per prefix (median lat/lng, mode city/state) before joining |
| 7 | `products`: NULL category; categories missing from translation | 610 NULL; 2 untranslated: `pc_gamer` (3 products), `portateis_cozinha_e_preparadores_de_alimentos` (10) | Map NULL → `unknown`; add manual English translations for the 2 missing |
| 8 | Orders per month: sparse start/end | Start: 2016-09 (4), 2016-10 (324), 2016-11 (0), 2016-12 (1). End: 2018-09 (16), 2018-10 (4) | Analysis window = 2017-01 → 2018-08; flag boundary months as partial |
| 9 | `delivered` orders with no delivered timestamp | 8 | Keep, flag as DQ exception; exclude from delivery-time metrics |
| 10 | Referential: items→products, items→sellers, orders→customers | 0 / 0 / 0 orphans (also 0 for items/payments/reviews → orders) | FKs safe to enforce in the star schema; keep RI tests in the pipeline |
| 11 | Dimension PK uniqueness (`customer_id`, `product_id`, `seller_id`) | 0 duplicates in each | Use as dimension natural keys |
| 12 | `payments`: is `(order_id, payment_sequential)` unique? | Unique (103,886 = 103,886) | Use as payment fact key |
| 13 | Translation table: `product_category_name` unique? | 71 rows = 71 distinct | Safe 1:1 lookup join |
| 14 | Orders with no items / no payments | 775 without items (603 unavailable, 164 canceled, 8 other); 1 without payment | Order-level fact must LEFT JOIN items; revenue KPIs come from items, not order count |
| 15 | `geolocation` exact duplicate rows | 1,000,163 rows, 738,332 distinct (261,831 exact dupes) | Dedupe before aggregating to prefix |
| 16 | Customer/seller ZIPs missing from geolocation | 278 customers, 7 sellers | Geo attributes nullable; fall back to customer/seller city/state |

> All figures below are taken from the executed outputs in the Day 1
> notebook. Do not treat synthetic or expected values as observed source
> data.

## 1. Dataset overview

  Source table                    Rows
  ------------------------ -----------
  `customers`                   99,441
  `geolocation`              1,000,163
  `order_items`                112,650
  `payments`                   103,886
  `reviews`                     99,224
  `orders`                      99,441
  `products`                    32,951
  `sellers`                      3,095
  `category_translation`            71

All nine CSVs were registered successfully as DuckDB views. The notebook
profiled column names, inferred data types, and NULL counts for each
table.

## 2. Timestamp coverage

The `orders` table has the following observed timestamp ranges:

  Timestamp               Minimum               Maximum
  ----------------------- --------------------- ---------------------
  Purchase                2016-09-04 21:15:19   2018-10-17 17:30:18
  Approved                2016-09-15 12:16:38   2018-09-03 17:40:06
  Delivered to carrier    2016-10-08 10:34:01   2018-09-11 19:48:28
  Delivered to customer   2016-10-11 13:46:32   2018-10-17 13:22:46
  Estimated delivery      2016-09-30            2018-11-12

### Monthly order distribution observations

-   September 2016: 4 orders.
-   October 2016: 324 orders.
-   December 2016: 1 order.
-   November 2016 does not appear in the grouped output.
-   September 2018: 16 orders.
-   October 2018: 4 orders.

**Modeling/analytics decision:** The beginning and ending periods are
sparse and likely represent incomplete coverage. Flag partial boundary
months and avoid unqualified month-over-month comparisons against
complete months. Investigate the missing November 2016 period rather
than assuming it means zero activity.

## 3. Key and grain validation

### 3.1 Orders

  Check                                  Result
  ------------------------------------ --------
  Total rows                             99,441
  Distinct `order_id`                    99,441
  Duplicate rows by `order_id` count          0

**Interpretation:** `order_id` is unique in the source `orders` table.

**Decision:** Use `order_id` as the source natural/business key for an
order-level record. The orders table's observed grain is one row per
order.

### 3.2 Customers

  Check                                         Result
  ------------------------------------------- --------
  Distinct `customer_id`                        99,441
  Distinct `customer_unique_id`                 96,096
  Unique customers with more than one order      2,997

The repeat-customer count is approximately 3.12% of the 96,096 distinct
`customer_unique_id` values.

**Interpretation:** `customer_id` identifies a customer record
associated with an order, while `customer_unique_id` links records
belonging to the same underlying customer.

**Decision:** Retain both source identifiers. Use `customer_unique_id`
as the business-level customer identifier for repeat-customer and
customer-level analysis. Do not interpret 2,997 as the number of repeat
orders; it is the number of unique customers with more than one distinct
order.

### 3.3 Order items

  Check                                                  Result
  --------------------------------------------------- ---------
  Total rows                                            112,650
  Distinct `(order_id, order_item_id)` combinations     112,650

The tested composite key is unique.

Observed item-count distribution:

    Items in an order   Number of orders
  ------------------- ------------------
                    1             88,863
                    2              7,516
                    3              1,322
                    4                505
                    5                204
                    6                198
                    7                 22
                    8                  8
                    9                  3
                   10                  8
                   11                  4
                   12                  5
                   13                  1
                   14                  2
                   15                  2
                   20                  2
                   21                  1

**Interpretation:** An order can contain multiple item rows.
`(order_id, order_item_id)` uniquely identifies an item row in the
tested data.

**Decision:** Use this composite source key to identify the transaction
line. Do not treat `order_items` as one row per order.

### 3.4 Payments

Payment-row distribution by order:

    Payment rows per order   Number of orders
  ------------------------ ------------------
                         1             96,479
                         2              2,382
                         3                301
                         4                108
                         5                 52
                         6                 36
                         7                 28
                         8                 11
                         9                  9
                        10                  5
                        11                  8
                        12                  8
                        13                  3
                        14                  2
                        15                  2
                        19                  2
                        21                  1
                        22                  1
                        26                  1
                        29                  1

Payment reconciliation against item price plus freight:

  Check                                           Result
  ------------------------------------------ -----------
  Orders with both item and payment totals        98,665
  Orders differing by more than R\$1                 249
  Maximum absolute difference                  R\$182.81

**Interpretation:** Payment data is not at order grain; an order may
have multiple payment records. The reconciliation query compared only
orders present in both aggregated sets. The 249 differences are
investigation candidates, not automatically data errors.

**Decision:** Model payments at their own transaction/payment-record
grain. Do not join raw payment rows directly to raw order-item rows and
aggregate both measures, as this can multiply values (join fan-out).
Investigate payment types, vouchers, installments, cancellations, and
source semantics before defining a reconciliation rule.

### 3.5 Reviews

  Check                                                       Result
  --------------------------------------------------------- --------
  Total review rows                                           99,224
  Distinct `review_id` values                                 98,410
  Duplicate review ID occurrences (`rows - distinct IDs`)        814
  Orders with more than one review row                           547

Follow-up on the repeated IDs:

  Check                                                         Result
  ----------------------------------------------------------- --------
  Repeated `review_id` values                                      789
  Rows belonging to those IDs                                    1,603
  Repeated IDs that span more than one `order_id`                  789
  Repeated IDs with identical score and creation date              789
  Duplicate `(review_id, order_id)` pairs                            0
  Orders with no review                                            768

**Interpretation:** Every repeated `review_id` is the same review
(same score and date) attached to several different orders, not a dirty
duplicate. `(review_id, order_id)` is unique. Separately, 547 orders
have more than one distinct review.

**Decision:** Review grain is `(review_id, order_id)`. Do not drop
repeated `review_id`s. For an order-level review score, keep the latest
review per order (by `review_answer_timestamp`). Treat the 768 orders
without a review as "no review", not as a score of zero.

### 3.6 Geolocation

  Check                              Result
  ----------------------------- -----------
  Total geolocation rows          1,000,163
  Distinct ZIP prefixes              19,015
  Maximum rows per ZIP prefix         1,146
  Average rows per ZIP prefix     52.598633

**Interpretation:** A ZIP prefix maps to multiple source geolocation
records and is not a unique row key.

**Decision:** Do not join the raw geolocation table directly to customer
or seller records without first defining a deterministic
mapping/aggregation strategy. Investigate coordinate variation and exact
duplicate rows before choosing an approach.

### 3.7 Products and category translations

  Check                                           Result
  --------------------------------------------- --------
  Products with NULL category                        610
  Non-NULL categories with no translation row          2

Categories missing from the translation table:

-   `pc_gamer`
-   `portateis_cozinha_e_preparadores_de_alimentos`

**Interpretation:** Some products have no category, and two non-NULL
Portuguese category labels have no corresponding translation.

**Decision:** Preserve the source category value. Use the translation
table when a translation exists; retain the original label or a clearly
defined fallback when it does not. Map NULL categories to an explicit
unknown/uncategorized member in the analytical model rather than
dropping those products.

### 3.8 Delivered orders without delivery timestamps

  --------------------------------------------------------------------------
  Check                                                               Result
  --------------------------------- ----------------------------------------
  Orders with                                                              8
  `order_status = 'delivered'` and  
  NULL                              
  `order_delivered_customer_date`   

  --------------------------------------------------------------------------

**Interpretation:** Eight orders are marked delivered but lack the
customer-delivery timestamp.

**Decision:** Treat these as a data-quality exception. Do not invent
delivery timestamps. Exclude them from timestamp-based delivery-duration
calculations or report them separately, with the rule documented.

### 3.9 Referential integrity

  Relationship checked                                 Missing references
  -------------------------------------------------- --------------------
  `order_items.product_id` → `products.product_id`                      0
  `order_items.seller_id` → `sellers.seller_id`                         0
  `orders.customer_id` → `customers.customer_id`                        0

**Interpretation:** All three tested foreign-key relationships have
complete coverage in the current extract.

**Decision:** These relationships can be used in the initial logical
model. Keep referential-integrity checks in the ETL pipeline so future
incremental loads are also validated.

## 4. Fact table grain --- `fact_order_items`

**Grain statement:**

> One row in `fact_order_items` represents one individual product line
> item within an order, identified in the source by
> `(order_id, order_item_id)`.

### Candidate measures

  Column / derived measure               Treatment
  -------------------------------------- ----------------------------------------------------
  `price`                                Additive at the item-line grain
  `freight_value`                        Additive at the item-line grain
  `item_total = price + freight_value`   Derived additive line amount
  Item-line count                        Count rows; do not invent a source quantity column

### Candidate dimension relationships

  ------------------------------------------------------------------------
  Dimension                           Source relationship / role
  ----------------------------------- ------------------------------------
  Product                             `product_id`

  Seller                              `seller_id`

  Customer                            Resolve through `orders.customer_id`
                                      to the customer business identity

  Purchase date                       Resolve from
                                      `orders.order_purchase_timestamp`

  Shipping-limit date                 `order_items.shipping_limit_date`, a
                                      separate role of the date dimension

  Order identifier                    Keep `order_id` as a degenerate
                                      dimension for drill-through/grouping
  ------------------------------------------------------------------------

`order_id` and `order_item_id` should remain available as source
identifiers for lineage and row-level traceability. Warehouse surrogate
keys can be introduced when the dimensions and fact pipeline are
designed.

**Important:** `payment_value` does not belong in this fact table
because payments have a different grain. Create a separate payment fact
or aggregate payments to a well-defined order grain before combining
metrics.

## 5. Supplemental checks (results)

1.  Dimension key uniqueness: `customers.customer_id`,
    `products.product_id` and `sellers.seller_id` have 0 duplicates.
2.  `(order_id, payment_sequential)` is unique in `payments`
    (103,886 rows = 103,886 distinct).
3.  Repeated `review_id`s: all 789 are the same review attached to
    multiple orders (see 3.5). `(review_id, order_id)` is unique.
4.  `category_translation.product_category_name` is unique (71 = 71).
5.  Geolocation has 261,831 exact duplicate rows (1,000,163 rows,
    738,332 distinct). 278 customers and 7 sellers have ZIP prefixes
    that are not in the geolocation table at all.
6.  775 orders have no item rows (603 `unavailable`, 164 `canceled`,
    5 `created`, 2 `invoiced`, 1 `shipped`). 1 order has no payment
    row.
7.  Payment reconciliation: of the 249 orders differing by more than
    R\$1, 232 paid more than items + freight and 17 paid less. Payment
    types: credit_card 76,795, boleto 19,784, voucher 5,775,
    debit_card 1,529, not_defined 3. Root cause (interest on
    installments, vouchers) still to be confirmed.
8.  Order status mix: delivered 96,478, shipped 1,107, canceled 625,
    unavailable 609, invoiced 314, processing 301, created 5,
    approved 2.

## 6. Initial modeling decisions

1.  `orders.order_id` is a valid natural key in the observed extract.
2.  `(order_id, order_item_id)` is a unique candidate key for order-item
    lines.
3.  `customer_unique_id` is the business-level customer identifier for
    repeat-customer analysis.
4.  Orders, order items, and payments have different grains and must not
    be combined without controlled aggregation.
5.  Geolocation requires ZIP-prefix-level standardization before
    joining.
6.  Product category NULLs and missing translations require explicit
    handling.
7.  Reviews are keyed by `(review_id, order_id)`; keep the latest review
    per order for an order-level score.
8.  Partial boundary months must be flagged in time-series analysis.
9.  Referential checks for products, sellers, and customers currently
    pass.

## 7. Open questions

-   What is the true business interpretation of repeated payment rows
    and the 249 reconciliation differences?
-   What deterministic geolocation aggregation should be used for a ZIP
    prefix?
-   Should the analytical customer dimension represent customer records
    (`customer_id`) or underlying customers (`customer_unique_id`), and
    how will both identifiers be retained?
-   Which order statuses and date boundaries should be included in each
    KPI?

------------------------------------------------------------------------

**Day 1 status:** EDA, timestamp profiling, all key/grain checks,
supplemental checks, and the first fact-table grain definition are
complete. The KPI dictionary and dimensional bus matrix/star-schema
design belong to Day 2.
