import { useEffect, useRef, useState } from "react";
import cytoscape, { type Core, type ElementDefinition, type NodeSingular, type EdgeSingular } from "cytoscape";
import { getGraph } from "./api";
import type { GraphData, GraphNode } from "./types";

const NODE_COLORS: Record<string, string> = { Document: "#a78bfa", Clause: "#38bdf8", Version: "#94a3b8" };
const STATUS_COLORS: Record<string, string> = {
  ACTIVE: "#34d399", SUPERSEDED: "#fbbf24", REPEALED: "#f87171", PENDING: "#c084fc", INVALID: "#f87171",
};
const EDGE_COLORS: Record<string, string> = {
  REFERENCES: "#38bdf8", AMENDS: "#fbbf24", SUPERSEDES: "#fbbf24", PARTIALLY_SUPERSEDES: "#fbbf24",
  REPEALS: "#f87171", CONFLICTS_WITH: "#f87171", CONTAINS: "#3a3a45", HAS_VERSION: "#3a3a45",
};

type FilterKey = "structure" | "versioning" | "references" | "conflict";
const REL_GROUP: Record<string, FilterKey> = {
  CONTAINS: "structure", HAS_VERSION: "structure",
  AMENDS: "versioning", SUPERSEDES: "versioning", PARTIALLY_SUPERSEDES: "versioning", REPEALS: "versioning",
  REFERENCES: "references", CONFLICTS_WITH: "conflict",
};
const FILTERS: { key: FilterKey; label: string; color: string }[] = [
  { key: "structure", label: "Cấu trúc", color: "#3a3a45" },
  { key: "versioning", label: "Sửa đổi / thay thế", color: "#fbbf24" },
  { key: "references", label: "Tham chiếu", color: "#38bdf8" },
  { key: "conflict", label: "Mâu thuẫn", color: "#f87171" },
];

function nodeColor(kind: string, status: string): string {
  if (kind === "Version" && STATUS_COLORS[status]) return STATUS_COLORS[status];
  return NODE_COLORS[kind] ?? "#64748b";
}

function toElements(data: GraphData): ElementDefinition[] {
  const nodes = data.nodes.map((n) => ({
    data: { id: n.id, label: n.label, kind: n.type, status: n.status ?? "" },
  }));
  const edges = data.edges.map((e, i) => ({
    data: { id: `e${i}`, source: e.source, target: e.target, label: e.type, rel: e.type },
  }));
  return [...nodes, ...edges];
}

export function Graph() {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const [detail, setDetail] = useState<GraphNode | null>(null);
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [active, setActive] = useState<Record<FilterKey, boolean>>({
    structure: true, versioning: true, references: true, conflict: true,
  });

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.edges().forEach((e) => {
      const grp = REL_GROUP[e.data("rel")] ?? "structure";
      e.style("display", active[grp] ? "element" : "none");
    });
  }, [active]);

  useEffect(() => {
    let cy: Core | undefined;
    getGraph().then((data) => {
      setNodes(data.nodes);
      const byId = new Map(data.nodes.map((n) => [n.id, n]));
      if (!containerRef.current) return;
      cy = cytoscape({
        container: containerRef.current,
        elements: toElements(data),
        style: [
          {
            selector: "node",
            style: {
              "background-color": (e: NodeSingular) => nodeColor(e.data("kind"), e.data("status")),
              label: "data(label)",
              color: "#d7d7de",
              "font-size": "10px",
              "font-weight": 600,
              "text-valign": "bottom",
              "text-margin-y": 6,
              "text-outline-color": "#08080c",
              "text-outline-width": 2,
              width: (e: NodeSingular) => (e.data("kind") === "Document" ? 34 : e.data("kind") === "Clause" ? 28 : 22),
              height: (e: NodeSingular) => (e.data("kind") === "Document" ? 34 : e.data("kind") === "Clause" ? 28 : 22),
              "underlay-color": (e: NodeSingular) => nodeColor(e.data("kind"), e.data("status")),
              "underlay-opacity": 0.22,
              "underlay-padding": 8,
            },
          },
          {
            selector: "node:selected",
            style: { "underlay-opacity": 0.4, "underlay-padding": 12, "border-width": 2, "border-color": "#e7e7ea" },
          },
          {
            selector: "edge",
            style: {
              width: (e: EdgeSingular) => (["CONTAINS", "HAS_VERSION"].includes(e.data("rel")) ? 1.5 : 2.5),
              "line-color": (e: EdgeSingular) => EDGE_COLORS[e.data("rel")] ?? "#3a3a45",
              "line-opacity": 0.75,
              "target-arrow-color": (e: EdgeSingular) => EDGE_COLORS[e.data("rel")] ?? "#3a3a45",
              "target-arrow-shape": "triangle",
              "arrow-scale": 0.9,
              "curve-style": "bezier",
              label: "data(label)",
              "font-size": "7px",
              color: "#8a8a96",
              "text-rotation": "autorotate",
            },
          },
        ],
        layout: { name: "cose", animate: false, padding: 40, nodeRepulsion: () => 12000, idealEdgeLength: () => 90 },
      });
      cy.on("tap", "node", (evt) => setDetail(byId.get(evt.target.id()) ?? null));
      cy.on("tap", (evt) => { if (evt.target === cy) setDetail(null); });
      cyRef.current = cy;
    });
    return () => cy?.destroy();
  }, []);

  return (
    <div className="graph-wrap">
      <div className="graph-canvas" ref={containerRef} />

      <div className="graph-side">
        <div className="panel">
          <h4>Lọc theo quan hệ</h4>
          {FILTERS.map((f) => (
            <label key={f.key} className="filter-row">
              <input type="checkbox" checked={active[f.key]}
                onChange={(e) => setActive((s) => ({ ...s, [f.key]: e.target.checked }))} />
              <span className="dot" style={{ background: f.color }} />
              {f.label}
            </label>
          ))}
          <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
            <button className="btn sm" onClick={() => setActive({ structure: true, versioning: true, references: true, conflict: true })}>Tất cả</button>
            <button className="btn sm" onClick={() => setActive({ structure: false, versioning: true, references: true, conflict: true })}>Chỉ nghiệp vụ</button>
          </div>
        </div>

        <div className="panel" style={{ flex: 1 }}>
          <h4>Chi tiết</h4>
          {detail ? (
            <div style={{ fontSize: 13.5, lineHeight: 1.7 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                <span className="dot" style={{ width: 12, height: 12, borderRadius: "50%", background: nodeColor(detail.type, detail.status ?? "") }} />
                <b>{detail.label}</b>
                {detail.status && <span className={"pill " + detail.status}>{detail.status}</span>}
              </div>
              <div style={{ color: "var(--text-dim)" }}>Loại: {detail.type}</div>
              {detail.clause_key && <div style={{ color: "var(--text-dim)" }}><code>{detail.clause_key}</code></div>}
              {detail.document && <div style={{ color: "var(--text-dim)" }}>Nguồn: {detail.document}</div>}
              {(detail.effective_from || detail.effective_to !== undefined) && (
                <div style={{ color: "var(--text-dim)" }}>Hiệu lực: {detail.effective_from ?? "?"} → {detail.effective_to ?? "nay"}</div>
              )}
              {detail.content && <blockquote className="quote">{detail.content}</blockquote>}
            </div>
          ) : (
            <p style={{ color: "var(--muted)" }}>Bấm một node để xem nội dung + nguồn. {nodes.length} node.</p>
          )}
        </div>
      </div>
    </div>
  );
}
