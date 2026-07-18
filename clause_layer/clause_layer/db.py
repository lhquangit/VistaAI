from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


def postgres_dsn_from_env(
    env_file: Path,
    *,
    host: str = "127.0.0.1",
    port: int = 55432,
) -> str:
    values = _read_env(env_file)
    user = values.get("POSTGRES_USER", "sag")
    password = values["POSTGRES_PASSWORD"]
    database = values.get("POSTGRES_DB", "sag")
    return (
        f"postgresql://{quote(user)}:{quote(password)}"
        f"@{host}:{port}/{quote(database)}"
    )


@dataclass(frozen=True)
class PersistResult:
    run_id: str
    document_count: int
    chunk_count: int
    clause_count: int
    version_count: int
    operation_count: int
    resolution_step_count: int


class PostgresLegalRepository:
    """Persist a deterministic pipeline result into the shared SAG database.

    The full corpus synchronization and every amendment Article's ordered
    action list are committed transactionally. Existing Clause IDs are reused,
    making repeated imports idempotent for Clause/ClauseVersion rows.
    """

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def migrate(self, connection: psycopg.Connection) -> None:
        migration = (
            Path(__file__).parent
            / "migrations"
            / "001_legal_corpus.sql"
        ).read_text(encoding="utf-8")
        connection.execute(migration)

    @staticmethod
    def _source_path(classification: dict[str, Any]) -> str:
        return f"nha_nuoc/{Path(classification['path']).name}"

    @staticmethod
    def _change_type(value: str) -> str:
        return {
            "AMEND": "AMENDED",
            "ADD": "ADDED",
            "REPLACE_TEXT": "REPLACED",
        }.get(value, value)

    def persist(
        self,
        result: dict[str, Any],
        *,
        corpus_path: str,
    ) -> PersistResult:
        classifications = {
            item["document_code"]: item
            for item in result["classifications"]
        }
        snapshot = result["store"]
        with self.connect() as connection:
            with connection.transaction():
                self.migrate(connection)
                run_id = connection.execute(
                    """
                    INSERT INTO legal_ingestion_runs
                        (corpus_path, status, file_count, summary)
                    VALUES (%s, 'RUNNING', %s, %s)
                    RETURNING id
                    """,
                    (
                        corpus_path,
                        result["summary"]["file_count"],
                        Jsonb(result["summary"]),
                    ),
                ).fetchone()["id"]

                document_ids = self._upsert_documents(
                    connection, classifications
                )
                clause_ids = self._upsert_clauses(
                    connection, snapshot["clauses"], document_ids
                )
                version_ids = self._upsert_versions(
                    connection,
                    snapshot["versions"],
                    document_ids,
                    clause_ids,
                )
                amendment_document_ids = [
                    document_ids[code]
                    for code, item in classifications.items()
                    if item["kind"] == "AMENDMENT"
                ]
                self._sync_relations(
                    connection,
                    snapshot["relations"],
                    clause_ids,
                    version_ids,
                    amendment_document_ids,
                )
                chunk_ids = self._upsert_chunks(
                    connection,
                    result.get("source_nodes", snapshot["clauses"]),
                    result.get("source_action_chunks", []),
                    classifications,
                    document_ids,
                    clause_ids,
                )
                self._link_version_source_chunks(
                    connection,
                    snapshot["versions"],
                    snapshot["relations"],
                    version_ids,
                    chunk_ids,
                )
                operation_count, resolution_count = self._persist_decisions(
                    connection,
                    run_id,
                    result["agent_decisions"],
                    result["applications"],
                    chunk_ids,
                    version_ids,
                )
                applied = result["summary"]["application_counts"].get(
                    "APPLIED", 0
                )
                review = result["summary"]["application_counts"].get(
                    "REVIEW_REQUIRED", 0
                )
                connection.execute(
                    """
                    UPDATE legal_ingestion_runs
                    SET status = 'COMPLETED',
                        chunk_count = %s,
                        operation_count = %s,
                        applied_count = %s,
                        review_count = %s,
                        summary = %s,
                        finished_at = CURRENT_TIMESTAMP
                    WHERE id = %s
                    """,
                    (
                        len(chunk_ids),
                        operation_count,
                        applied,
                        review,
                        Jsonb(result["summary"]),
                        run_id,
                    ),
                )
        return PersistResult(
            run_id=str(run_id),
            document_count=len(document_ids),
            chunk_count=len(chunk_ids),
            clause_count=len(clause_ids),
            version_count=len(version_ids),
            operation_count=operation_count,
            resolution_step_count=resolution_count,
        )

    def _upsert_documents(
        self,
        connection: psycopg.Connection,
        classifications: dict[str, dict[str, Any]],
    ) -> dict[str, str]:
        ids: dict[str, str] = {}
        for code, item in classifications.items():
            row = connection.execute(
                """
                INSERT INTO clause_documents (
                    document_code, title, corpus_type, source_path,
                    effective_from, status, metadata
                )
                VALUES (%s, %s, 'STATE_LAW', %s, %s, 'ACTIVE', %s)
                ON CONFLICT (document_code) DO UPDATE SET
                    title = EXCLUDED.title,
                    source_path = EXCLUDED.source_path,
                    effective_from = EXCLUDED.effective_from,
                    metadata = clause_documents.metadata || EXCLUDED.metadata,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
                """,
                (
                    code,
                    code,
                    self._source_path(item),
                    item.get("effective_from"),
                    Jsonb(
                        {
                            "document_kind": item["kind"],
                            "subtype": item.get("subtype"),
                            "targets": item.get(
                                "target_document_codes", []
                            ),
                            "classification_evidence": item.get(
                                "evidence", []
                            ),
                        }
                    ),
                ),
            ).fetchone()
            ids[code] = str(row["id"])
        return ids

    def _upsert_clauses(
        self,
        connection: psycopg.Connection,
        clauses: list[dict[str, Any]],
        document_ids: dict[str, str],
    ) -> dict[str, str]:
        ids: dict[str, str] = {}
        depth = {
            "THONG_TU": 0,
            "DIEU": 1,
            "KHOAN": 2,
            "DIEM": 3,
        }
        for clause in sorted(
            clauses,
            key=lambda item: (
                depth.get(item["node_type"], 9),
                item["clause_key"].count("-"),
                item["clause_key"],
            ),
        ):
            document_id = document_ids[clause["document_code"]]
            parent_id = (
                ids.get(clause["parent_key"])
                if clause.get("parent_key")
                else None
            )
            article_no, clause_no, point_no = self._key_parts(
                clause["clause_key"]
            )
            row = connection.execute(
                """
                INSERT INTO clauses (
                    clause_key, original_document_id, document_id,
                    article_no, clause_no, point_no, parent_clause_id,
                    node_type, label, title, source_line_start,
                    source_line_end, heading_path
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (clause_key) DO UPDATE SET
                    document_id = EXCLUDED.document_id,
                    article_no = EXCLUDED.article_no,
                    clause_no = EXCLUDED.clause_no,
                    point_no = EXCLUDED.point_no,
                    parent_clause_id = EXCLUDED.parent_clause_id,
                    node_type = EXCLUDED.node_type,
                    label = EXCLUDED.label,
                    title = EXCLUDED.title,
                    source_line_start = EXCLUDED.source_line_start,
                    source_line_end = EXCLUDED.source_line_end,
                    heading_path = EXCLUDED.heading_path
                RETURNING id
                """,
                (
                    clause["clause_key"],
                    document_id,
                    document_id,
                    article_no,
                    clause_no,
                    point_no,
                    parent_id,
                    clause["node_type"],
                    clause.get("label"),
                    clause["title"],
                    clause.get("source_line_start"),
                    clause.get("source_line_end"),
                    Jsonb(clause.get("heading_path", [])),
                ),
            ).fetchone()
            ids[clause["clause_key"]] = str(row["id"])
        return ids

    @staticmethod
    def _key_parts(key: str) -> tuple[str | None, str | None, str | None]:
        if "-D" not in key:
            return None, None, None
        suffix = key.split("-D", 1)[1]
        article = suffix.split("-", 1)[0]
        clause = None
        point = None
        if "-K" in suffix:
            after_clause = suffix.split("-K", 1)[1]
            clause = after_clause.split("-", 1)[0]
            if "-" in after_clause:
                point = after_clause.split("-", 1)[1]
        return article, clause, point

    def _upsert_versions(
        self,
        connection: psycopg.Connection,
        versions: list[dict[str, Any]],
        document_ids: dict[str, str],
        clause_ids: dict[str, str],
    ) -> dict[str, str]:
        ids: dict[str, str] = {}
        for version in sorted(
            versions,
            key=lambda item: (item["clause_key"], item["version_no"]),
        ):
            previous_id = (
                ids.get(version["previous_version_id"])
                if version.get("previous_version_id")
                else None
            )
            row = connection.execute(
                """
                INSERT INTO clause_versions (
                    clause_id, version_no, content, effective_from,
                    effective_to, status, change_type,
                    created_by_document_id, previous_version_id,
                    source_chunk_id, extraction_confidence, metadata
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s
                )
                ON CONFLICT (clause_id, version_no) DO UPDATE SET
                    content = EXCLUDED.content,
                    effective_from = EXCLUDED.effective_from,
                    effective_to = EXCLUDED.effective_to,
                    status = EXCLUDED.status,
                    change_type = EXCLUDED.change_type,
                    created_by_document_id =
                        EXCLUDED.created_by_document_id,
                    previous_version_id = EXCLUDED.previous_version_id,
                    source_chunk_id = EXCLUDED.source_chunk_id,
                    extraction_confidence =
                        EXCLUDED.extraction_confidence,
                    metadata = clause_versions.metadata || EXCLUDED.metadata
                RETURNING id
                """,
                (
                    clause_ids[version["clause_key"]],
                    version["version_no"],
                    version["content"],
                    version["effective_from"],
                    version.get("effective_to"),
                    version["status"],
                    self._change_type(version["change_type"]),
                    document_ids[version["created_by_document"]],
                    previous_id,
                    None,
                    1.0,
                    Jsonb(
                        {
                            "pipeline_version_id": version["version_id"],
                            "created_by_document": version[
                                "created_by_document"
                            ],
                        }
                    ),
                ),
            ).fetchone()
            ids[version["version_id"]] = str(row["id"])
        return ids

    def _sync_relations(
        self,
        connection: psycopg.Connection,
        relations: list[dict[str, Any]],
        clause_ids: dict[str, str],
        version_ids: dict[str, str],
        amendment_document_ids: list[str],
    ) -> None:
        # The source clause changes when LLM segmentation promotes an
        # amending Article's own Khoản. Remove only lineage emitted by prior
        # imports of those amendment documents, then rebuild the snapshot.
        # REFERENCES/MAPS_TO and internal-bank relations remain untouched.
        if amendment_document_ids:
            connection.execute(
                """
                DELETE FROM clause_relations relation
                USING clause_versions source_version, clauses source_clause
                WHERE relation.source_clause_version_id = source_version.id
                  AND source_version.clause_id = source_clause.id
                  AND source_clause.document_id = ANY(%s::uuid[])
                  AND relation.relation_type = ANY(%s::varchar[])
                """,
                (
                    amendment_document_ids,
                    [
                        "ADDS",
                        "SUPERSEDES",
                        "REPEAL",
                        "REPEALS",
                        "SUSPEND",
                        "SUSPENDS",
                    ],
                ),
            )
        for relation in relations:
            source_versions = connection.execute(
                """
                SELECT cv.id, cv.effective_from
                FROM clause_versions cv
                JOIN clauses c ON c.id = cv.clause_id
                WHERE c.clause_key = %s
                ORDER BY cv.version_no DESC
                LIMIT 1
                """,
                (relation["source"],),
            ).fetchone()
            if not source_versions:
                continue
            connection.execute(
                """
                INSERT INTO clause_relations (
                    source_clause_version_id, target_clause_id,
                    target_clause_version_id, relation_type,
                    effective_from
                )
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    source_versions["id"],
                    clause_ids[relation["target"]],
                    version_ids.get(relation.get("version_id")),
                    relation["type"],
                    source_versions["effective_from"],
                ),
            )

    def _upsert_chunks(
        self,
        connection: psycopg.Connection,
        source_nodes: list[dict[str, Any]],
        source_action_chunks: list[dict[str, Any]],
        classifications: dict[str, dict[str, Any]],
        document_ids: dict[str, str],
        clause_ids: dict[str, str],
    ) -> dict[str, str]:
        ids: dict[str, str] = {}
        desired_keys = [
            f"legal:{node['clause_key']}"
            for node in source_nodes
            if node["node_type"] != "THONG_TU"
        ] + [
            action["chunk_key"] for action in source_action_chunks
        ]
        connection.execute(
            """
            DELETE FROM legal_chunks
            WHERE document_id = ANY(%s::uuid[])
              AND chunk_type <> 'AMENDMENT_ACTION'
              AND NOT (chunk_key = ANY(%s::varchar[]))
            """,
            (list(document_ids.values()), desired_keys),
        )
        for clause in source_nodes:
            if clause["node_type"] == "THONG_TU":
                continue
            kind = classifications[clause["document_code"]]["kind"]
            chunk_type = {
                "AMENDMENT": "AMENDMENT_ARTICLE",
                "CONSOLIDATED": "CONSOLIDATED_SNAPSHOT",
                "ORIGINAL": "ORIGINAL_CLAUSE",
            }[kind]
            chunk_key = f"legal:{clause['clause_key']}"
            clause_id = clause_ids.get(clause["clause_key"])
            row = connection.execute(
                """
                INSERT INTO legal_chunks (
                    chunk_key, document_id, clause_id, clause_key,
                    chunk_type, content, source_line_start,
                    source_line_end, metadata
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (chunk_key) DO UPDATE SET
                    document_id = EXCLUDED.document_id,
                    clause_id = EXCLUDED.clause_id,
                    clause_key = EXCLUDED.clause_key,
                    chunk_type = EXCLUDED.chunk_type,
                    content = EXCLUDED.content,
                    source_line_start = EXCLUDED.source_line_start,
                    source_line_end = EXCLUDED.source_line_end,
                    metadata = legal_chunks.metadata || EXCLUDED.metadata,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
                """,
                (
                    chunk_key,
                    document_ids[clause["document_code"]],
                    clause_id,
                    clause["clause_key"],
                    chunk_type,
                    clause["content"],
                    clause.get("source_line_start"),
                    clause.get("source_line_end"),
                    Jsonb(
                        {
                            "node_type": clause["node_type"],
                            "heading_path": clause.get("heading_path", []),
                        }
                    ),
                ),
            ).fetchone()
            ids[clause["clause_key"]] = str(row["id"])
        for action in source_action_chunks:
            legal_unit_key = action["legal_unit_key"]
            content = "\n".join(
                value
                for value in (
                    action.get("title", ""),
                    action.get("content", ""),
                )
                if value
            )
            row = connection.execute(
                """
                INSERT INTO legal_chunks (
                    chunk_key, document_id, clause_id, clause_key,
                    chunk_type, content, source_line_start,
                    source_line_end, metadata
                )
                VALUES (%s, %s, %s, %s, 'AMENDMENT_ACTION',
                        %s, %s, %s, %s)
                ON CONFLICT (chunk_key) DO UPDATE SET
                    document_id = EXCLUDED.document_id,
                    clause_id = EXCLUDED.clause_id,
                    clause_key = EXCLUDED.clause_key,
                    chunk_type = EXCLUDED.chunk_type,
                    content = EXCLUDED.content,
                    source_line_start = EXCLUDED.source_line_start,
                    source_line_end = EXCLUDED.source_line_end,
                    metadata = EXCLUDED.metadata,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
                """,
                (
                    action["chunk_key"],
                    document_ids[action["document_code"]],
                    clause_ids[legal_unit_key],
                    legal_unit_key,
                    content,
                    action.get("source_line_start"),
                    action.get("source_line_end"),
                    Jsonb(
                        {
                            "unit_type": "ĐIỀU",
                            "article_no": action.get("article_no"),
                            "source_clause_no": action.get(
                                "source_clause_no"
                            ),
                            "source_point_no": action.get(
                                "source_point_no"
                            ),
                            "action_index": action.get("action_index"),
                            "target_document_code": action.get(
                                "target_document_code"
                            ),
                            "target_article_no": action.get(
                                "target_article_no"
                            ),
                            "target_clause_no": action.get(
                                "target_clause_no"
                            ),
                            "target_point_no": action.get(
                                "target_point_no"
                            ),
                            "shared_span_group": action.get(
                                "shared_span_group"
                            ),
                        }
                    ),
                ),
            ).fetchone()
            ids[action["chunk_key"]] = str(row["id"])
        return ids

    def _link_version_source_chunks(
        self,
        connection: psycopg.Connection,
        versions: list[dict[str, Any]],
        relations: list[dict[str, Any]],
        version_ids: dict[str, str],
        chunk_ids: dict[str, str],
    ) -> None:
        relation_sources = {
            relation["version_id"]: relation["source"]
            for relation in relations
            if relation.get("version_id")
        }
        for version in versions:
            source_key = relation_sources.get(version["version_id"])
            if source_key is None and version["clause_key"] in chunk_ids:
                source_key = version["clause_key"]
            if source_key is None or source_key not in chunk_ids:
                continue
            connection.execute(
                """
                UPDATE clause_versions
                SET source_chunk_id = %s
                WHERE id = %s
                """,
                (
                    f"legal:{source_key}",
                    version_ids[version["version_id"]],
                ),
            )

    def _persist_decisions(
        self,
        connection: psycopg.Connection,
        run_id: str,
        decisions: list[dict[str, Any]],
        applications: list[dict[str, Any]],
        chunk_ids: dict[str, str],
        version_ids: dict[str, str],
    ) -> tuple[int, int]:
        app_index = 0
        operation_count = 0
        resolution_count = 0
        for decision in decisions:
            source_key = decision["source_article_key"]
            source_chunk_id = chunk_ids[source_key]
            lookups_by_target: dict[str, list[dict[str, Any]]] = {}
            for lookup in decision["lookups"]:
                requested = (
                    lookup.get("requested_clause_key")
                    or lookup["clause_key"]
                )
                lookups_by_target.setdefault(requested, []).append(lookup)

            for action_index, operation in enumerate(
                decision["operations"], start=1
            ):
                application = applications[app_index]
                app_index += 1
                target = operation["target"]
                result_version_id = version_ids.get(
                    application.get("version_id")
                )
                row = connection.execute(
                    """
                    INSERT INTO amendment_operations (
                        run_id, source_chunk_id, source_article_key,
                        source_unit_key, action_index, operation,
                        target_document_code,
                        target_article_no, target_clause_no,
                        target_point_no, target_clause_key,
                        resolved_clause_key, resolution_level,
                        effective_from, payload, confidence,
                        needs_review, apply_status, issue,
                        result_clause_version_id
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s
                        , %s
                    )
                    RETURNING id
                    """,
                    (
                        run_id,
                        source_chunk_id,
                        source_key,
                        operation.get("source_unit_key"),
                        action_index,
                        operation["operation"],
                        target["document_code"],
                        target.get("article_no"),
                        target.get("clause_no"),
                        target.get("point_no"),
                        target["clause_key"],
                        operation.get("resolved_clause_key"),
                        operation.get("resolution_level"),
                        operation.get("effective_from"),
                        Jsonb(operation),
                        operation.get("confidence"),
                        operation.get("needs_review", False),
                        application["status"],
                        application.get("issue"),
                        result_version_id,
                    ),
                ).fetchone()
                operation_id = row["id"]
                operation_count += 1
                unique_traces: dict[
                    tuple[int, str], dict[str, Any]
                ] = {}
                for trace in lookups_by_target.get(
                    target["clause_key"], []
                ):
                    trace_key = (
                        trace.get("sequence", 0),
                        trace["clause_key"],
                    )
                    unique_traces.setdefault(trace_key, trace)
                traces = sorted(
                    unique_traces.values(),
                    key=lambda item: (
                        item.get("sequence", 0),
                        item["clause_key"],
                    ),
                )
                for trace in traces:
                    current_version_id = version_ids.get(
                        trace.get("current_version_id")
                    )
                    connection.execute(
                        """
                        INSERT INTO amendment_resolution_steps (
                            operation_id, sequence, candidate_clause_key,
                            legal_level, found, selected,
                            current_clause_version_id, current_status
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            operation_id,
                            trace.get("sequence", 0),
                            trace["clause_key"],
                            trace.get("level"),
                            trace["found"],
                            trace.get("selected", False),
                            current_version_id,
                            trace.get("current_status"),
                        ),
                    )
                    resolution_count += 1
        if app_index != len(applications):
            raise RuntimeError(
                "Decision/application order mismatch: "
                f"{app_index} != {len(applications)}"
            )
        return operation_count, resolution_count

    def counts(self) -> dict[str, int]:
        tables = (
            "clause_documents",
            "legal_chunks",
            "clauses",
            "clause_versions",
            "clause_relations",
            "amendment_operations",
            "amendment_resolution_steps",
        )
        with self.connect() as connection:
            return {
                table: connection.execute(
                    f"SELECT count(*) AS count FROM {table}"
                ).fetchone()["count"]
                for table in tables
            }
