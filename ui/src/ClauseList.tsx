import { useEffect, useState } from "react";
import { getInternalDocs } from "./api";
import type { InternalClause, InternalDoc } from "./types";

const LEVEL_LABEL: Record<string, string> = { article: "Điều", clause: "Khoản", point: "Điểm" };

function position(c: InternalClause): string {
  return [
    c.article_no && `Điều ${c.article_no}`,
    c.clause_no && `Khoản ${c.clause_no}`,
    c.point_no && `Điểm ${c.point_no}`,
  ].filter(Boolean).join(" · ");
}

export function ClauseList() {
  const [docs, setDocs] = useState<InternalDoc[]>([]);
  const [openDoc, setOpenDoc] = useState<string | null>(null);
  const [openClause, setOpenClause] = useState<string | null>(null);

  useEffect(() => {
    getInternalDocs().then((d) => {
      setDocs(d);
      if (d[0]) setOpenDoc(d[0].doc_slug);
    });
  }, []);

  return (
    <div style={{ maxWidth: 900 }}>
      <p style={{ color: "var(--text-dim)", marginTop: 0 }}>
        Kho tài liệu gốc nội bộ đang dùng để đối chiếu — {docs.length} tài liệu ·{" "}
        {docs.reduce((s, d) => s + d.clause_count, 0)} điều khoản.
      </p>

      {docs.map((doc) => (
        <div key={doc.doc_slug} className="card" style={{ marginBottom: 12, overflow: "hidden" }}>
          <div
            onClick={() => setOpenDoc(openDoc === doc.doc_slug ? null : doc.doc_slug)}
            style={{ padding: "14px 16px", cursor: "pointer", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}
          >
            <div>
              <b>{doc.document}</b>
              <div style={{ fontSize: 12, color: "var(--muted)" }}><code>{doc.doc_slug}</code> · {doc.clause_count} điều khoản</div>
            </div>
            <span style={{ color: "var(--muted)" }}>{openDoc === doc.doc_slug ? "▾" : "▸"}</span>
          </div>

          {openDoc === doc.doc_slug && (
            <table className="tbl">
              <thead>
                <tr><th>Clause key</th><th>Vị trí</th><th>Cấp</th><th>Nội dung</th></tr>
              </thead>
              <tbody>
                {doc.clauses.map((c) => (
                  <tr key={c.clause_key} onClick={() => setOpenClause(openClause === c.clause_key ? null : c.clause_key)}
                    style={{ cursor: "pointer" }}>
                    <td><code>{c.clause_key}</code></td>
                    <td style={{ color: "var(--text-dim)" }}>{position(c) || "—"}</td>
                    <td><span className="pill SUPERSEDED">{LEVEL_LABEL[c.level] ?? c.level}</span></td>
                    <td style={{ color: "var(--text-dim)" }}>
                      {openClause === c.clause_key ? c.content : (c.content.slice(0, 90) + (c.content.length > 90 ? "…" : ""))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ))}
    </div>
  );
}
