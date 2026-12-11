-- Phase 7: Gmail origin/direction tracking and incremental historyId state

ALTER TABLE source_documents
    ADD COLUMN IF NOT EXISTS origin VARCHAR(16) NOT NULL DEFAULT 'seed',
    ADD COLUMN IF NOT EXISTS direction VARCHAR(16) NOT NULL DEFAULT 'incoming';

CREATE TABLE IF NOT EXISTS gmail_sync_state (
    id SERIAL PRIMARY KEY,
    account_label VARCHAR(64) NOT NULL UNIQUE DEFAULT 'default',
    history_id VARCHAR(128),
    last_synced_at TIMESTAMPTZ
);
