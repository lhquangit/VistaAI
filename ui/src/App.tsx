import { useState } from "react";
import { Chat } from "./Chat";
import { Graph } from "./Graph";
import { Timeline } from "./Timeline";
import { ClauseList } from "./ClauseList";
import { Upload } from "./Upload";
import { USE_MOCK } from "./api";

type Tab = "chat" | "upload" | "clauses" | "graph" | "timeline";

const NAV: { id: Tab; icon: string; label: string; sub: string }[] = [
  { id: "chat", icon: "💬", label: "Chatbot", sub: "Tra cứu hỏi–đáp" },
  { id: "upload", icon: "📤", label: "Nạp tài liệu", sub: "Upload & trích xuất" },
  { id: "clauses", icon: "📑", label: "Điều khoản", sub: "Danh sách & version" },
  { id: "graph", icon: "🕸️", label: "Knowledge Graph", sub: "Quan hệ điều khoản" },
  { id: "timeline", icon: "🕒", label: "Timeline", sub: "Lịch sử hiệu lực" },
];

const HEAD: Record<Tab, { title: string; desc: string }> = {
  chat: { title: "Chatbot tra cứu", desc: "Trả lời theo phiên bản có hiệu lực, kèm trích dẫn & cảnh báo mâu thuẫn." },
  upload: { title: "Nạp tài liệu", desc: "Upload PDF/Word/MD → SAG ingest + tách Điều–Khoản–Điểm + phát hiện sửa đổi/tham chiếu." },
  clauses: { title: "Điều khoản", desc: "Cấu trúc Điều – Khoản – Điểm và các phiên bản đã trích xuất." },
  graph: { title: "Knowledge Graph", desc: "Văn bản · Điều khoản · Phiên bản và quan hệ tham chiếu / sửa đổi / mâu thuẫn." },
  timeline: { title: "Clause Version Timeline", desc: "Diễn tiến hiệu lực của một điều khoản theo thời gian." },
};

export default function App() {
  const [tab, setTab] = useState<Tab>("chat");
  const [clauseKey, setClauseKey] = useState("TT10-2024-D8-K2");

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
          <div key={n.id} className={"nav-item" + (tab === n.id ? " active" : "")} onClick={() => setTab(n.id)}>
            <span className="ic">{n.icon}</span>
            <div>
              <div>{n.label}</div>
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

        {tab === "chat" && <Chat />}
        {tab === "upload" && <Upload />}
        {tab === "clauses" && <ClauseList onSelect={(k) => { setClauseKey(k); setTab("timeline"); }} />}
        {tab === "graph" && <Graph />}
        {tab === "timeline" && <Timeline clauseKey={clauseKey} />}
      </main>
    </div>
  );
}
