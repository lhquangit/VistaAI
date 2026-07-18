import { useEffect, useState } from "react";
import { Chat } from "./Chat";
import { Graph } from "./Graph";
import { Timeline } from "./Timeline";
import { ClauseList } from "./ClauseList";
import { ClauseReview } from "./ClauseReview";
import { Upload } from "./Upload";
import { USE_MOCK } from "./api";

type Tab = "chat" | "upload" | "clauses" | "review" | "graph" | "timeline";

const NAV: { id: Tab; icon: string; label: string; sub: string }[] = [
  { id: "chat", icon: "💬", label: "Chatbot", sub: "Tra cứu hỏi–đáp" },
  { id: "upload", icon: "📤", label: "Nạp tài liệu", sub: "Upload & trích xuất" },
  { id: "clauses", icon: "📑", label: "Điều khoản", sub: "Danh sách & version" },
  { id: "review", icon: "⇄", label: "Đối chiếu pháp lý", sub: "Đối chiếu bản sửa đổi" },
  { id: "graph", icon: "🕸️", label: "Knowledge Graph", sub: "Cây pháp lý & sửa đổi" },
  { id: "timeline", icon: "🕒", label: "Timeline", sub: "Lịch sử hiệu lực" },
];

const HEAD: Record<Tab, { title: string; desc: string }> = {
  chat: { title: "Chatbot tra cứu", desc: "Trả lời theo phiên bản có hiệu lực, kèm trích dẫn & cảnh báo mâu thuẫn." },
  upload: { title: "Nạp tài liệu", desc: "Upload PDF/Word/MD → SAG ingest + tách Điều–Khoản–Điểm + phát hiện sửa đổi/tham chiếu." },
  clauses: { title: "Điều khoản", desc: "Cấu trúc Điều – Khoản – Điểm và các phiên bản đã trích xuất." },
  review: { title: "Đối chiếu pháp lý", desc: "Theo dõi mã đơn vị, văn bản sửa đổi, lịch sử và nội dung trước/sau đến đúng dòng nguồn." },
  graph: { title: "Knowledge Graph", desc: "Cây Thông tư → Điều → Khoản → Điểm và quan hệ sửa đổi, bổ sung, bãi bỏ." },
  timeline: { title: "Lịch sử phiên bản", desc: "Diễn tiến hiệu lực của một đơn vị pháp lý theo thời gian." },
};

export default function App() {
  const initialReviewKey = decodeURIComponent(
    window.location.hash.match(/^#review\/(.+)$/)?.[1] ?? "",
  );
  const [tab, setTab] = useState<Tab>(
    window.location.hash.startsWith("#review") ? "review" : "chat",
  );
  const [clauseKey, setClauseKey] = useState(
    initialReviewKey || "TT39-2016-D22-K3",
  );

  useEffect(() => {
    const onHashChange = () => {
      const match = window.location.hash.match(/^#review\/(.+)$/);
      if (match) {
        setClauseKey(decodeURIComponent(match[1]));
        setTab("review");
      } else if (window.location.hash === "#review") {
        setTab("review");
      }
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const selectReviewClause = (key: string) => {
    setClauseKey(key);
    setTab("review");
    window.location.hash = `review/${encodeURIComponent(key)}`;
  };

  const selectTab = (next: Tab) => {
    setTab(next);
    if (next === "review") {
      window.location.hash = clauseKey
        ? `review/${encodeURIComponent(clauseKey)}`
        : "review";
    } else if (window.location.hash.startsWith("#review")) {
      history.replaceState(null, "", window.location.pathname);
    }
  };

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
          <div key={n.id} className={"nav-item" + (tab === n.id ? " active" : "")} onClick={() => selectTab(n.id)}>
            <span className="ic">{n.icon}</span>
            <div>
              <div>{n.label}</div>
              <div style={{ fontSize: 11, color: "var(--muted)" }}>{n.sub}</div>
            </div>
          </div>
        ))}

        <div className="sidebar-foot">
          {USE_MOCK ? <span className="badge-mock">● MOCK MODE</span> : <span className="badge-mock" style={{ color: "var(--ok)", background: "#34d39918", borderColor: "#34d39933" }}>● LIVE</span>}
          <div style={{ marginTop: 10 }}>VAIC 2026 · SAG + Quản lý đơn vị pháp lý</div>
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
        {tab === "review" && <ClauseReview clauseKey={clauseKey} onSelect={selectReviewClause} />}
        {tab === "graph" && <Graph onSelect={selectReviewClause} />}
        {tab === "timeline" && <Timeline clauseKey={clauseKey} />}
      </main>
    </div>
  );
}
