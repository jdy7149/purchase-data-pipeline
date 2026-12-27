CREATE TABLE core.item (
    item_seq INTEGER NOT NULL,
    item_name TEXT NOT NULL,
    item_no TEXT NOT NULL,
    spec TEXT,
    is_active BOOLEAN NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    deletion_detected_at TIMESTAMPTZ,
    source_updated_by INTEGER,
    source_updated_at TIMESTAMPTZ NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_item PRIMARY KEY (item_seq),
    CONSTRAINT uq_item_no UNIQUE (item_no),
    CONSTRAINT ck_item_deletion CHECK (is_deleted = (deletion_detected_at IS NOT NULL))
);
