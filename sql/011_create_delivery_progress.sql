CREATE TABLE core.delivery_progress (
    from_seq INTEGER NOT NULL,
    from_serl INTEGER NOT NULL,
    to_seq INTEGER NOT NULL,
    to_serl INTEGER NOT NULL,
    qty NUMERIC(19,5) NOT NULL,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_delivery_progress PRIMARY KEY (to_seq, to_serl),
    CONSTRAINT fk_delivery_progress_purchase_order_detail FOREIGN KEY (from_seq, from_serl)
        REFERENCES core.purchase_order_detail (po_seq, po_serl),
    CONSTRAINT fk_delivery_progress_delivery_detail FOREIGN KEY (to_seq, to_serl)
        REFERENCES core.delivery_detail (delv_seq, delv_serl),
    CONSTRAINT ck_delivery_progress_qty CHECK (qty > 0 AND qty <> 'NaN'::NUMERIC)
);

CREATE INDEX ix_delivery_progress_purchase_order_detail ON core.delivery_progress (from_seq, from_serl);
