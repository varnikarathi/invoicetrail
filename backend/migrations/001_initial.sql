-- Initial PostgreSQL + pgvector schema for InvoiceTrail (Phase 3)

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS source_documents (
    id SERIAL PRIMARY KEY,
    external_id VARCHAR(128) NOT NULL UNIQUE,
    source_type VARCHAR(16) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    sender VARCHAR(255),
    recipient VARCHAR(255),
    subject VARCHAR(500),
    raw_text TEXT NOT NULL,
    doc_type VARCHAR(32) NOT NULL,
    trusted_sender BOOLEAN NOT NULL DEFAULT FALSE,
    extracted_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS invoices (
    id SERIAL PRIMARY KEY,
    invoice_number VARCHAR(64) NOT NULL UNIQUE,
    client VARCHAR(255) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    paid_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    currency VARCHAR(3) NOT NULL,
    issue_date DATE NOT NULL,
    due_date DATE NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'unpaid',
    is_overdue BOOLEAN NOT NULL DEFAULT FALSE,
    days_overdue INTEGER NOT NULL DEFAULT 0,
    source_document_id INTEGER NOT NULL REFERENCES source_documents(id)
);

CREATE TABLE IF NOT EXISTS payments (
    id SERIAL PRIMARY KEY,
    source_document_id INTEGER NOT NULL UNIQUE REFERENCES source_documents(id),
    invoice_id INTEGER REFERENCES invoices(id),
    client VARCHAR(255),
    invoice_number VARCHAR(64),
    amount NUMERIC(12, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL,
    payment_date DATE NOT NULL,
    payment_reference VARCHAR(128),
    dedupe_key VARCHAR(128) NOT NULL,
    is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_of_id INTEGER REFERENCES payments(id),
    trusted_sender BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(32) NOT NULL DEFAULT 'review'
);

CREATE INDEX IF NOT EXISTS ix_payments_dedupe_key ON payments(dedupe_key);

CREATE TABLE IF NOT EXISTS review_items (
    id SERIAL PRIMARY KEY,
    source_document_id INTEGER NOT NULL UNIQUE REFERENCES source_documents(id),
    candidate_invoice_id INTEGER REFERENCES invoices(id),
    payment_id INTEGER REFERENCES payments(id),
    reason_code VARCHAR(64) NOT NULL,
    reason TEXT NOT NULL,
    is_untrusted_sender BOOLEAN NOT NULL DEFAULT FALSE,
    evidence JSONB NOT NULL,
    decision VARCHAR(32) NOT NULL DEFAULT 'pending',
    decided_at TIMESTAMPTZ
);
