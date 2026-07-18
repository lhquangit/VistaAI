import { useState, type ReactNode } from "react";
import { GapGraph } from "./GapGraph";
import { Graph } from "./Graph";
import { Timeline } from "./Timeline";
import { ClauseList } from "./ClauseList";
import { Upload } from "./Upload";
import { USE_MOCK } from "./api";
import type { Gap, GapAnalysis } from "./types";

type Tab = "gaps" | "upload" | "clauses" | "graph" | "timeline";

const NAV: { id: Tab; icon: string; label: string; sub: string; wip?: boolean }[] = [
  { id: "gaps", icon: "⚖️", label: "Điểm lệch", sub: "Thông tư mới ↔ nội bộ" },
  { id: "upload", icon: "📤", label: "Nạp tài liệu", sub: "Upload & trích xuất" },
  { id: "clauses", icon: "📑", label: "Điều khoản", sub: "Kho tài liệu gốc" },
  { id: "graph", icon: "🕸️", label: "Knowledge Graph", sub: "Quan hệ điều khoản", wip: true },
  { id: "timeline", icon: "🕒", label: "Timeline", sub: "Lịch sử hiệu lực", wip: true },
];

const HEAD: Record<Tab, { title: string; desc: string }> = {
  gaps: { title: "Phát hiện điểm lệch tuân thủ", desc: "Nạp thông tư mới → đối chiếu tài liệu nội bộ SHB → điểm lệch trên graph + đề xuất sửa + kiểm tra lại." },
  upload: { title: "Nạp tài liệu", desc: "Upload PDF/Word/MD → SAG ingest + tách Điều–Khoản–Điểm + phát hiện sửa đổi/tham chiếu." },
  clauses: { title: "Điều khoản", desc: "Kho tài liệu gốc nội bộ đang dùng để đối chiếu." },
  graph: { title: "Knowledge Graph", desc: "Văn bản · Điều khoản · Phiên bản và quan hệ tham chiếu / sửa đổi / mâu thuẫn." },
  timeline: { title: "Clause Version Timeline", desc: "Diễn tiến hiệu lực của một điều khoản theo thời gian." },
};

export default function App() {
  const [tab, setTab] = useState<Tab>("gaps");
  // Đã ghé thăm → giữ mounted để chuyển tab không mất data (lazy-mount lần đầu)
  const [visited, setVisited] = useState<Set<Tab>>(() => new Set<Tab>(["gaps"]));
  const [clauseKey] = useState("TT10-2024-D8-K2");
  const [gapAnalysis, setGapAnalysis] = useState<GapAnalysis | null>(null);
  const [gapSelected, setGapSelected] = useState<Gap | null>(null);

  function go(id: Tab) {
    setTab(id);
    setVisited((v) => (v.has(id) ? v : new Set(v).add(id)));
  }

  // Chỉ render khi đã ghé; ẩn/hiện bằng display → giữ nguyên state mọi tab.
  const pane = (id: Tab, node: ReactNode) =>
    visited.has(id) ? (
      <div style={{ display: tab === id ? "block" : "none", height: "100%" }}>{node}</div>
    ) : null;

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="logo">V</div>
          <div>
            <b>VistaAI</b>
            <span>Banking RAG</span>
          </div>
        </div>

        {NAV.map((n) => (
          <div
            key={n.id}
            className={"nav-item" + (tab === n.id ? " active" : "") + (n.wip ? " wip" : "")}
            onClick={n.wip ? undefined : () => go(n.id)}
            title={n.wip ? "Đang phát triển" : undefined}
          >
            <span className="ic">{n.icon}</span>
            <div style={{ flex: 1 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                {n.label}
                {n.wip && <span className="wip-tag">đang phát triển</span>}
              </div>
              <div style={{ fontSize: 11, color: "var(--muted)" }}>{n.sub}</div>
            </div>
          </div>
        ))}

        <div className="sidebar-foot">
          {USE_MOCK ? <span className="badge-mock">● MOCK MODE</span> : <span className="badge-mock" style={{ color: "var(--ok)", background: "#34d39918", borderColor: "#34d39933" }}>● LIVE</span>}
          <div style={{ marginTop: 10 }}>VAIC 2026 · SAG + Clause Layer</div>
        </div>
      </aside>

      <main className="main">
        <div className="page-head">
          <h2>{HEAD[tab].title}</h2>
          <p>{HEAD[tab].desc}</p>
        </div>

        {pane("gaps", <GapGraph analysis={gapAnalysis} setAnalysis={setGapAnalysis} selected={gapSelected} setSelected={setGapSelected} />)}
        {pane("upload", <Upload />)}
        {pane("clauses", <ClauseList />)}
        {pane("graph", <Graph />)}
        {pane("timeline", <Timeline clauseKey={clauseKey} />)}
      </main>
    </div>
  );
}
