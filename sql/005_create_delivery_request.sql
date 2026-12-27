CREATE TABLE core.delivery_request (
    delv_req_seq INTEGER NOT NULL,
    cust_seq INTEGER NOT NULL,
    delv_req_date DATE NOT NULL,
    is_confirmed BOOLEAN,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_delivery_request PRIMARY KEY (delv_req_seq),
    CONSTRAINT fk_delivery_request_customer FOREIGN KEY (cust_seq)
        REFERENCES core.customer (cust_seq)
);

CREATE INDEX ix_delivery_request_customer ON core.delivery_request (cust_seq);
