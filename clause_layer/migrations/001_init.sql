-- VistaAI Clause Versioning Layer — schema init (TOPIC.md §9)
-- Runs in the SAME Postgres/pgvector DB as SAG (database `sag`).
-- Idempotent: safe to re-run. Enums enforced via CHECK (VARCHAR columns per §9).

BEGIN;

-- gen_random_uuid() is in Postgres core since v13 (pg16 image ships it).

-- 9.1 clauses — fixed identity + structure of a legal clause.
CREATE TABLE IF NOT EXISTS clauses (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clause_key           VARCHAR(255) NOT NULL UNIQUE,
    original_document_id UUID NOT NULL,
    article_no           VARCHAR(50),
    clause_no            VARCHAR(50),
    point_no             VARCHAR(50),
    parent_clause_id     UUID REFERENCES clauses(id),
    created_at           TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 9.2 clause_versions — content of a clause per effective period.
CREATE TABLE IF NOT EXISTS clause_versions (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clause_id             UUID NOT NULL REFERENCES clauses(id),
    version_no            INTEGER NOT NULL,
    content               TEXT NOT NULL,
    effective_from        DATE NOT NULL,
    effective_to          DATE,
    status                VARCHAR(30) NOT NULL,
    change_type           VARCHAR(30) NOT NULL DEFAULT 'ORIGINAL',
    created_by_document_id UUID NOT NULL,
    previous_version_id   UUID REFERENCES clause_versions(id),
    source_chunk_id       VARCHAR(255),
    extraction_confidence DECIMAL(5,4),
    created_at            TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (clause_id, version_no),
    CHECK (effective_to IS NULL OR effective_to > effective_from),
    CONSTRAINT clause_versions_status_chk CHECK (
        status IN ('PENDING','ACTIVE','SUPERSEDED','REPEALED','INVALID','CANCELLED')
    ),
    CONSTRAINT clause_versions_change_type_chk CHECK (
        change_type IN ('ORIGINAL','AMENDED','REPLACED','PARTIALLY_REPLACED','REPEALED')
    )
);

-- 9.3 clause_relations — REFERENCES / AMENDS / SUPERSEDES / ... edges.
CREATE TABLE IF NOT EXISTS clause_relations (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_clause_version_id UUID NOT NULL REFERENCES clause_versions(id),
    target_clause_id         UUID NOT NULL REFERENCES clauses(id),
    relation_type            VARCHAR(30) NOT NULL,
    effective_from           DATE,
    created_at               TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT clause_relations_type_chk CHECK (
        relation_type IN ('REFERENCES','AMENDS','SUPERSEDES','PARTIALLY_SUPERSEDES','REPEALS')
    )
);

-- Indexes for the Effective Version Resolver (§11.1) and lookups.
CREATE INDEX IF NOT EXISTS idx_clause_versions_resolve
    ON clause_versions (clause_id, effective_from, effective_to);
CREATE INDEX IF NOT EXISTS idx_clause_versions_status
    ON clause_versions (status);
CREATE INDEX IF NOT EXISTS idx_clause_relations_source
    ON clause_relations (source_clause_version_id);
CREATE INDEX IF NOT EXISTS idx_clause_relations_target
    ON clause_relations (target_clause_id);

COMMIT;
