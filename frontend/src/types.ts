export type TrackedPackage = {
  package_name: string;
  score: number | null;
  checked_at: string | null;
  alert: string | null;
};

export type Project = {
  name: string;
  source_filename: string;
  imported_at: string;
  dependencies: TrackedPackage[];
};

export type PackageReport = {
  name: string;
  summary: string;
  version: string | null;
  score: number;
  level: string;
  score_note: string;
  repository: string;
  evidence: { label: string; url: string }[];
  signals: { label: string; value: string | number; effect: string; detail: string }[];
  checked_at: string;
};

export type ProjectResponse = {
  projects: Project[];
  unassigned_packages: TrackedPackage[];
};
