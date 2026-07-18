// Khớp docs/api-contract.md — nguồn sự thật.

export type VersionStatus =
  | "PENDING" | "ACTIVE" | "SUPERSEDED" | "REPEALED" | "SUSPENDED" | "INVALID";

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
