CREATE TABLE core.purchase_order_detail (
    po_seq INTEGER NOT NULL,
    po_serl INTEGER NOT NULL,
    item_seq INTEGER NOT NULL,
    quantity NUMERIC(19,5) NOT NULL,
    price NUMERIC(19,5) NOT NULL,
    amount NUMERIC(38,10) NOT NULL,
    due_date DATE,
    is_stopped BOOLEAN,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_purchase_order_detail PRIMARY KEY (po_seq, po_serl),
    CONSTRAINT fk_purchase_order_detail_purchase_order FOREIGN KEY (po_seq)
        REFERENCES core.purchase_order (po_seq),
    CONSTRAINT fk_purchase_order_detail_item FOREIGN KEY (item_seq)
        REFERENCES core.item (item_seq),
    CONSTRAINT ck_purchase_order_detail_quantity CHECK (quantity > 0 AND quantity <> 'NaN'::NUMERIC)
);

CREATE INDEX ix_purchase_order_detail_item ON core.purchase_order_detail (item_seq);
