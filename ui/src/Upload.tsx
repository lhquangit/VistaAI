import { useRef, useState } from "react";
import { ingest, USE_MOCK } from "./api";
import type { IngestResult } from "./types";

const OP_LABEL: Record<string, string> = {
  AMEND: "Sửa đổi", REPLACE_TEXT: "Thay cụm từ", PARTIALLY_REPLACE: "Thay một phần",
  REPEAL: "Bãi bỏ", REFERENCE: "Tham chiếu",
};

export function Upload() {
  const [file, setFile] = useState<File | null>(null);
  const [docCode, setDocCode] = useState("");
  const [effFrom, setEffFrom] = useState("");
  const [result, setResult] = useState<IngestResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function run() {
    if (!file && !USE_MOCK) { setError("Chọn tệp trước."); return; }
    setLoading(true); setError(null); setResult(null);
    try {
      setResult(await ingest(file as File, docCode, effFrom));
    } catch (e) { setError(String(e)); } finally { setLoading(false); }
  }

  return (
    <div style={{ maxWidth: 860 }}>
      <div className="card pad" style={{ marginBottom: 18 }}>
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); setFile(e.dataTransfer.files[0] ?? null); }}
          onClick={() => inputRef.current?.click()}
          style={{
            border: "2px dashed " + (drag ? "var(--accent)" : "var(--border-2)"),
            borderRadius: "var(--r)", padding: "30px 20px", textAlign: "center", cursor: "pointer",
            background: drag ? "var(--accent-soft)" : "transparent", transition: ".15s",
          }}
        >
          <div style={{ fontSize: 28, marginBottom: 6 }}>📄⬆️</div>
          <div style={{ fontWeight: 600 }}>{file ? file.name : "Kéo–thả hoặc bấm chọn tài liệu"}</div>
          <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 4 }}>PDF · Word · Markdown · text</div>
          <input ref={inputRef} type="file" accept=".pdf,.doc,.docx,.md,.txt" hidden
            onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </div>

        <div style={{ display: "flex", gap: 10, marginTop: 14, flexWrap: "wrap" }}>
          <input className="input" style={{ flex: "1 1 240px" }} placeholder="Mã văn bản (vd TT sửa đổi/2026)"
            value={docCode} onChange={(e) => setDocCode(e.target.value)} />
          <label style={{ fontSize: 13, color: "var(--text-dim)", alignSelf: "center" }}>
            Hiệu lực từ{" "}
            <input className="input" type="date" value={effFrom} onChange={(e) => setEffFrom(e.target.value)} />
          </label>
          <button className="btn primary" onClick={run} disabled={loading}>
            {loading ? "Đang xử lý…" : "Nạp & trích xuất"}
          </button>
        </div>
        {error && <p style={{ color: "var(--danger)", marginTop: 10 }}>Lỗi: {error}</p>}
        <p style={{ fontSize: 12, color: "var(--muted)", marginTop: 10 }}>
          Chạy <b>SAG ingest</b> + <b>trích xuất và quản lý phiên bản</b> — không chỉ ingest SAG.
        </p>
      </div>

      {result && (
        <div className="card pad">
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
            <b style={{ fontSize: 15 }}>{result.document_code}</b>
            <span className={"pill " + (result.status === "DONE" ? "ACTIVE" : result.status === "ERROR" ? "REPEALED" : "PENDING")}>
              {result.status}
            </span>
          </div>

          <h4 style={{ margin: "0 0 8px", fontSize: 12, textTransform: "uppercase", letterSpacing: ".5px", color: "var(--text-dim)" }}>
            Cấu trúc Điều – Khoản – Điểm ({result.clauses_extracted.length})
          </h4>
          <table className="tbl" style={{ marginBottom: 18 }}>
            <thead><tr><th>Mã đơn vị</th><th>Vị trí</th><th>Trạng thái</th><th>Nội dung</th></tr></thead>
            <tbody>
              {result.clauses_extracted.map((c) => (
                <tr key={c.clause_key}>
                  <td><code>{c.clause_key}</code></td>
                  <td style={{ color: "var(--text-dim)" }}>
                    Điều {c.article_no}{c.clause_no && ` · K${c.clause_no}`}{c.point_no && ` · ${c.point_no}`}
                  </td>
                  <td><span className={"pill " + c.status}>{c.status}</span></td>
                  <td style={{ color: "var(--text-dim)" }}>{c.content}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h4 style={{ margin: "0 0 8px", fontSize: 12, textTransform: "uppercase", letterSpacing: ".5px", color: "var(--text-dim)" }}>
            Thao tác phát hiện ({result.operations.length})
          </h4>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 18 }}>
            {result.operations.map((o, i) => (
              <span key={i} className="chip" style={{ cursor: "default" }}>
                <b>{OP_LABEL[o.operation] ?? o.operation}</b> → <code>{o.target_clause_key}</code>
                {o.effective_from && <span style={{ color: "var(--muted)" }}> · {o.effective_from}</span>}
              </span>
            ))}
          </div>

          {result.issues.length > 0 && (
            <>
              <h4 style={{ margin: "0 0 8px", fontSize: 12, textTransform: "uppercase", letterSpacing: ".5px", color: "var(--warn)" }}>
                Cần kiểm tra ({result.issues.length})
              </h4>
              {result.issues.map((it, i) => (
                <div key={i} className="alert" style={{ background: "#fbbf2415", borderColor: "#fbbf2433", color: "#fde68a" }}>
                  <code>{it.clause_key}</code> · {it.type} — {it.detail}
                </div>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
