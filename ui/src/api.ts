// Lớp API duy nhất. Đổi 1 cờ để chuyển giữa mock và clause_layer thật.
// USE_MOCK=true  -> đọc src/mocks/*.json (không cần backend, dùng khi B/A chưa xong)
// USE_MOCK=false -> gọi /api/* (Vite proxy -> http://localhost:8100)

import type { AskResponse, ClauseSummary, GapAnalysis, GraphData, IngestResult, InternalDoc, TimelineEntry } from "./types";

import documentsMock from "./mocks/documents.json";
import clausesMock from "./mocks/clauses.json";
import graphMock from "./mocks/graph.json";
import timelineMock from "./mocks/timeline.json";
import askExtendedMock from "./mocks/ask.json";
import askStandardMock from "./mocks/ask_standard.json";
import ingestMock from "./mocks/ingest.json";
import analyzeMock from "./mocks/analyze.json";
import recheckMock from "./mocks/recheck.json";

export const USE_MOCK = (import.meta.env.VITE_USE_MOCK ?? "true") !== "false";
// Gốc API: Railway/prod đặt VITE_API_BASE = URL clause_layer công khai; dev/compose fallback "/api" (proxy).
export const API_BASE = import.meta.env.VITE_API_BASE ?? "/api";

async function errorDetail(res: Response): Promise<string> {
  try {
    const j = await res.json();
    if (j?.detail) return typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
  } catch { /* ignore */ }
  return `${res.status} ${res.statusText}`;
}

async function real<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) throw new Error(await errorDetail(res));
  return res.json() as Promise<T>;
}

export async function getClauses(document?: string): Promise<ClauseSummary[]> {
  if (USE_MOCK) return clausesMock as ClauseSummary[];
  const q = document ? `?document=${encodeURIComponent(document)}` : "";
  return real<ClauseSummary[]>(`/clauses${q}`);
}

// Kho tài liệu gốc nội bộ (nhóm theo tài liệu)
export async function getInternalDocs(): Promise<InternalDoc[]> {
  if (USE_MOCK) return documentsMock as InternalDoc[];
  return real<InternalDoc[]>(`/clauses`);
}

export async function getGraph(clauseKey?: string): Promise<GraphData> {
  if (USE_MOCK) return graphMock as GraphData;
  const q = clauseKey ? `?clause_key=${encodeURIComponent(clauseKey)}` : "";
  return real<GraphData>(`/graph${q}`);
}

export async function getTimeline(clauseKey: string): Promise<TimelineEntry[]> {
  if (USE_MOCK) return timelineMock as TimelineEntry[];
  return real<TimelineEntry[]>(`/timeline/${encodeURIComponent(clauseKey)}`);
}

export async function ask(
  question: string,
  asOfDate: string,
  mode: "standard" | "extended" = "extended",
): Promise<AskResponse> {
  if (USE_MOCK) {
    const base = mode === "standard" ? askStandardMock : askExtendedMock;
    return { ...(base as AskResponse), mode };
  }
  return real<AskResponse>(`/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, as_of_date: asOfDate, mode }),
  });
}

export async function ingest(
  file: File,
  documentCode: string,
  effectiveFrom: string,
): Promise<IngestResult> {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 900)); // giả lập thời gian xử lý
    return { ...(ingestMock as IngestResult), document_code: documentCode || ingestMock.document_code };
  }
  const form = new FormData();
  form.append("file", file);
  form.append("document_code", documentCode);
  if (effectiveFrom) form.append("effective_from", effectiveFrom);
  const res = await fetch(`${API_BASE}/ingest`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json() as Promise<IngestResult>;
}

// ---- Gap Detection (trục v2) ----
export async function analyze(file: File | null, documentCode: string): Promise<GapAnalysis> {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 900));
    return analyzeMock as GapAnalysis;
  }
  const form = new FormData();
  if (file) form.append("file", file);
  form.append("document_code", documentCode);
  const res = await fetch(`${API_BASE}/analyze`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await errorDetail(res));
  return res.json() as Promise<GapAnalysis>;
}

export async function recheck(analysisId: string, file: File | null, documentCode: string): Promise<GapAnalysis> {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 900));
    return recheckMock as GapAnalysis;
  }
  const form = new FormData();
  if (file) form.append("file", file);
  form.append("analysis_id", analysisId);
  form.append("document_code", documentCode);
  const res = await fetch(`${API_BASE}/recheck`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json() as Promise<GapAnalysis>;
}
