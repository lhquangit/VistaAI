import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape, {
  type Core,
  type ElementDefinition,
  type NodeSingular,
} from "cytoscape";

type NodeType = "THONG_TU" | "DIEU" | "KHOAN" | "DIEM";
type DocumentKind = "ORIGINAL" | "AMENDMENT" | "CONSOLIDATED";

interface LegalNode {
  clause_key: string;
  document_code: string;
  node_type: NodeType;
  label: string | null;
  title: string;
  content: string;
  parent_key: string | null;
  heading_path: string[];
}

interface LegalVersion {
  version_id: string;
  clause_key: string;
  version_no: number;
  content: string;
  effective_from: string;
  effective_to: string | null;
  status: string;
  change_type: string;
  created_by_document: string;
}

interface LegalRelation {
  type: "SUPERSEDES" | "ADDS" | "REPEAL" | "SUSPEND";
  source: string;
  target: string;
  version_id: string;
}

interface VersionStore {
  clauses: LegalNode[];
  versions: LegalVersion[];
  relations: LegalRelation[];
}

interface Classification {
  document_code: string;
  document_title: string | null;
  kind: DocumentKind;
  target_document_codes: string[];
  effective_from: string | null;
}

interface GraphPayload {
  store: VersionStore;
  classifications: Classification[];
}

interface VisibleEdge {
  id: string;
  source: string;
  target: string;
  relation: string;
}

const DEPTH: Record<NodeType, number> = {
  THONG_TU: 0,
  DIEU: 1,
  KHOAN: 2,
  DIEM: 3,
};

const LEVEL_LABEL: Record<NodeType, string> = {
  THONG_TU: "Thông tư",
  DIEU: "Điều",
  KHOAN: "Khoản",
  DIEM: "Điểm",
};

const CHANGE_LABEL: Record<string, string> = {
  MODIFIES: "Sửa đổi / bổ sung",
  SUPERSEDES: "Tạo phiên bản mới",
  ADDS: "Bổ sung",
  REPEAL: "Bãi bỏ",
  SUSPEND: "Đình chỉ",
};

const CHANGE_COLOR: Record<string, string> = {
  MODIFIES: "#fbbf24",
  SUPERSEDES: "#fb923c",
  ADDS: "#34d399",
  REPEAL: "#f87171",
  SUSPEND: "#c084fc",
};

function documentPalette(codes: string[]) {
  const palette = new Map<string, string>();
  codes.forEach((code, index) => {
    const hue = Math.round((index * 137.508 + 202) % 360);
    palette.set(code, `hsl(${hue}, 72%, 58%)`);
  });
  return palette;
}

function nodeLabel(node: LegalNode) {
  if (node.node_type === "THONG_TU") return node.document_code;
  if (node.node_type === "DIEU") return `Đ${node.label ?? ""}`;
  if (node.node_type === "KHOAN") return `K${node.label ?? ""}`;
  return `${node.label ?? ""}`;
}

function truncate(value: string, max = 240) {
  const compact = value.replace(/\s+/g, " ").trim();
  return compact.length > max ? `${compact.slice(0, max)}…` : compact;
}

export function Graph({
  onSelect,
}: {
  onSelect?: (key: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const [payload, setPayload] = useState<GraphPayload | null>(null);
  const [error, setError] = useState("");
  const [documentFilter, setDocumentFilter] = useState("ALL");
  const [maxDepth, setMaxDepth] = useState(1);
  const [showStructure, setShowStructure] = useState(true);
  const [showChanges, setShowChanges] = useState(true);
  const [detailKey, setDetailKey] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    Promise.all([
      fetch("/legal-pipeline/version-store.json").then((response) =>
        response.json(),
      ),
      fetch("/legal-pipeline/classifications.json").then((response) =>
        response.json(),
      ),
    ])
      .then(([store, classifications]) => {
        setPayload({ store, classifications });
      })
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : String(reason));
      });
  }, []);

  const model = useMemo(() => {
    if (!payload) return null;
    const nodesByKey = new Map(
      payload.store.clauses.map((node) => [node.clause_key, node]),
    );
    const classificationsByCode = new Map(
      payload.classifications.map((item) => [item.document_code, item]),
    );
    const documents = payload.store.clauses
      .filter((node) => node.node_type === "THONG_TU")
      .sort((left, right) =>
        left.document_code.localeCompare(right.document_code),
      );
    const colors = documentPalette(
      documents.map((node) => node.document_code),
    );
    const versionsByKey = new Map<string, LegalVersion[]>();
    for (const version of payload.store.versions) {
      versionsByKey.set(version.clause_key, [
        ...(versionsByKey.get(version.clause_key) ?? []),
        version,
      ]);
    }
    for (const versions of versionsByKey.values()) {
      versions.sort((left, right) => left.version_no - right.version_no);
    }

    const connectedDocuments = new Set<string>();
    if (documentFilter !== "ALL") {
      connectedDocuments.add(documentFilter);
      for (const classification of payload.classifications) {
        if (classification.document_code === documentFilter) {
          classification.target_document_codes.forEach((code) =>
            connectedDocuments.add(code),
          );
        }
        if (classification.target_document_codes.includes(documentFilter)) {
          connectedDocuments.add(classification.document_code);
        }
      }
    }

    const visibleKeys = new Set<string>();
    const addWithAncestors = (key: string) => {
      let current = nodesByKey.get(key);
      while (current) {
        visibleKeys.add(current.clause_key);
        current = current.parent_key
          ? nodesByKey.get(current.parent_key)
          : undefined;
      }
    };

    for (const node of payload.store.clauses) {
      if (documentFilter === "ALL") {
        if (DEPTH[node.node_type] <= maxDepth) {
          visibleKeys.add(node.clause_key);
        }
        continue;
      }
      if (
        node.document_code === documentFilter &&
        DEPTH[node.node_type] <= maxDepth
      ) {
        visibleKeys.add(node.clause_key);
      } else if (
        node.node_type === "THONG_TU" &&
        connectedDocuments.has(node.document_code)
      ) {
        visibleKeys.add(node.clause_key);
      }
    }

    if (showChanges && documentFilter !== "ALL") {
      for (const relation of payload.store.relations) {
        const source = nodesByKey.get(relation.source);
        const target = nodesByKey.get(relation.target);
        if (
          source?.document_code === documentFilter ||
          target?.document_code === documentFilter
        ) {
          const relationDepth = Math.max(
            source ? DEPTH[source.node_type] : 0,
            target ? DEPTH[target.node_type] : 0,
          );
          if (relationDepth <= maxDepth) {
            if (source) addWithAncestors(source.clause_key);
            if (target) addWithAncestors(target.clause_key);
          }
        }
      }
    }

    const visibleNodes = payload.store.clauses.filter((node) =>
      visibleKeys.has(node.clause_key),
    );
    const edges: VisibleEdge[] = [];
    if (showStructure) {
      for (const node of visibleNodes) {
        if (node.parent_key && visibleKeys.has(node.parent_key)) {
          edges.push({
            id: `contains:${node.parent_key}:${node.clause_key}`,
            source: node.parent_key,
            target: node.clause_key,
            relation: "CONTAINS",
          });
        }
      }
    }
    if (showChanges) {
      for (const classification of payload.classifications) {
        if (
          classification.kind !== "AMENDMENT" ||
          !visibleKeys.has(classification.document_code)
        ) {
          continue;
        }
        for (const target of classification.target_document_codes) {
          if (!visibleKeys.has(target)) continue;
          edges.push({
            id: `modifies:${classification.document_code}:${target}`,
            source: classification.document_code,
            target,
            relation: "MODIFIES",
          });
        }
      }
      payload.store.relations.forEach((relation, index) => {
        if (
          visibleKeys.has(relation.source) &&
          visibleKeys.has(relation.target)
        ) {
          edges.push({
            id: `change:${index}:${relation.source}:${relation.target}`,
            source: relation.source,
            target: relation.target,
            relation: relation.type,
          });
        }
      });
    }

    const elements: ElementDefinition[] = [
      ...visibleNodes.map((node) => {
        const versions = versionsByKey.get(node.clause_key) ?? [];
        const latest = versions[versions.length - 1];
        const classification = classificationsByCode.get(node.document_code);
        return {
          data: {
            id: node.clause_key,
            label: nodeLabel(node),
            level: node.node_type,
            document: node.document_code,
            color: colors.get(node.document_code) ?? "#64748b",
            status: latest?.status ?? "",
            docKind: classification?.kind ?? "",
          },
        };
      }),
      ...edges.map((edge) => ({
        data: {
          id: edge.id,
          source: edge.source,
          target: edge.target,
          relation: edge.relation,
          label:
            edge.relation === "CONTAINS"
              ? ""
              : CHANGE_LABEL[edge.relation] ?? edge.relation,
        },
      })),
    ];

    return {
      nodesByKey,
      classificationsByCode,
      documents,
      colors,
      versionsByKey,
      visibleNodes,
      visibleKeys,
      edges,
      elements,
    };
  }, [
    payload,
    documentFilter,
    maxDepth,
    showStructure,
    showChanges,
  ]);

  useEffect(() => {
    if (!model || !containerRef.current) return;
    cyRef.current?.destroy();
    const cy = cytoscape({
      container: containerRef.current,
      elements: model.elements,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            "background-opacity": (node: NodeSingular) =>
              node.data("level") === "THONG_TU"
                ? 1
                : node.data("level") === "DIEU"
                  ? 0.88
                  : node.data("level") === "KHOAN"
                    ? 0.72
                    : 0.56,
            label: "data(label)",
            color: "#e5e7eb",
            "font-size": (node: NodeSingular) =>
              node.data("level") === "THONG_TU" ? 11 : 8,
            "font-weight": 700,
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-outline-color": "#08080c",
            "text-outline-width": 2,
            width: (node: NodeSingular) =>
              node.data("level") === "THONG_TU"
                ? 56
                : node.data("level") === "DIEU"
                  ? 34
                  : node.data("level") === "KHOAN"
                    ? 25
                    : 18,
            height: (node: NodeSingular) =>
              node.data("level") === "THONG_TU"
                ? 42
                : node.data("level") === "DIEU"
                  ? 34
                  : node.data("level") === "KHOAN"
                    ? 25
                    : 18,
            shape: (node: NodeSingular) =>
              node.data("level") === "THONG_TU"
                ? "round-rectangle"
                : node.data("level") === "DIEU"
                  ? "ellipse"
                  : node.data("level") === "KHOAN"
                    ? "round-rectangle"
                    : "diamond",
            "underlay-color": "data(color)",
            "underlay-opacity": 0.13,
            "underlay-padding": 6,
          },
        },
        {
          selector: 'node[docKind = "AMENDMENT"][level = "THONG_TU"]',
          style: {
            "border-color": "#fbbf24",
            "border-width": 3,
            "border-style": "double",
          },
        },
        {
          selector: 'node[status = "REPEALED"]',
          style: {
            "border-color": "#f87171",
            "border-width": 2,
            "background-opacity": 0.35,
          },
        },
        {
          selector: "node:selected",
          style: {
            "border-color": "#ffffff",
            "border-width": 3,
            "underlay-opacity": 0.34,
            "underlay-padding": 12,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.1,
            "line-color": "#334155",
            "line-opacity": 0.52,
            "target-arrow-color": "#334155",
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.65,
            "curve-style": "bezier",
            label: "data(label)",
            color: "#cbd5e1",
            "font-size": 7,
            "font-weight": 600,
            "min-zoomed-font-size": 11,
            "text-outline-color": "#08080c",
            "text-outline-width": 2,
            "text-rotation": "autorotate",
          },
        },
        {
          selector: 'edge[relation = "MODIFIES"]',
          style: {
            width: 4,
            "line-color": CHANGE_COLOR.MODIFIES,
            "target-arrow-color": CHANGE_COLOR.MODIFIES,
            "line-style": "dashed",
            "line-opacity": 0.95,
          },
        },
        ...["SUPERSEDES", "ADDS", "REPEAL", "SUSPEND"].map(
          (relation) => ({
            selector: `edge[relation = "${relation}"]`,
            style: {
              width: 2.5,
              "line-color": CHANGE_COLOR[relation],
              "target-arrow-color": CHANGE_COLOR[relation],
              "line-opacity": 0.88,
            },
          }),
        ),
      ],
      layout: {
        name: "cose",
        idealEdgeLength: 72,
        nodeRepulsion: 7200,
        edgeElasticity: 120,
        nestingFactor: 1.15,
        gravity: 0.22,
        numIter: model.visibleNodes.length > 400 ? 280 : 520,
        initialTemp: 120,
        coolingFactor: 0.96,
        minTemp: 1,
        randomize: true,
        componentSpacing: 90,
        padding: 42,
        animate: false,
      },
    });
    cy.on("tap", "node", (event) => {
      setDetailKey(event.target.id());
    });
    cy.on("tap", (event) => {
      if (event.target === cy) setDetailKey(null);
    });
    cyRef.current = cy;
    return () => {
      cy.destroy();
      if (cyRef.current === cy) cyRef.current = null;
    };
  }, [model]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.nodes().unselect();
    if (!detailKey || !model?.visibleKeys.has(detailKey)) return;
    const selected = cy.$id(detailKey);
    if (selected.empty()) return;
    selected.select();
    cy.animate(
      {
        center: { eles: selected },
        zoom: Math.max(cy.zoom(), 1.15),
      },
      { duration: 220 },
    );
  }, [detailKey, model]);

  const detail = detailKey && model
    ? model.nodesByKey.get(detailKey) ?? null
    : null;
  const detailVersions = detail && model
    ? model.versionsByKey.get(detail.clause_key) ?? []
    : [];
  const detailLatest = detailVersions[detailVersions.length - 1];
  const detailClassification = detail && model
    ? model.classificationsByCode.get(detail.document_code)
    : undefined;
  const detailChanges = detail && payload
    ? payload.store.relations.filter(
        (relation) =>
          relation.source === detail.clause_key ||
          relation.target === detail.clause_key,
      )
    : [];

  const findNode = () => {
    if (!model) return;
    const normalized = query.trim().toLocaleLowerCase("vi");
    if (!normalized) return;
    const match = Array.from(model.nodesByKey.values()).find((node) =>
      `${node.clause_key} ${node.title} ${node.heading_path.join(" ")}`
        .toLocaleLowerCase("vi")
        .includes(normalized),
    );
    if (!match) return;
    setDocumentFilter(match.document_code);
    setMaxDepth(Math.max(maxDepth, DEPTH[match.node_type]));
    setDetailKey(match.clause_key);
  };

  if (error) {
    return <div className="alert">Không tải được dữ liệu đồ thị: {error}</div>;
  }
  if (!payload || !model) {
    return <div className="review-loading">Đang dựng Knowledge Graph…</div>;
  }

  const structureEdgeCount = model.edges.filter(
    (edge) => edge.relation === "CONTAINS",
  ).length;
  const changeEdgeCount = model.edges.length - structureEdgeCount;

  return (
    <div className="legal-graph-page">
      <section className="graph-toolbar card">
        <div className="graph-search">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") findNode();
            }}
            placeholder="Tìm mã Thông tư, Điều, Khoản, Điểm…"
          />
          <button className="btn sm" onClick={findNode}>Tìm</button>
        </div>
        <select
          value={documentFilter}
          onChange={(event) => {
            setDocumentFilter(event.target.value);
            setDetailKey(null);
          }}
        >
          <option value="ALL">Tất cả Thông tư</option>
          {model.documents.map((document) => (
            <option key={document.document_code}>
              {document.document_code}
            </option>
          ))}
        </select>
        <div className="graph-depth">
          {(["THONG_TU", "DIEU", "KHOAN", "DIEM"] as NodeType[]).map(
            (level) => (
              <button
                key={level}
                className={maxDepth === DEPTH[level] ? "on" : ""}
                onClick={() => setMaxDepth(DEPTH[level])}
              >
                {LEVEL_LABEL[level]}
              </button>
            ),
          )}
        </div>
        <button
          className="btn sm"
          onClick={() => cyRef.current?.fit(undefined, 36)}
        >
          Vừa khung
        </button>
      </section>

      <section className="graph-stats">
        <span><b>{model.documents.length}</b> Thông tư</span>
        <span><b>{model.visibleNodes.length}</b> node đang hiện</span>
        <span><b>{structureEdgeCount}</b> quan hệ cấu trúc</span>
        <span><b>{changeEdgeCount}</b> quan hệ thay đổi</span>
      </section>

      <div className="graph-wrap">
        <div className="graph-canvas" ref={containerRef} />

        <div className="graph-side">
          <div className="panel">
            <h4>Lớp quan hệ</h4>
            <label className="filter-row">
              <input
                type="checkbox"
                checked={showStructure}
                onChange={(event) => setShowStructure(event.target.checked)}
              />
              <span className="line-sample structure" />
              Cấu trúc cha–con
            </label>
            <label className="filter-row">
              <input
                type="checkbox"
                checked={showChanges}
                onChange={(event) => setShowChanges(event.target.checked)}
              />
              <span className="line-sample change" />
              Sửa đổi / bổ sung
            </label>
            <div className="change-legend">
              {Object.entries(CHANGE_COLOR).map(([type, color]) => (
                <span key={type}>
                  <i style={{ background: color }} />
                  {CHANGE_LABEL[type]}
                </span>
              ))}
            </div>
          </div>

          <div className="panel graph-document-legend">
            <h4>Màu theo Thông tư</h4>
            <div>
              {model.documents.map((document) => {
                const classification = model.classificationsByCode.get(
                  document.document_code,
                );
                return (
                  <button
                    key={document.document_code}
                    className={
                      documentFilter === document.document_code
                        ? "selected"
                        : ""
                    }
                    onClick={() => {
                      setDocumentFilter(document.document_code);
                      setDetailKey(document.document_code);
                    }}
                  >
                    <i
                      style={{
                        background:
                          model.colors.get(document.document_code),
                      }}
                    />
                    <span>
                      {document.document_code}
                      {classification?.kind === "AMENDMENT" && (
                        <small>Sửa đổi</small>
                      )}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="panel graph-detail">
            <h4>Chi tiết node</h4>
            {detail ? (
              <>
                <div className="graph-detail-title">
                  <i
                    style={{
                      background: model.colors.get(detail.document_code),
                    }}
                  />
                  <div>
                    <strong>{detail.title}</strong>
                    <code>{detail.clause_key}</code>
                  </div>
                </div>
                <div className="graph-detail-meta">
                  <span>{LEVEL_LABEL[detail.node_type]}</span>
                  <span>{detail.document_code}</span>
                  {detailClassification?.kind === "AMENDMENT" && (
                    <span className="amendment">Thông tư sửa đổi</span>
                  )}
                  {detailLatest && (
                    <span className={detailLatest.status}>
                      {detailLatest.status}
                    </span>
                  )}
                </div>
                <p className="graph-path">
                  {detail.heading_path.join(" → ")}
                </p>
                {detailLatest && (
                  <p className="graph-effective">
                    v{detailLatest.version_no} · {detailLatest.effective_from}
                    {" → "}
                    {detailLatest.effective_to ?? "nay"}
                  </p>
                )}
                {(detailLatest?.content || detail.content) && (
                  <blockquote className="quote">
                    {truncate(detailLatest?.content || detail.content)}
                  </blockquote>
                )}
                {detailChanges.length > 0 && (
                  <div className="graph-change-list">
                    <b>Quan hệ thay đổi</b>
                    {detailChanges.map((relation, index) => (
                      <button
                        key={`${relation.type}-${index}`}
                        onClick={() => {
                          const next =
                            relation.source === detail.clause_key
                              ? relation.target
                              : relation.source;
                          const nextNode = model.nodesByKey.get(next);
                          if (nextNode) {
                            setDocumentFilter(nextNode.document_code);
                            setMaxDepth(
                              Math.max(
                                maxDepth,
                                DEPTH[nextNode.node_type],
                              ),
                            );
                            setDetailKey(next);
                          }
                        }}
                      >
                        <span style={{ color: CHANGE_COLOR[relation.type] }}>
                          {CHANGE_LABEL[relation.type]}
                        </span>
                        <code>
                          {relation.source === detail.clause_key
                            ? relation.target
                            : relation.source}
                        </code>
                      </button>
                    ))}
                  </div>
                )}
                {onSelect && (
                  <button
                    className="btn graph-review-button"
                    onClick={() => onSelect(detail.clause_key)}
                  >
                    Mở đối chiếu pháp lý
                  </button>
                )}
              </>
            ) : (
              <p className="graph-empty">
                Chọn một node để xem nội dung, phiên bản và các quan hệ sửa
                đổi. Hình dạng lần lượt biểu thị Thông tư, Điều, Khoản, Điểm.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
