# RetailPulse AI --- Business Questions

The questions the warehouse and dashboards must answer. Each one maps to
KPIs in [`kpi_definitions.md`](kpi_definitions.md) and to fact tables in
[`star_schema.md`](star_schema.md).

Default analysis window: **2017-01 to 2018-08** (boundary months are
partial; see [`eda_findings.md`](eda_findings.md)).

## Sales

1.  How do monthly GMV and order count trend, and what is the
    month-over-month growth?
2.  How does average order value (AOV) change over time, and is growth
    driven by more orders or bigger orders?
3.  Which customer states generate the most GMV, and how does GMV per
    customer differ by state?

## Customers

4.  What share of customers come back to buy again, and how long is the
    gap between the first and second order?
5.  How many active customers do we have each month, and how many of
    them are new versus returning?

## Products

6.  Which categories bring the most revenue, and which are growing
    fastest (last 6 months vs. the previous 6)?
7.  How much of revenue goes to freight by category, and which
    categories have the highest freight share?

## Sellers

8.  Who are the top sellers by GMV, and how do their delivery times and
    late rates compare?
9.  How concentrated is GMV: what share comes from the top 10% of
    sellers?

## Delivery

10. What is the on-time delivery rate each month, and is it improving?
11. Which states have the worst late-delivery rate and the longest
    average delivery days?
12. When an order is late, how many days late is it on average?

## Reviews

13. Do late deliveries lower review scores?
14. Which categories and sellers have the highest share of 1--2 star
    reviews?

## Payments

15. What is the payment type mix, and how many installments do credit
    card buyers use on average? Does AOV differ by payment type?
