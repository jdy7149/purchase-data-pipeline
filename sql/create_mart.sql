-- Install after sql/reconcile.sql. Refresh is a separate, atomic operation.
CREATE TABLE IF NOT EXISTS mart.dim_customer (
    customer_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cust_seq INTEGER NOT NULL,
    cust_name TEXT NOT NULL,
    valid_from TIMESTAMPTZ NOT NULL,
    valid_to TIMESTAMPTZ,
    is_current BOOLEAN GENERATED ALWAYS AS (valid_to IS NULL) STORED,
    UNIQUE (cust_seq, valid_from),
    CHECK (valid_to > valid_from)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_current_customer
    ON mart.dim_customer (cust_seq) WHERE valid_to IS NULL;

CREATE TABLE IF NOT EXISTS mart.dim_item (
    item_seq INTEGER PRIMARY KEY,
    item_no TEXT NOT NULL,
    item_name TEXT NOT NULL,
    spec TEXT,
    is_active BOOLEAN NOT NULL,
    is_deleted BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS mart.dim_date (
    calendar_date DATE PRIMARY KEY,
    month_start DATE NOT NULL,
    calendar_year INTEGER NOT NULL,
    quarter_number INTEGER NOT NULL,
    iso_weekday INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS mart.fact_purchase (
    po_seq INTEGER NOT NULL,
    po_serl INTEGER NOT NULL,
    po_date DATE NOT NULL REFERENCES mart.dim_date,
    due_date DATE REFERENCES mart.dim_date,
    customer_sk BIGINT NOT NULL REFERENCES mart.dim_customer,
    item_seq INTEGER NOT NULL REFERENCES mart.dim_item,
    is_confirmed BOOLEAN,
    is_stopped BOOLEAN,
    quantity NUMERIC(19,5) NOT NULL,
    price NUMERIC(19,5) NOT NULL,
    amount NUMERIC(38,10) NOT NULL,
    PRIMARY KEY (po_seq, po_serl)
);

CREATE TABLE IF NOT EXISTS mart.fact_delivery (
    delv_seq INTEGER NOT NULL,
    delv_serl INTEGER NOT NULL,
    delv_date DATE NOT NULL REFERENCES mart.dim_date,
    customer_sk BIGINT NOT NULL REFERENCES mart.dim_customer,
    item_seq INTEGER NOT NULL REFERENCES mart.dim_item,
    po_seq INTEGER NOT NULL,
    po_serl INTEGER NOT NULL,
    quantity NUMERIC(19,5) NOT NULL,
    price NUMERIC(19,5) NOT NULL,
    amount NUMERIC(38,10) NOT NULL,
    PRIMARY KEY (delv_seq, delv_serl),
    FOREIGN KEY (po_seq, po_serl) REFERENCES mart.fact_purchase
);

CREATE INDEX IF NOT EXISTS ix_fact_delivery_order
    ON mart.fact_delivery (po_seq, po_serl, delv_date);

CREATE OR REPLACE FUNCTION mart.refresh()
RETURNS VOID LANGUAGE plpgsql AS $$
BEGIN
    -- Share the loader lock. A failed refresh leaves the prior mart intact.
    PERFORM pg_advisory_xact_lock(721405);
    IF EXISTS (SELECT FROM audit.load_issues)
       OR EXISTS (SELECT FROM audit.deletion_candidates)
       OR EXISTS (SELECT FROM audit.erp_progress_issues)
       OR EXISTS (SELECT FROM audit.reconcile_deliveries('infinity', interval '0')
                  WHERE review_required) THEN
        RAISE EXCEPTION 'Mart refresh blocked: review load issues, deletions and reconciliation';
    END IF;

    UPDATE mart.dim_customer d
    SET valid_to = c.source_updated_at
    FROM core.customer c
    WHERE c.cust_seq = d.cust_seq AND d.valid_to IS NULL
      AND d.cust_name IS DISTINCT FROM c.cust_name;

    -- A first observation has no known start. Use it for earlier transactions.
    INSERT INTO mart.dim_customer (cust_seq, cust_name, valid_from)
    SELECT c.cust_seq, c.cust_name, COALESCE(MAX(d.valid_to), '-infinity')
    FROM core.customer c LEFT JOIN mart.dim_customer d USING (cust_seq)
    GROUP BY c.cust_seq, c.cust_name
    HAVING COUNT(*) FILTER (WHERE d.customer_sk IS NOT NULL AND d.valid_to IS NULL) = 0;

    INSERT INTO mart.dim_item
    SELECT item_seq, item_no, item_name, spec, is_active, is_deleted FROM core.item
    ON CONFLICT (item_seq) DO UPDATE SET
        item_no = EXCLUDED.item_no, item_name = EXCLUDED.item_name,
        spec = EXCLUDED.spec, is_active = EXCLUDED.is_active,
        is_deleted = EXCLUDED.is_deleted;

    WITH dates AS (
        SELECT po_date AS dt FROM core.purchase_order
        UNION ALL SELECT due_date FROM core.purchase_order_detail
        UNION ALL SELECT delv_date FROM core.delivery
    ), bounds AS (SELECT MIN(dt) AS lo, MAX(dt) AS hi FROM dates)
    INSERT INTO mart.dim_date
    SELECT lo + n, date_trunc('month', (lo + n)::timestamp)::date,
           EXTRACT(year FROM lo + n), EXTRACT(quarter FROM lo + n),
           EXTRACT(isodow FROM lo + n)
    FROM bounds CROSS JOIN LATERAL generate_series(0, hi - lo) AS days(n)
    ON CONFLICT DO NOTHING;

    DELETE FROM mart.fact_delivery;
    DELETE FROM mart.fact_purchase;

    -- Business dates have day precision. Use the customer version at Korean day-end.
    INSERT INTO mart.fact_purchase
    SELECT l.po_seq, l.po_serl, h.po_date, l.due_date, c.customer_sk, l.item_seq,
           h.is_confirmed, l.is_stopped, l.quantity, l.price, l.amount
    FROM core.purchase_order_detail l JOIN core.purchase_order h USING (po_seq)
    JOIN mart.dim_customer c ON c.cust_seq = h.cust_seq
     AND c.valid_from < ((h.po_date + 1)::timestamp AT TIME ZONE 'Asia/Seoul')
     AND (c.valid_to IS NULL OR c.valid_to >= ((h.po_date + 1)::timestamp AT TIME ZONE 'Asia/Seoul'));

    INSERT INTO mart.fact_delivery
    SELECT l.delv_seq, l.delv_serl, h.delv_date, c.customer_sk, l.item_seq,
           p.from_seq, p.from_serl, l.quantity, l.price, l.amount
    FROM core.delivery_detail l JOIN core.delivery h USING (delv_seq)
    JOIN core.delivery_progress p ON (p.to_seq,p.to_serl) = (l.delv_seq,l.delv_serl)
    JOIN mart.dim_customer c ON c.cust_seq = h.cust_seq
     AND c.valid_from < ((h.delv_date + 1)::timestamp AT TIME ZONE 'Asia/Seoul')
     AND (c.valid_to IS NULL OR c.valid_to >= ((h.delv_date + 1)::timestamp AT TIME ZONE 'Asia/Seoul'));

    IF (SELECT COUNT(*) FROM mart.fact_purchase) <> (SELECT COUNT(*) FROM core.purchase_order_detail)
       OR (SELECT COUNT(*) FROM mart.fact_delivery) <> (SELECT COUNT(*) FROM core.delivery_detail) THEN
        RAISE EXCEPTION 'Mart refresh lost source rows';
    END IF;
END;
$$;

CREATE OR REPLACE VIEW mart.order_fulfillment AS
WITH shipments AS (
    SELECT po_seq, po_serl, delv_date,
           SUM(quantity) OVER (PARTITION BY po_seq, po_serl ORDER BY delv_date,
                               delv_seq, delv_serl ROWS UNBOUNDED PRECEDING) AS cumulative
    FROM mart.fact_delivery
), completion AS (
    SELECT p.po_seq, p.po_serl, COALESCE(MAX(s.cumulative), 0) AS delivered_qty,
           MIN(s.delv_date) FILTER (WHERE s.cumulative >= p.quantity) AS completed_on
    FROM mart.fact_purchase p LEFT JOIN shipments s USING (po_seq, po_serl)
    GROUP BY p.po_seq, p.po_serl
)
SELECT p.*, c.delivered_qty, p.quantity - c.delivered_qty AS remaining_qty,
       c.completed_on, c.completed_on - p.po_date AS lead_days,
       CASE WHEN p.due_date IS NULL THEN NULL
            WHEN c.completed_on IS NOT NULL THEN c.completed_on <= p.due_date
            WHEN p.due_date < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Seoul')::date THEN FALSE
       END AS on_time
FROM mart.fact_purchase p JOIN completion c USING (po_seq, po_serl);

CREATE OR REPLACE VIEW mart.monthly_procurement AS
SELECT d.month_start, c.cust_seq, c.cust_name, COUNT(*) AS order_lines,
       SUM(f.amount) AS purchase_amount, SUM(f.quantity) AS ordered_qty,
       SUM(f.delivered_qty) AS delivered_qty,
       ROUND(100 * SUM(f.delivered_qty) / NULLIF(SUM(f.quantity), 0), 2) AS fulfillment_pct,
       ROUND(100 * AVG(f.on_time::integer), 2) AS on_time_pct,
       ROUND(AVG(f.lead_days), 2) AS avg_lead_days
FROM mart.order_fulfillment f
JOIN mart.dim_date d ON d.calendar_date = f.po_date
JOIN mart.dim_customer c USING (customer_sk)
WHERE f.is_confirmed IS TRUE AND f.is_stopped IS FALSE
GROUP BY d.month_start, c.cust_seq, c.cust_name;
