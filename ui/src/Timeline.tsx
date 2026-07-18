import { useEffect, useState } from "react";
import { getTimeline } from "./api";
import type { TimelineEntry, VersionStatus } from "./types";

const DOT: Record<VersionStatus, string> = {
  ACTIVE: "#34d399", SUPERSEDED: "#fbbf24", REPEALED: "#f87171", SUSPENDED: "#fb7185", PENDING: "#c084fc", INVALID: "#f87171",
};

export function Timeline({ clauseKey }: { clauseKey: string }) {
  const [entries, setEntries] = useState<TimelineEntry[]>([]);
  const [open, setOpen] = useState<number | null>(null);

  useEffect(() => { getTimeline(clauseKey).then(setEntries); }, [clauseKey]);

  return (
    <div className="tl">
      <div style={{ marginBottom: 16, color: "var(--text-dim)" }}>
        Đơn vị pháp lý <code>{clauseKey}</code>
      </div>
      {entries.map((e) => (
        <div key={e.version_no} className="tl-item">
          <span className="tl-dot" style={{ background: DOT[e.status] ?? "#94a3b8" }} />
          <div className="tl-card" onClick={() => setOpen(open === e.version_no ? null : e.version_no)}>
            <div className="tl-head">
              <b>Phiên bản {e.version_no} <span className={"pill " + e.status}>{e.status}</span></b>
              <span style={{ fontSize: 12.5, color: "var(--text-dim)" }}>{e.effective_from} → {e.effective_to ?? "nay"}</span>
            </div>
            <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 4 }}>Văn bản gây thay đổi: {e.created_by_document}</div>
            {open === e.version_no && <div className="quote">{e.content}</div>}
          </div>
        </div>
      ))}
    </div>
  );
}
