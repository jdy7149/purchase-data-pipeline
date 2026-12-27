CREATE TABLE core.customer (
    cust_seq INTEGER NOT NULL,
    cust_name TEXT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    deletion_detected_at TIMESTAMPTZ,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_customer PRIMARY KEY (cust_seq),
    CONSTRAINT ck_customer_deletion CHECK (is_deleted = (deletion_detected_at IS NOT NULL))
);
