import { useRef, useState, useEffect } from "react";
import { ask } from "./api";
import type { AskResponse } from "./types";

const WARNING_LABEL: Record<string, string> = {
  CONFLICT: "⚠️ Phát hiện mâu thuẫn",
  VERSION_CONFLICT: "⚠️ Xung đột phiên bản",
  NO_EFFECTIVE_VERSION: "ℹ️ Không có phiên bản hiệu lực",
  DATA_NEEDS_REVIEW: "ℹ️ Dữ liệu cần kiểm tra",
};

interface Turn { question: string; asOf: string; resp?: AskResponse; error?: string; loading?: boolean; }

const EXAMPLES: [string, string][] = [
  ["Hồ sơ doanh nghiệp được xử lý trong bao nhiêu ngày?", "2026-07-17"],
  ["Tại ngày 2025-01-01, hồ sơ doanh nghiệp xử lý trong bao nhiêu ngày?", "2025-01-01"],
  ["Thời hạn xử lý giữa TT10/2024 và Quy định B có nhất quán không?", "2026-07-17"],
];

export function Chat() {
  const [question, setQuestion] = useState("Hồ sơ doanh nghiệp được xử lý trong bao nhiêu ngày?");
  const [asOf, setAsOf] = useState("2026-07-17");
  const [mode, setMode] = useState<"standard" | "extended">("extended");
  const [turns, setTurns] = useState<Turn[]>([]);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => { scrollRef.current?.scrollTo(0, scrollRef.current.scrollHeight); }, [turns]);

  async function submit() {
    const q = question.trim();
    if (!q) return;
    const idx = turns.length;
    setTurns((t) => [...t, { question: q, asOf, loading: true }]);
    try {
      const resp = await ask(q, asOf, mode);
      setTurns((t) => t.map((x, i) => (i === idx ? { ...x, resp, loading: false } : x)));
    } catch (e) {
      setTurns((t) => t.map((x, i) => (i === idx ? { ...x, error: String(e), loading: false } : x)));
    }
  }

  return (
    <div className="chat">
      <div className="chat-scroll" ref={scrollRef}>
        {turns.length === 0 && (
          <div className="card pad" style={{ background: "transparent", borderStyle: "dashed" }}>
            <div style={{ color: "var(--text-dim)", marginBottom: 10 }}>Thử một câu hỏi mẫu:</div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {EXAMPLES.map(([q, d], i) => (
                <button key={i} className="chip" onClick={() => { setQuestion(q); setAsOf(d); }}>
                  {q.length > 46 ? q.slice(0, 46) + "…" : q}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((t, i) => (
          <div key={i}>
            <div className="bubble-row user">
              <div className="avatar me">🧑</div>
              <div className="bubble user">
                {t.question}
                <div style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 5 }}>tại ngày {t.asOf}</div>
              </div>
            </div>

            <div className="bubble-row" style={{ marginTop: 14 }}>
              <div className="avatar ai">✦</div>
              <div className="bubble ai" style={{ maxWidth: "82%" }}>
                {t.loading && <span style={{ color: "var(--muted)" }}>Đang tra cứu…</span>}
                {t.error && <span style={{ color: "var(--danger)" }}>Lỗi: {t.error}</span>}
                {t.resp && <Answer resp={t.resp} />}
              </div>
            </div>
          </div>
        ))}
      </div>

      <div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
          <div className="seg">
            {(["standard", "extended"] as const).map((m) => (
              <button key={m} className={mode === m ? "on" : ""} onClick={() => setMode(m)}>
                {m === "standard" ? "Standard RAG" : "SAG-extended"}
              </button>
            ))}
          </div>
          <span style={{ fontSize: 11, color: "var(--muted)" }}>Gạt để so sánh baseline ↔ giải pháp</span>
        </div>

        <div className="composer">
          <input className="input" value={question} onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submit()} placeholder="Đặt câu hỏi bằng tiếng Việt…" />
          <input className="input" type="date" style={{ flex: "none", width: 150 }}
            value={asOf} onChange={(e) => setAsOf(e.target.value)} />
          <button className="btn primary" onClick={submit}>Hỏi</button>
        </div>
      </div>
    </div>
  );
}

function Answer({ resp }: { resp: AskResponse }) {
  return (
    <div>
      <div className="meta">Trả lời · {resp.mode}</div>
      <div style={{ fontSize: 15 }}>{resp.answer}</div>

      {resp.warnings.map((w, i) => (
        <div key={i} className="alert">
          <b>{WARNING_LABEL[w.type] ?? w.type}</b> — {w.reason}
          {w.clause_a && w.clause_b && (
            <div style={{ fontSize: 12, marginTop: 3 }}><code>{w.clause_a}</code> ↔ <code>{w.clause_b}</code></div>
          )}
        </div>
      ))}

      {resp.citations.length > 0 && (
        <div style={{ marginTop: 12, display: "flex", flexDirection: "column", gap: 7 }}>
          {resp.citations.map((c, i) => (
            <div key={i} className="cite-card">
              <span style={{ color: "var(--accent)" }}>❝</span>
              <div>
                <span className="doc">{c.document}</span> — Điều {c.article_no}
                {c.clause_no && ` · Khoản ${c.clause_no}`}{c.point_no && ` · Điểm ${c.point_no}`}
                <div style={{ fontSize: 11, color: "var(--muted)" }}><code>{c.clause_key}</code> · v{c.version_no}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      <details className="evi">
        <summary>Bằng chứng đã lọc theo hiệu lực ({resp.evidence.length})</summary>
        <ul style={{ paddingLeft: 16, marginTop: 6 }}>
          {resp.evidence.map((e, i) => (
            <li key={i} style={{ marginBottom: 4 }}>
              <code>{e.clause_key}</code> <span className={"pill " + e.status}>{e.status}</span>{" "}
              <span style={{ color: "var(--muted)" }}>{e.effective_from}→{e.effective_to ?? "nay"}</span>: {e.content}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
