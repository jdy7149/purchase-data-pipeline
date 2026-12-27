CREATE TABLE core.delivery_request_detail (
    delv_req_seq INTEGER NOT NULL,
    delv_req_serl INTEGER NOT NULL,
    item_seq INTEGER NOT NULL,
    price NUMERIC(19,5) NOT NULL,
    quantity NUMERIC(19,5) NOT NULL,
    amount NUMERIC(38,10) NOT NULL,
    is_stopped BOOLEAN,
    po_seq INTEGER NOT NULL,
    po_serl INTEGER NOT NULL,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_delivery_request_detail PRIMARY KEY (delv_req_seq, delv_req_serl),
    CONSTRAINT fk_delivery_request_detail_delivery_request FOREIGN KEY (delv_req_seq)
        REFERENCES core.delivery_request (delv_req_seq),
    CONSTRAINT fk_delivery_request_detail_item FOREIGN KEY (item_seq)
        REFERENCES core.item (item_seq),
    CONSTRAINT fk_delivery_request_detail_purchase_order_detail FOREIGN KEY (po_seq, po_serl)
        REFERENCES core.purchase_order_detail (po_seq, po_serl),
    CONSTRAINT ck_delivery_request_detail_quantity CHECK (quantity > 0 AND quantity <> 'NaN'::NUMERIC)
);

CREATE INDEX ix_delivery_request_detail_item ON core.delivery_request_detail (item_seq);
CREATE INDEX ix_delivery_request_detail_purchase_order_detail ON core.delivery_request_detail (po_seq, po_serl);
