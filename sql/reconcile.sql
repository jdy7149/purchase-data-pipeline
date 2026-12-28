-- Run after loading the snapshot. No delivery identifier is shared across systems.
CREATE OR REPLACE VIEW audit.erp_progress_issues AS
SELECT d.delv_seq, d.delv_serl, p.from_seq AS po_seq, p.from_serl AS po_serl,
       d.quantity AS delivery_qty, p.qty AS progress_qty, d.source_updated_at,
       CASE WHEN p.to_seq IS NULL THEN 'MISSING_PROGRESS'
            ELSE 'PROGRESS_QUANTITY_MISMATCH' END AS reason
FROM core.delivery_detail d
LEFT JOIN core.delivery_progress p
  ON (p.to_seq, p.to_serl) = (d.delv_seq, d.delv_serl)
WHERE p.qty IS DISTINCT FROM d.quantity;

-- Compare the latest available versions up to a common source-time cutoff.
-- Grace is measured from the last observed shipment change on the order line.
CREATE OR REPLACE FUNCTION audit.reconcile_deliveries(
    cutoff TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    grace INTERVAL DEFAULT INTERVAL '48 hours'
)
RETURNS TABLE (
    po_seq INTEGER, po_serl INTEGER, scm_qty NUMERIC, erp_qty NUMERIC,
    qty_delta NUMERIC, scm_amount NUMERIC, erp_amount NUMERIC,
    amount_delta NUMERIC, status TEXT, review_required BOOLEAN
)
LANGUAGE SQL STABLE AS $$
WITH scm AS (
    SELECT r.po_seq, r.po_serl, SUM(d.quantity) AS qty, SUM(d.amount) AS amount,
           MAX(d.source_updated_at) AS last_change
    FROM core.scm_delivery_detail d
    JOIN core.delivery_request_detail r USING (delv_req_seq, delv_req_serl)
    WHERE d.source_updated_at <= cutoff AND r.source_updated_at <= cutoff
    GROUP BY r.po_seq, r.po_serl
), erp AS (
    SELECT p.from_seq AS po_seq, p.from_serl AS po_serl,
           SUM(d.quantity) AS qty, SUM(d.amount) AS amount,
           MAX(GREATEST(d.source_updated_at, p.source_updated_at)) AS last_change,
           BOOL_OR(p.qty <> d.quantity) AS bad_progress
    FROM core.delivery_detail d
    JOIN core.delivery_progress p ON (p.to_seq, p.to_serl) = (d.delv_seq, d.delv_serl)
    WHERE d.source_updated_at <= cutoff AND p.source_updated_at <= cutoff
    GROUP BY p.from_seq, p.from_serl
), comparison AS (
    SELECT o.po_seq, o.po_serl, COALESCE(s.qty, 0) AS sq, COALESCE(e.qty, 0) AS eq,
           COALESCE(s.amount, 0) AS sa, COALESCE(e.amount, 0) AS ea,
           GREATEST(s.last_change, e.last_change) AS latest, e.bad_progress
    FROM core.purchase_order_detail o
    LEFT JOIN scm s USING (po_seq, po_serl)
    LEFT JOIN erp e USING (po_seq, po_serl)
    WHERE o.source_updated_at <= cutoff
), quality AS (
    -- Unlinked deliveries cannot safely be attributed to any single order line.
    SELECT EXISTS (SELECT FROM audit.load_issues)
        OR EXISTS (SELECT FROM audit.deletion_candidates) OR EXISTS (
        SELECT FROM core.delivery_detail d
        LEFT JOIN core.delivery_progress p
          ON (p.to_seq, p.to_serl) = (d.delv_seq, d.delv_serl)
         AND p.source_updated_at <= cutoff
        WHERE d.source_updated_at <= cutoff AND p.qty IS DISTINCT FROM d.quantity
    ) AS blocked
)
SELECT c.po_seq, c.po_serl, sq, eq, sq - eq, sa, ea, sa - ea,
       CASE WHEN bad_progress THEN 'INVALID_PROGRESS'
            WHEN latest IS NULL THEN 'NO_DELIVERY'
            WHEN sq = eq AND sa = ea THEN 'MATCH'
            WHEN latest + grace > cutoff THEN 'PENDING'
            WHEN eq = 0 THEN 'SCM_ONLY'
            WHEN sq = 0 THEN 'ERP_ONLY'
            WHEN sq <> eq THEN 'QUANTITY_MISMATCH'
            ELSE 'AMOUNT_MISMATCH' END,
       blocked OR sq <> eq OR sa <> ea
FROM comparison c CROSS JOIN quality;
$$;
