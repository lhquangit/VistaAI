// Khớp docs/api-contract.md — nguồn sự thật.

export type VersionStatus =
  | "PENDING" | "ACTIVE" | "SUPERSEDED" | "REPEALED" | "INVALID";

export type RelationType =
  | "REFERENCES" | "AMENDS" | "SUPERSEDES" | "PARTIALLY_SUPERSEDES" | "REPEALS"
  | "CONTAINS" | "HAS_VERSION" | "CONFLICTS_WITH";

export type WarningType =
  | "CONFLICT" | "VERSION_CONFLICT" | "NO_EFFECTIVE_VERSION" | "DATA_NEEDS_REVIEW";

export interface VersionSummary {
  version_no: number;
  status: VersionStatus;
  effective_from: string;
  effective_to: string | null;
}

export interface ClauseSummary {
  clause_key: string;
  document: string;
  article_no: string | null;
  clause_no: string | null;
  point_no: string | null;
  versions: VersionSummary[];
}

// Kho tài liệu gốc nội bộ (GET /clauses)
export interface InternalClause {
  clause_key: string;
  document: string;
  doc_slug: string;
  article_no: string | null;
  clause_no: string | null;
  point_no: string | null;
  level: string;
  content: string;
}

export interface InternalDoc {
  doc_slug: string;
  document: string;
  clause_count: number;
  clauses: InternalClause[];
}

export interface Citation {
  document: string;
  clause_key: string;
  article_no: string | null;
  clause_no: string | null;
  point_no: string | null;
  version_no: number;
  chunk_id: string;
}

export interface Warning {
  type: WarningType;
  clause_a?: string;
  clause_b?: string;
  reason: string;
}

export interface Evidence {
  clause_key: string;
  version_no: number;
  content: string;
  effective_from: string;
  effective_to: string | null;
  status: VersionStatus;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  warnings: Warning[];
  evidence: Evidence[];
  mode: "standard" | "extended";
}

export interface GraphNode {
  id: string;
  type: "Document" | "Clause" | "Version";
  label: string;
  status?: VersionStatus;
  document?: string;
  clause_key?: string;
  content?: string;
  effective_from?: string;
  effective_to?: string | null;
}

export interface GraphEdge {
  source: string;
  target: string;
  type: RelationType;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface TimelineEntry {
  version_no: number;
  content: string;
  effective_from: string;
  effective_to: string | null;
  status: VersionStatus;
  created_by_document: string;
}

export interface ExtractedClause {
  clause_key: string;
  article_no: string | null;
  clause_no: string | null;
  point_no: string | null;
  content: string;
  status: VersionStatus;
}

export interface IngestOperation {
  operation: string;
  target_clause_key: string;
  effective_from: string | null;
}

export interface IngestIssue {
  clause_key: string;
  type: WarningType;
  detail: string;
}

export interface IngestResult {
  document_code: string;
  status: "DONE" | "PROCESSING" | "ERROR";
  clauses_extracted: ExtractedClause[];
  operations: IngestOperation[];
  issues: IngestIssue[];
}

// ---- Gap Detection (trục v2) ----
export type GapType = "CONTRADICTION" | "MISSING" | "STALE_REF";
export type Severity = "HIGH" | "MEDIUM" | "LOW";
export type GapStatus = "OPEN" | "RESOLVED" | "NEW";

export interface GapCitation {
  side: "internal" | "new_regulation";
  document: string;
  clause_key: string;
  version_no?: number;
}

export interface Gap {
  gap_id: string;
  gap_type: GapType;
  severity: Severity;
  status: GapStatus;
  new_reg_clause_key: string;
  internal_clause_key: string | null;
  new_value: string | null;
  internal_value: string | null;
  reason: string;
  remediation_text: string;
  citations: GapCitation[];
}

// ---- Model hub ----
export interface ModelInfo {
  id: string;
  label: string;
  provider: string;
  can_chat: boolean;
  can_embed: boolean;
  is_default_chat: boolean;
}

export interface ModelsResponse {
  default_chat: string;
  default_embedding: string | null;
  models: ModelInfo[];
}

export interface GapAnalysis {
  new_document: string;
  analysis_id: string;
  summary: Record<string, number>;
  gaps: Gap[];
  parsed_chars?: number;
  new_clauses_parsed?: number;
  new_clauses_analyzed?: number;
  internal_clauses?: number;
}
