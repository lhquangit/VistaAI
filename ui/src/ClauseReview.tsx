import { useEffect, useMemo, useState } from "react";

type NodeType = "THONG_TU" | "DIEU" | "KHOAN" | "DIEM";
type VersionStatus =
  | "ACTIVE"
  | "PENDING"
  | "SUPERSEDED"
  | "REPEALED"
  | "SUSPENDED";

interface LegalNode {
  clause_key: string;
  document_code: string;
  node_type: NodeType;
  label: string | null;
  title: string;
  content: string;
  parent_key: string | null;
  heading_path: string[];
  source_line_start: number;
  source_line_end: number;
}

interface ClauseVersion {
  version_id: string;
  clause_key: string;
  version_no: number;
  content: string;
  effective_from: string;
  effective_to: string | null;
  status: VersionStatus;
  change_type: string;
  created_by_document: string;
  previous_version_id: string | null;
}

interface Relation {
  type: string;
  source: string;
  target: string;
  version_id: string;
}

interface VersionStore {
  clauses: LegalNode[];
  versions: ClauseVersion[];
  relations: Relation[];
}

interface Application {
  operation: {
    operation: string;
    source_article_key: string;
    target: { clause_key: string };
    instruction: string;
  };
  status: "APPLIED" | "NO_CHANGE" | "REVIEW_REQUIRED";
  version_id: string | null;
  issue: string | null;
}

interface Summary {
  file_count: number;
  operation_count: number;
  amendment_action_chunk_count: number;
  amendment_fallback_article_chunk_count: number;
  application_counts: Record<string, number>;
  stored_version_count: number;
}

interface ActionChunk {
  chunk_key: string;
  legal_unit_key: string;
  document_code: string;
  article_no: string;
  source_clause_no: string | null;
  source_point_no: string | null;
  action_index: number;
  title: string;
  content: string;
  source_line_start: number;
  source_line_end: number;
  target_document_code: string | null;
  target_article_no: string | null;
  target_clause_no: string | null;
  target_point_no: string | null;
}

interface ContentRewriteTrace {
  source_chunk_key: string;
  source_unit_key: string | null;
  requested_unit_key: string;
  resolved_unit_key: string | null;
  operation: string;
  instruction: string;
  amendment_content: string | null;
  status: "SKIPPED" | "REWRITTEN" | "REVIEW_REQUIRED";
  original_version_id?: string;
  original_content?: string;
  full_new_content?: string;
  reason?: string;
}

interface ReviewData {
  store: VersionStore;
  applications: Application[];
  summary: Summary;
  sourceIndex: Record<string, string>;
  contentRewrites: ContentRewriteTrace[];
  actionChunks: ActionChunk[];
}

type Scope = "changed" | "all" | "review";

const statusLabel: Record<VersionStatus, string> = {
  ACTIVE: "Đang hiệu lực",
  PENDING: "Chưa hiệu lực",
  SUPERSEDED: "Đã thay thế",
  REPEALED: "Bãi bỏ",
  SUSPENDED: "Đình chỉ",
};

function displayedStatus(version: ClauseVersion): VersionStatus {
  if (version.status !== "ACTIVE") return version.status;
  const now = new Date();
  const today = [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0"),
  ].join("-");
  return version.effective_from > today ? "PENDING" : "ACTIVE";
}

function sourceHref(key: string) {
  return `#review/${encodeURIComponent(key)}`;
}

function truncate(value: string, max = 145) {
  const compact = value.replace(/\s+/g, " ").trim();
  return compact.length > max ? `${compact.slice(0, max)}…` : compact;
}

function splitChange(before: string, after: string) {
  const left = before.split(/(\s+)/);
  const right = after.split(/(\s+)/);
  let prefix = 0;
  while (
    prefix < left.length &&
    prefix < right.length &&
    left[prefix] === right[prefix]
  ) {
    prefix += 1;
  }
  let suffix = 0;
  while (
    suffix < left.length - prefix &&
    suffix < right.length - prefix &&
    left[left.length - 1 - suffix] === right[right.length - 1 - suffix]
  ) {
    suffix += 1;
  }
  return {
    commonBefore: left.slice(0, prefix).join(""),
    removed: left.slice(prefix, left.length - suffix).join(""),
    added: right.slice(prefix, right.length - suffix).join(""),
    commonAfter: suffix ? left.slice(left.length - suffix).join("") : "",
  };
}

function ChangeText({
  before,
  after,
  mode,
}: {
  before: string;
  after: string;
  mode: "before" | "after";
}) {
  const parts = splitChange(before, after);
  return (
    <div className="diff-copy">
      {parts.commonBefore}
      {mode === "before" && parts.removed && <mark className="removed">{parts.removed}</mark>}
      {mode === "after" && parts.added && <mark className="added">{parts.added}</mark>}
      {parts.commonAfter}
    </div>
  );
}

function KeyLink({
  value,
  onSelect,
  className = "",
}: {
  value: string;
  onSelect: (key: string) => void;
  className?: string;
}) {
  return (
    <a
      className={`key-link ${className}`}
      href={sourceHref(value)}
      onClick={(event) => {
        event.preventDefault();
        onSelect(value);
      }}
    >
      {value}
    </a>
  );
}

export function ClauseReview({
  clauseKey,
  onSelect,
}: {
  clauseKey: string;
  onSelect: (key: string) => void;
}) {
  const [data, setData] = useState<ReviewData | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [documentFilter, setDocumentFilter] = useState("ALL");
  const [scope, setScope] = useState<Scope>("changed");
  const [sourceOpen, setSourceOpen] = useState(false);
  const [sourceText, setSourceText] = useState("");

  useEffect(() => {
    Promise.all([
      fetch("/legal-pipeline/version-store.json").then((response) => response.json()),
      fetch("/legal-pipeline/applications.json").then((response) => response.json()),
      fetch("/legal-pipeline/summary.json").then((response) => response.json()),
      fetch("/legal-pipeline/source-index.json").then((response) => response.json()),
      fetch("/legal-pipeline/content-rewrite-trace.json").then((response) => response.json()),
      fetch("/legal-pipeline/action-chunks.json").then((response) => response.json()),
    ])
      .then(([store, applications, summary, sourceIndex, contentRewrites, actionChunks]) => {
        setData({
          store,
          applications,
          summary,
          sourceIndex,
          contentRewrites,
          actionChunks,
        });
      })
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : String(reason));
      });
  }, []);

  const derived = useMemo(() => {
    if (!data) return null;
    const versionsByKey = new Map<string, ClauseVersion[]>();
    for (const version of data.store.versions) {
      const list = versionsByKey.get(version.clause_key) ?? [];
      list.push(version);
      versionsByKey.set(version.clause_key, list);
    }
    for (const versions of versionsByKey.values()) {
      versions.sort((a, b) => a.version_no - b.version_no);
    }
    const relationsByTarget = new Map<string, Relation[]>();
    const relationsByVersion = new Map<string, Relation[]>();
    for (const relation of data.store.relations) {
      relationsByTarget.set(relation.target, [
        ...(relationsByTarget.get(relation.target) ?? []),
        relation,
      ]);
      relationsByVersion.set(relation.version_id, [
        ...(relationsByVersion.get(relation.version_id) ?? []),
        relation,
      ]);
    }
    const reviewByTarget = new Map<string, Application[]>();
    for (const application of data.applications) {
      if (application.status !== "REVIEW_REQUIRED") continue;
      const target = application.operation.target.clause_key;
      reviewByTarget.set(target, [
        ...(reviewByTarget.get(target) ?? []),
        application,
      ]);
    }
    const rewritesByResolvedUnit = new Map<string, ContentRewriteTrace[]>();
    for (const rewrite of data.contentRewrites) {
      if (!rewrite.resolved_unit_key) continue;
      rewritesByResolvedUnit.set(rewrite.resolved_unit_key, [
        ...(rewritesByResolvedUnit.get(rewrite.resolved_unit_key) ?? []),
        rewrite,
      ]);
    }
    const chunksByLegalUnit = new Map<string, ActionChunk[]>();
    for (const chunk of data.actionChunks) {
      chunksByLegalUnit.set(chunk.legal_unit_key, [
        ...(chunksByLegalUnit.get(chunk.legal_unit_key) ?? []),
        chunk,
      ]);
    }
    const nodes = data.store.clauses;
    return {
      nodes,
      nodeByKey: new Map(data.store.clauses.map((node) => [node.clause_key, node])),
      versionsByKey,
      relationsByTarget,
      relationsByVersion,
      reviewByTarget,
      rewritesByResolvedUnit,
      chunksByLegalUnit,
    };
  }, [data]);

  const rows = useMemo(() => {
    if (!derived) return [];
    const normalized = query.trim().toLocaleLowerCase("vi");
    return derived.nodes.filter((node) => {
      const versions = derived.versionsByKey.get(node.clause_key) ?? [];
      const changed =
        versions.length > 1 ||
        versions.some(
          (version) =>
            version.created_by_document !== node.document_code ||
            version.status === "REPEALED" ||
            version.status === "SUSPENDED",
        );
      const hasReview = derived.reviewByTarget.has(node.clause_key);
      if (scope === "changed" && !changed) return false;
      if (scope === "review" && !hasReview) return false;
      if (documentFilter !== "ALL" && node.document_code !== documentFilter) return false;
      if (
        normalized &&
        !`${node.clause_key} ${node.title} ${node.content}`
          .toLocaleLowerCase("vi")
          .includes(normalized)
      ) {
        return false;
      }
      return true;
    });
  }, [derived, documentFilter, query, scope]);

  const selectedNode = derived?.nodeByKey.get(clauseKey) ?? null;
  const selectedVersions = derived?.versionsByKey.get(clauseKey) ?? [];
  const selectedReviews = derived?.reviewByTarget.get(clauseKey) ?? [];
  const selectedRewrites =
    derived?.rewritesByResolvedUnit.get(clauseKey) ?? [];
  const selectedActionChunks =
    derived?.chunksByLegalUnit.get(clauseKey) ?? [];
  const documents = useMemo(
    () =>
      derived
        ? Array.from(new Set(derived.nodes.map((node) => node.document_code))).sort()
        : [],
    [derived],
  );

  useEffect(() => {
    setSourceOpen(false);
    setSourceText("");
    requestAnimationFrame(() => {
      document.getElementById(`clause-${clauseKey}`)?.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });
    });
  }, [clauseKey]);

  const openSource = async (node: LegalNode) => {
    if (!data) return;
    const sourcePath = data.sourceIndex[node.document_code];
    if (!sourcePath) {
      setSourceText("Không tìm thấy file nguồn cho văn bản này.");
      setSourceOpen(true);
      return;
    }
    const text = await fetch(sourcePath).then((response) => response.text());
    setSourceText(text);
    setSourceOpen(true);
  };

  if (error) {
    return <div className="alert">Không tải được legal pipeline data: {error}</div>;
  }
  if (!data || !derived) {
    return <div className="review-loading">Đang tải phiên bản và dấu vết sửa đổi…</div>;
  }

  const sourceLines = sourceText.split("\n");
  const lineStart = Math.max(1, selectedNode?.source_line_start ?? 1);
  const lineEnd = Math.max(lineStart, selectedNode?.source_line_end ?? lineStart);
  const excerptStart = Math.max(1, lineStart - 4);
  const excerptEnd = Math.min(sourceLines.length, lineEnd + 4);

  return (
    <div className="review-page">
      <section className="review-stats">
        <div><span>Văn bản</span><strong>{data.summary.file_count}</strong></div>
        <div><span>Thao tác</span><strong>{data.summary.operation_count}</strong></div>
        <div><span>Chunk thao tác</span><strong>{data.summary.amendment_action_chunk_count}</strong></div>
        <div><span>Dự phòng cấp Điều</span><strong className="warn">{data.summary.amendment_fallback_article_chunk_count}</strong></div>
        <div><span>Đã áp dụng</span><strong className="ok">{data.summary.application_counts.APPLIED ?? 0}</strong></div>
        <div><span>Cần rà soát</span><strong className="warn">{data.summary.application_counts.REVIEW_REQUIRED ?? 0}</strong></div>
        <div><span>Phiên bản</span><strong>{data.summary.stored_version_count}</strong></div>
      </section>

      <section className="review-toolbar card">
        <div className="review-search">
          <span>⌕</span>
          <input
            value={query}
            onChange={(event) => {
              const nextQuery = event.target.value;
              setQuery(nextQuery);
              if (nextQuery.trim()) setScope("all");
            }}
            placeholder="Tìm toàn bộ Thông tư, Điều, Khoản, Điểm…"
          />
        </div>
        <select value={documentFilter} onChange={(event) => setDocumentFilter(event.target.value)}>
          <option value="ALL">Tất cả văn bản</option>
          {documents.map((document) => <option key={document}>{document}</option>)}
        </select>
        <div className="seg">
          <button className={scope === "changed" ? "on" : ""} onClick={() => setScope("changed")}>Có thay đổi</button>
          <button className={scope === "all" ? "on" : ""} onClick={() => setScope("all")}>Tất cả</button>
          <button className={scope === "review" ? "on" : ""} onClick={() => setScope("review")}>Cần rà soát</button>
        </div>
        <span className="result-count">{rows.length} đơn vị</span>
      </section>

      {Array.from(derived.reviewByTarget.entries()).some(
        ([key]) => !derived.nodeByKey.has(key),
      ) && (
        <section className="review-queue">
          <div className="review-queue-title">⚠ Đích chưa xác định</div>
          {Array.from(derived.reviewByTarget.entries())
            .filter(([key]) => !derived.nodeByKey.has(key))
            .map(([key, applications]) => (
              <button key={key} onClick={() => onSelect(key)}>
                <code>{key}</code>
                <span>{applications[0].issue}</span>
              </button>
            ))}
        </section>
      )}

      <div className="review-layout">
        <section className="review-table card">
          <div className="review-table-head">
            <span>Mã đơn vị / vị trí</span>
            <span>Hiệu lực</span>
            <span>Phiên bản</span>
            <span>Văn bản sửa đổi</span>
          </div>
          <div className="review-table-body">
            {rows.map((node) => {
              const versions = derived.versionsByKey.get(node.clause_key) ?? [];
              const latest = versions[versions.length - 1];
              const latestStatus = latest ? displayedStatus(latest) : null;
              const sources = Array.from(
                new Set(
                  (derived.relationsByTarget.get(node.clause_key) ?? []).map(
                    (relation) => relation.source,
                  ),
                ),
              );
              const isSelected = node.clause_key === clauseKey;
              return (
                <div
                  id={`clause-${node.clause_key}`}
                  key={node.clause_key}
                  className={`review-row ${isSelected ? "selected" : ""}`}
                  onClick={() => onSelect(node.clause_key)}
                >
                  <div className="review-key-cell">
                    <KeyLink value={node.clause_key} onSelect={onSelect} />
                    <span>{node.heading_path.slice(1).join(" › ")}</span>
                    <small>{truncate(latest?.content || node.content || node.title)}</small>
                  </div>
                  <div>
                    {latestStatus && (
                      <span className={`pill ${latestStatus}`}>
                        {statusLabel[latestStatus]}
                      </span>
                    )}
                  </div>
                  <div className="version-stack">
                    {versions.map((version) => (
                      <span key={version.version_id} className={version.status === "ACTIVE" ? "current" : ""}>
                        v{version.version_no}
                      </span>
                    ))}
                  </div>
                  <div className="amend-links">
                    {sources.length ? sources.map((source) => (
                      <KeyLink key={source} value={source} onSelect={onSelect} />
                    )) : <span className="original-label">Bản gốc</span>}
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        <aside className="review-detail card">
          {selectedNode ? (
            <>
              <div className="detail-kicker">{selectedNode.node_type}</div>
              <div className="detail-title-row">
                <h3>{selectedNode.title}</h3>
                <button className="copy-link" onClick={() => navigator.clipboard.writeText(window.location.href)}>Sao chép link</button>
              </div>
              <KeyLink value={selectedNode.clause_key} onSelect={onSelect} className="detail-key" />
              <div className="detail-path">{selectedNode.heading_path.join(" › ")}</div>
              {selectedNode.source_line_start > 0 && (
                <button className="source-button" onClick={() => openSource(selectedNode)}>
                  Mở nguồn · dòng {selectedNode.source_line_start}–{selectedNode.source_line_end}
                </button>
              )}

              {selectedReviews.map((application, index) => (
                <div className="detail-review" key={`${application.issue}-${index}`}>
                  <b>Chờ rà soát · {application.operation.operation}</b>
                  <span>{application.issue}</span>
                  <p>{application.operation.instruction}</p>
                </div>
              ))}

              {selectedActionChunks.length > 0 && (
                <>
                  <div className="detail-section-title">
                    Chunk thao tác của Điều này
                  </div>
                  {selectedActionChunks.map((chunk) => (
                    <article className="version-card" key={chunk.chunk_key}>
                      <div className="version-card-head">
                        <div>
                          <strong>#{chunk.action_index}</strong>
                          <code>{chunk.chunk_key}</code>
                        </div>
                        <span>
                          dòng {chunk.source_line_start}–{chunk.source_line_end}
                        </span>
                      </div>
                      <div className="version-meta">
                        <span>
                          Nguồn: Điều {chunk.article_no}
                          {chunk.source_clause_no
                            ? ` › Khoản ${chunk.source_clause_no}`
                            : ""}
                          {chunk.source_point_no
                            ? ` › Điểm ${chunk.source_point_no}`
                            : ""}
                        </span>
                        <span>
                          Đích: {chunk.target_document_code ?? "—"}
                          {chunk.target_article_no
                            ? ` › Điều ${chunk.target_article_no}`
                            : ""}
                          {chunk.target_clause_no
                            ? ` › Khoản ${chunk.target_clause_no}`
                            : ""}
                          {chunk.target_point_no
                            ? ` › Điểm ${chunk.target_point_no}`
                            : ""}
                        </span>
                      </div>
                      <b>{chunk.title}</b>
                      {chunk.content && (
                        <div className="version-content">{chunk.content}</div>
                      )}
                    </article>
                  ))}
                </>
              )}

              {selectedRewrites.length > 0 && (
                <>
                  <div className="detail-section-title">
                    Dấu vết tạo nội dung phiên bản
                  </div>
                  {selectedRewrites.map((rewrite, index) => (
                    <article
                      className="version-card"
                      key={`${rewrite.source_chunk_key}-${index}`}
                    >
                      <div className="version-card-head">
                        <div>
                          <strong>{rewrite.status}</strong>
                          <span>{rewrite.operation}</span>
                        </div>
                        <code>{rewrite.source_chunk_key}</code>
                      </div>
                      <div className="version-meta">
                        <span>Vị trí yêu cầu: {rewrite.requested_unit_key}</span>
                        <span>Đơn vị được tạo phiên bản: {rewrite.resolved_unit_key}</span>
                      </div>
                      <p>{rewrite.instruction}</p>
                      {rewrite.original_content && rewrite.full_new_content ? (
                        <div className="diff-grid">
                          <div>
                            <label>PHIÊN BẢN HIỆN HÀNH</label>
                            <ChangeText
                              before={rewrite.original_content}
                              after={rewrite.full_new_content}
                              mode="before"
                            />
                          </div>
                          <div>
                            <label>TOÀN BỘ NỘI DUNG MỚI</label>
                            <ChangeText
                              before={rewrite.original_content}
                              after={rewrite.full_new_content}
                              mode="after"
                            />
                          </div>
                        </div>
                      ) : (
                        rewrite.reason && (
                          <div className="detail-review">
                            <span>{rewrite.reason}</span>
                          </div>
                        )
                      )}
                    </article>
                  ))}
                </>
              )}

              <div className="detail-section-title">Lịch sử phiên bản</div>
              <div className="version-timeline">
                {selectedVersions.map((version, index) => {
                  const previous = index > 0 ? selectedVersions[index - 1] : null;
                  const versionStatus = displayedStatus(version);
                  const relations = derived.relationsByVersion.get(version.version_id) ?? [];
                  const sources = Array.from(new Set(relations.map((relation) => relation.source)));
                  return (
                    <article className="version-card" key={version.version_id}>
                      <div className="version-card-head">
                        <div>
                          <strong>v{version.version_no}</strong>
                          <span className={`pill ${versionStatus}`}>
                            {statusLabel[versionStatus]}
                          </span>
                        </div>
                        <time>{version.effective_from} → {version.effective_to ?? "nay"}</time>
                      </div>
                      <div className="version-meta">
                        <span>{version.change_type}</span>
                        <span>do <b>{version.created_by_document}</b></span>
                      </div>
                      {sources.length > 0 && (
                        <div className="version-source">
                          Điều sửa đổi:
                          {sources.map((source) => <KeyLink key={source} value={source} onSelect={onSelect} />)}
                        </div>
                      )}
                      {previous ? (
                        <div className="diff-grid">
                          <div>
                            <label>TRƯỚC · v{previous.version_no}</label>
                            <ChangeText before={previous.content} after={version.content} mode="before" />
                          </div>
                          <div>
                            <label>SAU · v{version.version_no}</label>
                            <ChangeText before={previous.content} after={version.content} mode="after" />
                          </div>
                        </div>
                      ) : (
                <div className="version-content">{version.content || "Đơn vị cấu trúc — không có nội dung trực tiếp."}</div>
                      )}
                    </article>
                  );
                })}
              </div>

              {sourceOpen && (
                <div className="source-viewer">
                  <div className="source-viewer-head">
                    <div>
                      <b>Nguồn Markdown</b>
                      <span>dòng {lineStart}–{lineEnd}</span>
                    </div>
                    <button onClick={() => setSourceOpen(false)}>×</button>
                  </div>
                  <pre>
                    {sourceLines.slice(excerptStart - 1, excerptEnd).map((line, index) => {
                      const lineNo = excerptStart + index;
                      return (
                        <span key={lineNo} className={lineNo >= lineStart && lineNo <= lineEnd ? "focus-line" : ""}>
                          <i>{lineNo}</i>{line || " "}{`\n`}
                        </span>
                      );
                    })}
                  </pre>
                </div>
              )}
            </>
          ) : (
            <div className="missing-detail">
              <span>⚠</span>
              <h3>Mã đơn vị chưa xác định</h3>
              <code>{clauseKey}</code>
              {selectedReviews.map((application, index) => (
                <div className="detail-review" key={`${application.issue}-${index}`}>
                  <b>{application.operation.operation}</b>
                  <span>{application.issue}</span>
                  <p>{application.operation.instruction}</p>
                  <div>
                    Nguồn xử lý: <code>{application.operation.source_article_key}</code>
                  </div>
                </div>
              ))}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
