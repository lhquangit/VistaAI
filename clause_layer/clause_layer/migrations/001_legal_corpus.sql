CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

ALTER TABLE clauses
    ADD COLUMN IF NOT EXISTS node_type VARCHAR(30),
    ADD COLUMN IF NOT EXISTS label VARCHAR(100),
    ADD COLUMN IF NOT EXISTS title TEXT,
    ADD COLUMN IF NOT EXISTS source_line_start INTEGER,
    ADD COLUMN IF NOT EXISTS source_line_end INTEGER,
    ADD COLUMN IF NOT EXISTS heading_path JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE clause_versions
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE clause_relations
    ADD COLUMN IF NOT EXISTS target_clause_version_id UUID
        REFERENCES clause_versions(id);

ALTER TABLE clause_versions
    DROP CONSTRAINT IF EXISTS clause_versions_check;
ALTER TABLE clause_versions
    ADD CONSTRAINT clause_versions_check
    CHECK (effective_to IS NULL OR effective_to >= effective_from);

ALTER TABLE clause_versions
    DROP CONSTRAINT IF EXISTS clause_versions_status_chk;
ALTER TABLE clause_versions
    ADD CONSTRAINT clause_versions_status_chk
    CHECK (status IN (
        'PENDING', 'ACTIVE', 'SUPERSEDED', 'REPEALED',
        'SUSPENDED', 'INVALID', 'CANCELLED'
    ));

ALTER TABLE clause_versions
    DROP CONSTRAINT IF EXISTS clause_versions_change_type_chk;
ALTER TABLE clause_versions
    ADD CONSTRAINT clause_versions_change_type_chk
    CHECK (change_type IN (
        'ORIGINAL', 'AMENDING_PROVISION', 'AMENDED', 'ADDED',
        'REPLACED', 'PARTIALLY_REPLACED', 'REPEALED', 'SUSPENDED'
    ));

ALTER TABLE clause_relations
    DROP CONSTRAINT IF EXISTS clause_relations_type_chk;
ALTER TABLE clause_relations
    ADD CONSTRAINT clause_relations_type_chk
    CHECK (relation_type IN (
        'REFERENCES', 'AMENDS', 'SUPERSEDES', 'PARTIALLY_SUPERSEDES',
        'REPEALS', 'REPEAL', 'ADDS', 'SUSPEND', 'SUSPENDS',
        'IMPLEMENTS', 'DERIVED_FROM', 'MAPS_TO'
    ));

CREATE UNIQUE INDEX IF NOT EXISTS uq_clause_relations_lineage
    ON clause_relations (
        source_clause_version_id,
        target_clause_id,
        relation_type,
        COALESCE(effective_from, DATE '0001-01-01')
    );

CREATE TABLE IF NOT EXISTS legal_ingestion_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    corpus_path TEXT NOT NULL,
    status VARCHAR(30) NOT NULL,
    file_count INTEGER NOT NULL DEFAULT 0,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    operation_count INTEGER NOT NULL DEFAULT 0,
    applied_count INTEGER NOT NULL DEFAULT 0,
    review_count INTEGER NOT NULL DEFAULT 0,
    summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS legal_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    chunk_key VARCHAR(255) NOT NULL UNIQUE,
    document_id UUID NOT NULL REFERENCES clause_documents(id),
    clause_id UUID REFERENCES clauses(id),
    clause_key VARCHAR(255) NOT NULL,
    chunk_type VARCHAR(40) NOT NULL,
    content TEXT NOT NULL,
    source_line_start INTEGER,
    source_line_end INTEGER,
    embedding VECTOR,
    embedding_model VARCHAR(255),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_legal_chunks_document
    ON legal_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_legal_chunks_clause
    ON legal_chunks(clause_key);
CREATE INDEX IF NOT EXISTS idx_legal_chunks_type
    ON legal_chunks(chunk_type);

CREATE TABLE IF NOT EXISTS amendment_operations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES legal_ingestion_runs(id) ON DELETE CASCADE,
    source_chunk_id UUID NOT NULL REFERENCES legal_chunks(id),
    source_article_key VARCHAR(255) NOT NULL,
    action_index INTEGER NOT NULL,
    operation VARCHAR(40) NOT NULL,
    target_document_code VARCHAR(255) NOT NULL,
    target_article_no VARCHAR(50),
    target_clause_no VARCHAR(50),
    target_point_no VARCHAR(100),
    target_clause_key VARCHAR(255) NOT NULL,
    resolved_clause_key VARCHAR(255),
    resolution_level VARCHAR(30),
    effective_from DATE,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    confidence NUMERIC(5,4),
    needs_review BOOLEAN NOT NULL DEFAULT FALSE,
    apply_status VARCHAR(40) NOT NULL,
    issue TEXT,
    result_clause_version_id UUID REFERENCES clause_versions(id),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(run_id, source_article_key, action_index)
);

CREATE INDEX IF NOT EXISTS idx_amendment_operations_target
    ON amendment_operations(target_clause_key);
CREATE INDEX IF NOT EXISTS idx_amendment_operations_source
    ON amendment_operations(source_article_key);
CREATE INDEX IF NOT EXISTS idx_amendment_operations_status
    ON amendment_operations(apply_status);

ALTER TABLE amendment_operations
    ADD COLUMN IF NOT EXISTS source_unit_key VARCHAR(255);

CREATE TABLE IF NOT EXISTS amendment_resolution_steps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    operation_id UUID NOT NULL REFERENCES amendment_operations(id)
        ON DELETE CASCADE,
    sequence INTEGER NOT NULL,
    candidate_clause_key VARCHAR(255) NOT NULL,
    legal_level VARCHAR(30),
    found BOOLEAN NOT NULL,
    selected BOOLEAN NOT NULL DEFAULT FALSE,
    current_clause_version_id UUID REFERENCES clause_versions(id),
    current_status VARCHAR(30),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(operation_id, sequence)
);

CREATE INDEX IF NOT EXISTS idx_resolution_steps_operation
    ON amendment_resolution_steps(operation_id, sequence);
