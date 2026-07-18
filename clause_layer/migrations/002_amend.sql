-- VistaAI — amendment flow persistence (documents + analysis history).
-- Additive to 001; idempotent. Same Postgres/pgvector DB as SAG.
--
-- NOTE: tables are namespaced `clause_*` because SAG already owns a `documents`
-- table in this shared DB (different schema). Never collide with SAG core.
--
-- Why: the amendment flow must know (1) which circulars were uploaded and
-- (2) whether the company already adapted its legacy to them. That state is
-- persisted here so a "Thông tư sửa đổi, bổ sung" can find its parent and its
-- prior analysis instead of recomputing blind.

BEGIN;

-- Documents we ingest — internal company docs AND external circulars.
-- clauses.original_document_id / clause_versions.created_by_document_id point here.
CREATE TABLE IF NOT EXISTS clause_documents (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doc_code           VARCHAR(255) NOT NULL UNIQUE,   -- '10/2024/TT-NHNN' | 'SHB-TGKH'
    title              TEXT,
    kind               VARCHAR(20) NOT NULL,           -- INTERNAL | CIRCULAR
    doc_type           VARCHAR(20) NOT NULL DEFAULT 'REGULAR',  -- REGULAR | AMENDMENT
    parent_document_id UUID REFERENCES clause_documents(id),  -- amendment → parent circular
    effective_from     DATE,
    created_at         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT clause_documents_kind_chk CHECK (kind IN ('INTERNAL','CIRCULAR')),
    CONSTRAINT clause_documents_type_chk CHECK (doc_type IN ('REGULAR','AMENDMENT'))
);

-- One row per Type-A analysis run (a circular compared vs internal legacy).
CREATE TABLE IF NOT EXISTS clause_analyses (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES clause_documents(id),  -- the circular analyzed
    as_of       DATE NOT NULL,
    summary     JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- clock_timestamp() (not CURRENT_TIMESTAMP) so two runs in one txn get
    -- distinct timestamps → latest_analysis() ordering stays deterministic.
    created_at  TIMESTAMP NOT NULL DEFAULT clock_timestamp()
);

-- Per-gap rows. status OPEN → RESOLVED (via /recheck) tells us the company
-- adapted its legacy to that circular; NEW = surfaced by a later re-check.
CREATE TABLE IF NOT EXISTS clause_analysis_gaps (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    analysis_id         UUID NOT NULL REFERENCES clause_analyses(id) ON DELETE CASCADE,
    gap_id              VARCHAR(255) NOT NULL,
    gap_type            VARCHAR(30) NOT NULL,
    severity            VARCHAR(10) NOT NULL,
    status              VARCHAR(10) NOT NULL DEFAULT 'OPEN',
    new_reg_clause_key  VARCHAR(255),
    internal_clause_key VARCHAR(255),
    new_value           TEXT,
    internal_value      TEXT,
    reason              TEXT,
    remediation_text    TEXT NOT NULL DEFAULT '',
    needs_review        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT clause_analysis_gaps_status_chk CHECK (status IN ('OPEN','RESOLVED','NEW'))
);

CREATE INDEX IF NOT EXISTS idx_clause_documents_parent ON clause_documents (parent_document_id);
CREATE INDEX IF NOT EXISTS idx_clause_analyses_document ON clause_analyses (document_id);
CREATE INDEX IF NOT EXISTS idx_clause_analysis_gaps_anly ON clause_analysis_gaps (analysis_id);

COMMIT;
