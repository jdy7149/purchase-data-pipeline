CREATE TABLE core.delivery_detail (
    delv_seq INTEGER NOT NULL,
    delv_serl INTEGER NOT NULL,
    item_seq INTEGER NOT NULL,
    price NUMERIC(19,5) NOT NULL,
    quantity NUMERIC(19,5) NOT NULL,
    amount NUMERIC(38,10) NOT NULL,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_delivery_detail PRIMARY KEY (delv_seq, delv_serl),
    CONSTRAINT fk_delivery_detail_delivery FOREIGN KEY (delv_seq)
        REFERENCES core.delivery (delv_seq),
    CONSTRAINT fk_delivery_detail_item FOREIGN KEY (item_seq)
        REFERENCES core.item (item_seq),
    CONSTRAINT ck_delivery_detail_quantity CHECK (quantity > 0 AND quantity <> 'NaN'::NUMERIC)
);

CREATE INDEX ix_delivery_detail_item ON core.delivery_detail (item_seq);
