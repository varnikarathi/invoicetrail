-- Phase 5: Add embedding model metadata and vector storage on source_documents

ALTER TABLE source_documents
    ADD COLUMN IF NOT EXISTS embedding_model VARCHAR(128),
    ADD COLUMN IF NOT EXISTS embedding_dim INTEGER,
    ADD COLUMN IF NOT EXISTS embedding_vector JSONB,
    ADD COLUMN IF NOT EXISTS embedding VECTOR(768);
