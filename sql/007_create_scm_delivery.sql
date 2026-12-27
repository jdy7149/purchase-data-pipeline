CREATE TABLE core.scm_delivery (
    delv_seq INTEGER NOT NULL,
    delv_date DATE NOT NULL,
    cust_seq INTEGER NOT NULL,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_scm_delivery PRIMARY KEY (delv_seq),
    CONSTRAINT fk_scm_delivery_customer FOREIGN KEY (cust_seq)
        REFERENCES core.customer (cust_seq)
);

CREATE INDEX ix_scm_delivery_customer ON core.scm_delivery (cust_seq);
