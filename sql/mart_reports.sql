-- Monthly order cohorts. Recompute percentages from totals across suppliers.
SELECT month_start, SUM(purchase_amount) AS purchase_amount,
       ROUND(100 * SUM(delivered_qty) / NULLIF(SUM(ordered_qty), 0), 2) AS fulfillment_pct
FROM mart.monthly_procurement GROUP BY month_start ORDER BY month_start;

-- Supplier performance by the name recorded on each order date.
SELECT * FROM mart.monthly_procurement ORDER BY month_start, purchase_amount DESC;

-- Open quantities, including orders without any deliveries.
SELECT po_seq, po_serl, due_date, remaining_qty
FROM mart.order_fulfillment
WHERE is_confirmed IS TRUE AND is_stopped IS FALSE AND remaining_qty > 0
ORDER BY due_date, po_seq, po_serl;
