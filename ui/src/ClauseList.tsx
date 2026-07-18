import { useEffect, useState } from "react";
import { getClauses } from "./api";
import type { ClauseSummary } from "./types";

export function ClauseList({ onSelect }: { onSelect: (clauseKey: string) => void }) {
  const [clauses, setClauses] = useState<ClauseSummary[]>([]);

  useEffect(() => { getClauses().then(setClauses); }, []);

  return (
    <div className="card" style={{ overflow: "hidden" }}>
      <table className="tbl">
        <thead>
          <tr>
            <th>Clause key</th>
            <th>Văn bản</th>
            <th>Vị trí</th>
            <th>Phiên bản</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {clauses.map((c) => (
            <tr key={c.clause_key}>
              <td><code>{c.clause_key}</code></td>
              <td>{c.document}</td>
              <td style={{ color: "var(--text-dim)" }}>
                Điều {c.article_no}{c.clause_no && ` · Khoản ${c.clause_no}`}{c.point_no && ` · Điểm ${c.point_no}`}
              </td>
              <td>
                {c.versions.map((v) => (
                  <span key={v.version_no} className={"pill " + v.status} style={{ marginRight: 4 }}>v{v.version_no}</span>
                ))}
              </td>
              <td><button className="btn sm" onClick={() => onSelect(c.clause_key)}>Timeline →</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
