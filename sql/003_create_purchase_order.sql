CREATE TABLE core.purchase_order (
    po_seq INTEGER NOT NULL,
    cust_seq INTEGER NOT NULL,
    po_date DATE NOT NULL,
    is_confirmed BOOLEAN,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_purchase_order PRIMARY KEY (po_seq),
    CONSTRAINT fk_purchase_order_customer FOREIGN KEY (cust_seq)
        REFERENCES core.customer (cust_seq)
);

CREATE INDEX ix_purchase_order_customer ON core.purchase_order (cust_seq);
