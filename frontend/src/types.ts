export type Allowance = { limit: number; remaining: number };

export type Session = {
  configured: boolean;
  authenticated: boolean;
  demo?: boolean;
  csrf_token: string | null;
  quota?: { check: Allowance; ai: Allowance; reset_at: string } | null;
};

export type TrackedPackage = {
  package_name: string;
  repository: string | null;
  score: number | null;
  previous_score: number | null;
  score_delta: number | null;
  level: string | null;
  checked_at: string | null;
  alert: string | null;
  added_at?: string;
};

export type Project = {
  name: string;
  source_filename: string;
  imported_at: string;
  dependencies: TrackedPackage[];
};

export type ProjectResponse = {
  projects: Project[];
  unassigned_packages: TrackedPackage[];
};

export type PackageSignal = {
  label: string;
  value: string | number;
  effect: 'raises' | 'lowers' | 'context' | 'unknown' | string;
  /** Missing in reports saved before points were recorded. */
  points?: number;
  detail: string;
};

export type PackageReport = {
  name: string;
  summary: string;
  version: string | null;
  score: number;
  level: string;
  score_note: string;
  repository: string;
  pypi_url?: string;
  evidence: { label: string; url: string }[];
  signals: PackageSignal[];
  checked_at: string;
  cached?: boolean;
};

export type HistorySnapshot = {
  score: number;
  level: string;
  checked_at: string;
};

export type DiscussionFinding = {
  summary: string;
  quote: string;
  confidence: 'low' | 'medium' | 'high' | string;
  source_url: string;
  source_title: string;
  /** Set by the server from fixed wording rules. */
  category?: string;
  /** The model's plain-English gloss, filtered by the server. Not verified. */
  explanation?: string;
  sources?: { url: string; title: string }[];
};

export type ToolTraceItem = {
  tool: string;
  ok: boolean;
  arguments?: Record<string, unknown>;
  error?: string;
};

export type DiscussionAnalysis = {
  id?: number;
  repository?: string;
  discussions_reviewed: number;
  findings: DiscussionFinding[];
  /** Built by the server from verified findings only. */
  report?: { headline: string; summary: string; action: string; reason: string };
  assessment?: string | null;
  recommendation?: 'keep_watching' | 'review_alternatives' | 'no_clear_concern' | string | null;
  tool_trace?: ToolTraceItem[];
  evidence_validation?: {
    raw_findings: number;
    verified_raw_findings: number;
    unsupported_source: number;
    unsupported_quote: number;
    duplicate_quotes_collapsed: number;
  };
  provider?: string | null;
  model?: string | null;
  latency_ms?: number | null;
  checked_at: string;
  note?: string;
};

export type ImportManifestResult = {
  project_name: string;
  source_filename: string;
  added: string[];
  already_tracked: string[];
  ignored_entries: number;
  message: string;
};

export type DatasetSummary = {
  labeled_examples: number;
  snapshots: number;
  first_snapshot: string | null;
  last_snapshot: string | null;
  inactivity_proxy: string;
  note: string;
};

export type AppStatus = {
  status: string;
  llm_provider: string;
  llm_configured: boolean;
  llm_model: string;
  github_token_configured: boolean;
  last_daily_run: string | null;
  daily_run?: {
    state: 'in_progress' | 'completed' | 'completed_with_failures';
    started: string;
    finished_at: string | null;
    ok: number;
    pending: number;
    failed: number;
  } | null;
  tracked_count: number;
  checked_count: number;
  project_count: number;
  snapshot_count: number;
  discussion_review_count: number;
};

export type ResearchSummary = {
  historical_backfill: {
    available: boolean;
    rows: number;
    packages: number;
    documented_events: number;
  };
  top_pypi_cohort: {
    available: boolean;
    packages: number;
    monthly_rows: number;
    cohort_size: number;
  };
  discussion_benchmark: {
    available: boolean;
    benchmark?: string;
    provider?: string;
    model?: string;
    evaluated_at?: string;
    classification?: {
      examples: number;
      positive_examples: number;
      negative_examples: number;
      true_positives: number;
      false_positives: number;
      true_negatives: number;
      false_negatives: number;
      precision: number;
      recall: number;
      f1: number;
      accuracy: number;
      confusion_matrix: number[][];
    };
  };
  lightgbm_predictions_rows: number;
};

export type ToastMessage = {
  id: number;
  kind: 'success' | 'error' | 'info';
  text: string;
};
