import { useEffect, useRef, useState } from "react";
import cytoscape, { type Core, type ElementDefinition, type EdgeSingular, type NodeSingular } from "cytoscape";
import { analyze, getModels, recheck } from "./api";
import type { Gap, GapAnalysis, GapStatus, ModelInfo, Severity } from "./types";

const SEVERITY_COLOR: Record<Severity, string> = { HIGH: "#f87171", MEDIUM: "#fbbf24", LOW: "#38bdf8" };
const STATUS_COLOR: Record<GapStatus, string> = { OPEN: "", RESOLVED: "#34d399", NEW: "#fbbf24" };
const TYPE_LABEL: Record<string, string> = { CONTRADICTION: "Mâu thuẫn", MISSING: "Thiếu sót", STALE_REF: "Tham chiếu lỗi thời" };
const STATUS_LABEL: Record<GapStatus, string> = { OPEN: "Chưa sửa", RESOLVED: "Đã sửa", NEW: "Mới phát sinh" };

function edgeColor(g: Gap): string {
  if (g.status === "RESOLVED") return STATUS_COLOR.RESOLVED;
  return SEVERITY_COLOR[g.severity];
}

function toElements(gaps: Gap[]): ElementDefinition[] {
  const nodes = new Map<string, ElementDefinition>();
  const edges: ElementDefinition[] = [];
  for (const g of gaps) {
    const nr = `nr:${g.new_reg_clause_key}`;
    nodes.set(nr, { data: { id: nr, label: g.new_reg_clause_key, kind: "new_reg" } });
    const inId = g.internal_clause_key ? `in:${g.internal_clause_key}` : `miss:${g.gap_id}`;
    nodes.set(inId, {
      data: { id: inId, label: g.internal_clause_key ?? "(chưa có)", kind: g.internal_clause_key ? "internal" : "missing" },
    });
    edges.push({ data: { id: g.gap_id, source: nr, target: inId, gid: g.gap_id, status: g.status, sev: g.severity } });
  }
  return [...nodes.values(), ...edges];
}

interface GapGraphProps {
  analysis: GapAnalysis | null;
  setAnalysis: (a: GapAnalysis | null) => void;
  selected: Gap | null;
  setSelected: (g: Gap | null) => void;
}

export function GapGraph({ analysis, setAnalysis, selected, setSelected }: GapGraphProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [loading, setLoading] = useState<"" | "analyze" | "recheck">("");
  const [copied, setCopied] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [docCode, setDocCode] = useState("Thông tư mới");
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [modelId, setModelId] = useState("");

  useEffect(() => {
    getModels().then((r) => {
      setModels(r.models.filter((m) => m.can_chat));
      setModelId(r.default_chat);
    }).catch(() => setModels([]));
  }, []);

  async function runAnalyze() {
    setLoading("analyze"); setSelected(null);
    try { setAnalysis(await analyze(file, docCode, modelId || undefined)); } finally { setLoading(""); }
  }
  async function runRecheck() {
    if (!analysis) return;
    setLoading("recheck"); setSelected(null);
    try { setAnalysis(await recheck(analysis.analysis_id, null, "Bản nội bộ đã sửa")); } finally { setLoading(""); }
  }

  useEffect(() => {
    if (!analysis || !containerRef.current) return;
    const byId = new Map(analysis.gaps.map((g) => [g.gap_id, g]));
    const cy = cytoscape({
      container: containerRef.current,
      elements: toElements(analysis.gaps),
      style: [
        { selector: "node", style: {
          "background-color": (e: NodeSingular) => e.data("kind") === "new_reg" ? "#a78bfa" : e.data("kind") === "internal" ? "#38bdf8" : "#4b5563",
          label: "data(label)", color: "#d7d7de", "font-size": "9px", "font-weight": 600,
          "text-valign": "bottom", "text-margin-y": 6, "text-outline-color": "#08080c", "text-outline-width": 2,
          width: 26, height: 26,
          "border-width": (e: NodeSingular) => e.data("kind") === "missing" ? 2 : 0, "border-style": "dashed", "border-color": "#9ca3af",
          "underlay-color": (e: NodeSingular) => e.data("kind") === "new_reg" ? "#a78bfa" : "#38bdf8",
          "underlay-opacity": 0.18, "underlay-padding": 6,
        } },
        { selector: "edge", style: {
          width: (e: EdgeSingular) => (e.data("sev") === "HIGH" ? 4 : e.data("sev") === "MEDIUM" ? 3 : 2),
          "line-color": (e: EdgeSingular) => edgeColor(byId.get(e.data("gid"))!),
          "line-style": (e: EdgeSingular) => (e.data("status") === "RESOLVED" ? "dashed" : "solid"),
          "target-arrow-color": (e: EdgeSingular) => edgeColor(byId.get(e.data("gid"))!),
          "target-arrow-shape": "triangle", "curve-style": "bezier",
          label: (e: EdgeSingular) => STATUS_LABEL[e.data("status") as GapStatus],
          "font-size": "8px", color: "#8a8a96", "text-rotation": "autorotate",
        } },
        { selector: "edge:selected", style: { width: 5, "line-color": "#e7e7ea", "target-arrow-color": "#e7e7ea" } },
      ],
      layout: { name: "cose", animate: false, padding: 40, nodeRepulsion: () => 14000, idealEdgeLength: () => 120 },
    });
    cy.on("tap", "edge", (evt) => setSelected(byId.get(evt.target.data("gid")) ?? null));
    cy.on("tap", (evt) => { if (evt.target === cy) setSelected(null); });
    cyRef.current = cy;
    return () => cy.destroy();
  }, [analysis]);

  return (
    <div className="graph-wrap">
      <div style={{ display: "flex", flexDirection: "column", gap: 12, minHeight: 0 }}>
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <input ref={fileRef} type="file" accept=".pdf,.doc,.docx,.md,.txt" hidden
            onChange={(e) => {
              const f = e.target.files?.[0] ?? null;
              setFile(f);
              if (f) setDocCode(f.name.replace(/\.[^.]+$/, ""));
            }} />
          <button className="btn" onClick={() => fileRef.current?.click()} disabled={loading !== ""}>
            📄 {file ? file.name.slice(0, 28) : "Chọn thông tư mới…"}
          </button>
          <button className="btn primary" onClick={runAnalyze} disabled={loading !== ""}>
            {loading === "analyze" ? "Đang phân tích…" : "① Phân tích"}
          </button>
          {models.length > 0 && (
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: "var(--muted)" }}>
              🧠 Model
              <select className="btn" value={modelId} disabled={loading !== ""}
                onChange={(e) => setModelId(e.target.value)}
                title="Chọn model LLM (API hoặc local) để trích xuất/so lệch">
                {models.map((m) => (
                  <option key={m.id} value={m.id}>{m.label}{m.is_default_chat ? " (mặc định)" : ""}</option>
                ))}
              </select>
            </label>
          )}
          {!file && <span style={{ fontSize: 11, color: "var(--muted)" }}>chưa chọn file → dùng thông tư mẫu</span>}
          {analysis && (
            <button className="btn" onClick={runRecheck} disabled={loading !== ""}>
              {loading === "recheck" ? "Đang kiểm tra…" : "③ Upload bản đã sửa → kiểm tra lại"}
            </button>
          )}
          {analysis && (
            <div style={{ display: "flex", gap: 6, marginLeft: "auto", flexWrap: "wrap" }}>
              <span style={{ fontSize: 12, color: "var(--muted)", alignSelf: "center" }}>{analysis.new_document}:</span>
              {Object.entries(analysis.summary).filter(([k]) => k !== "total").map(([k, v]) => (
                <span key={k} className={"pill " + (k === "RESOLVED" ? "ACTIVE" : k === "OPEN" || k === "HIGH" ? "REPEALED" : "SUPERSEDED")}>
                  {k}: {v}
                </span>
              ))}
            </div>
          )}
        </div>
        <div className="graph-canvas" ref={containerRef} style={{ flex: 1, minHeight: 400 }}>
          {!analysis && (
            <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "var(--muted)", textAlign: "center", padding: 20 }}>
              Bấm <b style={{ margin: "0 5px" }}>① Phân tích</b> để hiện điểm lệch giữa thông tư và tài liệu nội bộ SHB.
            </div>
          )}
          {analysis && analysis.gaps.length === 0 && <EmptyState a={analysis} />}
        </div>
      </div>

      <div className="graph-side">
        <div className="panel">
          <h4>Chú thích</h4>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12.5 }}>
            <span><span className="dot" style={{ background: "#a78bfa", display: "inline-block", marginRight: 8 }} />Điều khoản thông tư mới</span>
            <span><span className="dot" style={{ background: "#38bdf8", display: "inline-block", marginRight: 8 }} />Điều khoản nội bộ SHB</span>
            <span style={{ color: "#f87171" }}>━ Cạnh đỏ/đậm = mức độ nghiêm trọng cao</span>
            <span style={{ color: "#34d399" }}>┄ Cạnh xanh nét đứt = đã sửa (RESOLVED)</span>
          </div>
        </div>

        <div className="panel" style={{ flex: 1, overflow: "auto" }}>
          <h4>Chi tiết điểm lệch</h4>
          {selected ? <GapDetail gap={selected} copied={copied} onCopy={() => {
            navigator.clipboard?.writeText(selected.remediation_text);
            setCopied(true); setTimeout(() => setCopied(false), 1500);
          }} /> : <p style={{ color: "var(--muted)" }}>Bấm một cạnh GAP trên graph để xem chi tiết + đề xuất sửa.</p>}
        </div>
      </div>
    </div>
  );
}

function EmptyState({ a }: { a: GapAnalysis }) {
  const unreadable = (a.new_clauses_analyzed ?? 1) === 0;
  return (
    <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", padding: 24 }}>
      <div style={{ maxWidth: 460, textAlign: "center" }}>
        {unreadable ? (
          <>
            <div style={{ fontSize: 32, marginBottom: 8 }}>⚠️</div>
            <div style={{ fontWeight: 700, color: "var(--warn)", marginBottom: 6 }}>Không đọc được nội dung tài liệu</div>
            <div style={{ color: "var(--text-dim)", fontSize: 13.5, lineHeight: 1.6 }}>
              Chỉ trích được <b>{a.new_clauses_parsed ?? 0}</b> điều khoản (parse {a.parsed_chars ?? 0} ký tự).
              Tài liệu có thể là <b>PDF scan/ảnh</b> không có lớp text — cần OCR để đọc.
              Đây <b>không phải</b> "không có điểm lệch".
            </div>
          </>
        ) : (
          <>
            <div style={{ fontSize: 32, marginBottom: 8 }}>✓</div>
            <div style={{ fontWeight: 700, color: "var(--ok)", marginBottom: 6 }}>Không phát hiện điểm lệch</div>
            <div style={{ color: "var(--text-dim)", fontSize: 13.5, lineHeight: 1.6 }}>
              Đã đối chiếu <b>{a.new_clauses_analyzed}</b> điều khoản của thông tư với{" "}
              <b>{a.internal_clauses}</b> điều khoản nội bộ — không thấy mâu thuẫn/thiếu sót/tham chiếu lỗi thời.
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function GapDetail({ gap, copied, onCopy }: { gap: Gap; copied: boolean; onCopy: () => void }) {
  return (
    <div style={{ fontSize: 13.5, lineHeight: 1.6 }}>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
        <span className={"pill " + (gap.status === "RESOLVED" ? "ACTIVE" : gap.status === "NEW" ? "SUPERSEDED" : "REPEALED")}>{STATUS_LABEL[gap.status]}</span>
        <span className="pill SUPERSEDED">{TYPE_LABEL[gap.gap_type] ?? gap.gap_type}</span>
        <span className="pill" style={{ background: SEVERITY_COLOR[gap.severity] + "22", color: SEVERITY_COLOR[gap.severity] }}>{gap.severity}</span>
      </div>

      <div style={{ color: "var(--text-dim)", marginBottom: 10 }}>{gap.reason}</div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: 8, marginBottom: 12 }}>
        <div className="cite-card" style={{ display: "block" }}>
          <div style={{ fontSize: 11, color: "var(--muted)" }}>NỘI BỘ · <code>{gap.internal_clause_key ?? "(chưa có)"}</code></div>
          <div>{gap.internal_value ?? "— không có điều khoản tương ứng —"}</div>
        </div>
        <div className="cite-card" style={{ display: "block", borderColor: "#a78bfa55" }}>
          <div style={{ fontSize: 11, color: "var(--muted)" }}>THÔNG TƯ MỚI · <code>{gap.new_reg_clause_key}</code></div>
          <div>{gap.new_value}</div>
        </div>
      </div>

      {gap.status !== "RESOLVED" && gap.remediation_text && (
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h4 style={{ margin: "0 0 6px" }}>Đề xuất sửa</h4>
            <button className="btn sm" onClick={onCopy}>{copied ? "✓ Đã copy" : "Copy"}</button>
          </div>
          <blockquote className="quote" style={{ borderLeftColor: "#34d399" }}>{gap.remediation_text}</blockquote>
        </div>
      )}

      <details style={{ marginTop: 10, fontSize: 12.5 }}>
        <summary style={{ cursor: "pointer", color: "var(--accent)" }}>Trích dẫn 2 phía ({gap.citations.length})</summary>
        <ul style={{ paddingLeft: 16, marginTop: 6 }}>
          {gap.citations.map((c, i) => (
            <li key={i}>
              <b>{c.side === "internal" ? "Nội bộ" : "Thông tư"}:</b> {c.document} — <code>{c.clause_key}</code>
              {c.version_no && ` v${c.version_no}`}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
