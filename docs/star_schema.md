# RetailPulse AI --- Star Schema Design

Four fact tables share five conformed dimensions. Each fact sits at the
grain its source data actually has, so no KPI needs a join that
multiplies rows. Diagram: [`architecture/star_schema.png`](../architecture/star_schema.png)
(source: [`architecture/star_schema.dbml`](../architecture/star_schema.dbml),
which can be pasted into dbdiagram.io).

## Conventions

- **Surrogate keys** are `BIGINT`, generated in the warehouse, named
  `<table>_key`. Facts store surrogate keys only, never natural keys of
  dimensions.
- **Unknown member:** every dimension has a row with key `-1` ("Unknown").
  A NULL or unmatched source value maps to `-1`, so inner joins never
  drop fact rows.
- **Date keys** are integers `YYYYMMDD`. `dim_date` is used in several
  roles (purchase, approved, delivered...); a NULL date maps to `-1`.
- **Degenerate dimensions** (`order_id`, `payment_sequential`,
  `review_id`) are kept on the fact for lineage and drill-through.
- **Scale:** row counts below are from the Olist source. Week 2 adds
  synthetic data at a **5x scale factor**, so plan for roughly 5x every
  fact and the customer/seller/product dimensions. `BIGINT` keys and
  integer date keys cover that with room to spare.

## Fact tables

### fact_order_items

| | |
|---|---|
| **Grain** | One row per item line in an order |
| **Natural key** | `(order_id, order_item_id)` |
| **Surrogate key** | `order_item_key` |
| **Rows** | 112,650 (≈ 563k at 5x) |

| Column | Type | Notes |
|--------|------|-------|
| `order_item_key` | BIGINT | PK |
| `order_id` | VARCHAR | Degenerate dimension |
| `order_item_id` | INT | Line number within the order |
| `purchase_date_key` | INT | → `dim_date`; drives revenue month |
| `shipping_limit_date_key` | INT | → `dim_date` (role) |
| `customer_key` | BIGINT | → `dim_customer`, version valid at purchase |
| `seller_key` | BIGINT | → `dim_seller`, version valid at purchase |
| `product_key` | BIGINT | → `dim_product` |
| `order_status` | VARCHAR | Copied from the order so sale filtering needs no join |
| `is_sale` | BOOLEAN | Status not in (`canceled`, `unavailable`) |
| `price` | DECIMAL(10,2) | Additive |
| `freight_value` | DECIMAL(10,2) | Additive |
| `item_gmv` | DECIMAL(10,2) | `price + freight_value`, additive |

### fact_orders

| | |
|---|---|
| **Grain** | One row per order |
| **Natural key** | `order_id` |
| **Surrogate key** | `order_key` |
| **Rows** | 99,441 (≈ 497k at 5x) |

Why it exists: delivery and review KPIs are measured per order. On
`fact_order_items` an order with 3 items would be counted 3 times.

| Column | Type | Notes |
|--------|------|-------|
| `order_key` | BIGINT | PK |
| `order_id` | VARCHAR | Degenerate dimension; drill-across key to the other facts |
| `customer_key` | BIGINT | → `dim_customer`, version valid at purchase |
| `customer_id` | VARCHAR | Source per-order customer ID, lineage only |
| `order_status` | VARCHAR | Source status |
| `is_sale` | BOOLEAN | Status not in (`canceled`, `unavailable`) |
| `purchase_date_key` | INT | → `dim_date` |
| `approved_date_key` | INT | → `dim_date`; `-1` if NULL |
| `carrier_date_key` | INT | → `dim_date`; `-1` if NULL |
| `delivered_date_key` | INT | → `dim_date`; `-1` if NULL |
| `estimated_date_key` | INT | → `dim_date` |
| `item_count` | INT | Item lines; 0 for the 775 orders without items |
| `seller_count` | INT | Distinct sellers; > 1 for 1,278 orders |
| `order_product_revenue` | DECIMAL(12,2) | `SUM(price)` of the order's items |
| `order_freight` | DECIMAL(12,2) | `SUM(freight_value)` |
| `order_gmv` | DECIMAL(12,2) | Product revenue + freight |
| `order_payment_total` | DECIMAL(12,2) | `SUM(payment_value)`, for reconciliation only |
| `delivery_days` | INT | Purchase → customer delivery, in days; NULL if not delivered |
| `delay_days` | INT | Delivered date − estimated date; negative = early; NULL if not delivered |
| `is_delivered` | BOOLEAN | Status `delivered` **and** a delivered date exists |
| `is_late` | BOOLEAN | `delivered_date > estimated_date`; NULL if not delivered |

Totals are pre-aggregated from items and payments in the ETL, so
dashboards never join raw lines to raw payments.

### fact_payments

| | |
|---|---|
| **Grain** | One row per payment record |
| **Natural key** | `(order_id, payment_sequential)` (unique in the source) |
| **Surrogate key** | `payment_key` |
| **Rows** | 103,886 (≈ 519k at 5x) |

| Column | Type | Notes |
|--------|------|-------|
| `payment_key` | BIGINT | PK |
| `order_id` | VARCHAR | Degenerate dimension |
| `payment_sequential` | INT | Degenerate dimension |
| `purchase_date_key` | INT | → `dim_date` |
| `customer_key` | BIGINT | → `dim_customer` |
| `is_sale` | BOOLEAN | From the order |
| `payment_type` | VARCHAR | `credit_card`, `boleto`, `voucher`, `debit_card`, `not_defined`. Five values, so kept on the fact instead of a separate dimension |
| `payment_installments` | INT | 0 stored as 1 (2 rows) |
| `payment_value` | DECIMAL(10,2) | Additive |

### fact_reviews

| | |
|---|---|
| **Grain** | One row per order that has a review: its **latest** review |
| **Natural key** | `order_id` |
| **Surrogate key** | `review_key` |
| **Rows** | 98,673 (≈ 493k at 5x) |

Removing duplicates: the source has 99,224 rows. 547 orders have more
than one review; we keep the one with the latest
`review_answer_timestamp`. `review_id` is **not** unique in this fact.
The same review is attached to several orders 789 times in the source
(same score, same date), and each of those orders keeps its row.

| Column | Type | Notes |
|--------|------|-------|
| `review_key` | BIGINT | PK |
| `order_id` | VARCHAR | Degenerate dimension; drill-across to `fact_orders` |
| `review_id` | VARCHAR | Degenerate dimension; not unique |
| `customer_key` | BIGINT | → `dim_customer` |
| `purchase_date_key` | INT | → `dim_date`; review KPIs are grouped by order month |
| `review_creation_date_key` | INT | → `dim_date` (role) |
| `review_answer_date_key` | INT | → `dim_date` (role) |
| `review_score` | SMALLINT | 1--5; average it, don't sum it |
| `is_low_score` | BOOLEAN | `review_score <= 2` |
| `has_comment` | BOOLEAN | Comment message is not empty |

## Dimensions

### dim_customer --- SCD Type 2

| | |
|---|---|
| **Grain** | One row per customer per address version |
| **Natural key** | `customer_unique_id` |
| **Surrogate key** | `customer_key` |
| **Rows** | ≈ 96.4k (96,096 customers; 250 of them have more than one ZIP) |

Columns: `customer_key`, `customer_unique_id`, `zip_code_prefix`,
`city`, `state`, `geography_key` (→ `dim_geography`), `valid_from`,
`valid_to` (`9999-12-31` when current), `is_current`.

Tracked (Type 2) attributes: ZIP, city, state. A new version starts at
the purchase date of the first order placed from the new address. Facts
point to the version that was valid on the purchase date, so a state
report shows where the customer lived **when they bought**. Count
customers with `COUNT(DISTINCT customer_unique_id)`.

### dim_seller --- SCD Type 2

| | |
|---|---|
| **Grain** | One row per seller per address version |
| **Natural key** | `seller_id` |
| **Surrogate key** | `seller_key` |
| **Rows** | 3,095 |

Columns: `seller_key`, `seller_id`, `zip_code_prefix`, `city`, `state`,
`geography_key`, `valid_from`, `valid_to`, `is_current`.

The Olist source is a single snapshot, so every seller starts with one
version (`valid_from = 1900-01-01`). Type 2 is in place so the
incremental and synthetic loads in week 2 can record address changes.

### dim_product --- SCD Type 1

| | |
|---|---|
| **Grain** | One row per product |
| **Natural key** | `product_id` |
| **Surrogate key** | `product_key` |
| **Rows** | 32,951 |

Columns: `product_key`, `product_id`, `category_name_pt`,
`category_name_en`, `name_length`, `description_length`, `photos_qty`,
`weight_g`, `length_cm`, `height_cm`, `width_cm`.

610 products with a NULL category get `category_name_en = 'unknown'`.
`pc_gamer` and `portateis_cozinha_e_preparadores_de_alimentos` have no
row in the translation table, so they get manual English names. The
source misspellings (`product_name_lenght`) are fixed in the column names.

### dim_geography --- SCD Type 1

| | |
|---|---|
| **Grain** | One row per ZIP code prefix |
| **Natural key** | `zip_code_prefix` |
| **Surrogate key** | `geography_key` |
| **Rows** | ≈ 19.3k |

Columns: `geography_key`, `zip_code_prefix`, `city`, `state`, `region`
(N, NE, CO, SE, S), `latitude`, `longitude`.

Built by removing the 261,831 exact duplicate rows, then collapsing to
one row per prefix: median latitude/longitude, most frequent city and
state. Prefixes used by customers or sellers but missing from
geolocation (278 customers, 7 sellers) are added with NULL coordinates
and the customer's or seller's own city and state.

### dim_date --- static

| | |
|---|---|
| **Grain** | One row per calendar day |
| **Natural key** | `date` |
| **Surrogate key** | `date_key` (`YYYYMMDD`) |
| **Rows** | 2016-01-01 to 2020-12-31 (1,827 days, room for synthetic data) |

Columns: `date_key`, `date`, `year`, `quarter`, `month`, `month_name`,
`year_month`, `day_of_month`, `day_of_week`, `day_name`, `is_weekend`,
`is_partial_month` (true for 2016-09 to 2016-12 and 2018-09 to 2018-10,
the sparse boundary months).

## Coverage check

One row per KPI and the fact table that answers it. If a KPI had no
home, the schema would be missing something.

| KPI | Fact table | Dimensions used | OK? |
|-----|-----------|-----------------|-----|
| GMV | `fact_order_items` | date, product, customer, seller | ✅ |
| Product revenue | `fact_order_items` | date, product | ✅ |
| Orders | `fact_orders` | date, customer | ✅ |
| AOV | `fact_orders` | date | ✅ |
| Items per order | `fact_orders` | date | ✅ |
| Freight share of revenue | `fact_order_items` | date, product | ✅ |
| Active customers | `fact_orders` | date, customer | ✅ |
| Repeat customer rate | `fact_orders` | customer | ✅ |
| Cancellation rate | `fact_orders` | date | ✅ |
| On-time delivery rate | `fact_orders` | date, customer → geography | ✅ |
| Average delivery days | `fact_orders` | date, customer → geography | ✅ |
| Average delay for late orders | `fact_orders` | date | ✅ |
| Average review score | `fact_reviews` | date, customer | ✅ |
| Share of 1--2 star reviews | `fact_reviews` | date | ✅ |
| Seller GMV | `fact_order_items` | seller | ✅ |
| Payment type mix | `fact_payments` | date | ✅ |
| Average installments | `fact_payments` | date | ✅ |

Cross-fact questions, answered by drill-across on `order_id`:

| Question | How | Gap found? |
|----------|-----|------------|
| Do late deliveries lower review scores? | `fact_reviews` joined to `fact_orders` on `order_id` (both one row per order) | None |
| Review score by category | `fact_reviews` → distinct `(order_id, product_key)` from `fact_order_items` | None; an order with 2 categories counts once in each |
| Seller delivery times / late rate | Distinct `(order_id, seller_key)` from `fact_order_items`, joined to `fact_orders` for `delivery_days` / `is_late` | **Yes, partly.** `fact_orders` has no `seller_key` because 1,278 orders have several sellers. Delivery dates in the source are per order, so each seller in a multi-seller order gets that order's delivery. Counted once per seller per order, never per item. If this report gets heavy, add an aggregate `agg_seller_orders` (grain: seller × order). |

All 17 KPIs have a home; the one partial gap is documented above.
