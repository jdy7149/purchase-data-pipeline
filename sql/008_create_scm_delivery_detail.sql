CREATE TABLE core.scm_delivery_detail (
    delv_seq INTEGER NOT NULL,
    delv_serl INTEGER NOT NULL,
    item_seq INTEGER NOT NULL,
    price NUMERIC(19,5) NOT NULL,
    quantity NUMERIC(19,5) NOT NULL,
    amount NUMERIC(38,10) NOT NULL,
    delv_req_seq INTEGER NOT NULL,
    delv_req_serl INTEGER NOT NULL,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_scm_delivery_detail PRIMARY KEY (delv_seq, delv_serl),
    CONSTRAINT fk_scm_delivery_detail_scm_delivery FOREIGN KEY (delv_seq)
        REFERENCES core.scm_delivery (delv_seq),
    CONSTRAINT fk_scm_delivery_detail_item FOREIGN KEY (item_seq)
        REFERENCES core.item (item_seq),
    CONSTRAINT fk_scm_delivery_detail_delivery_request_detail FOREIGN KEY (delv_req_seq, delv_req_serl)
        REFERENCES core.delivery_request_detail (delv_req_seq, delv_req_serl),
    CONSTRAINT ck_scm_delivery_detail_quantity CHECK (quantity > 0 AND quantity <> 'NaN'::NUMERIC)
);

CREATE INDEX ix_scm_delivery_detail_item ON core.scm_delivery_detail (item_seq);
CREATE INDEX ix_scm_delivery_detail_delivery_request_detail ON core.scm_delivery_detail (delv_req_seq, delv_req_serl);
