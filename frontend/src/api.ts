import type {
  AppStatus,
  DatasetSummary,
  DiscussionAnalysis,
  HistorySnapshot,
  ImportManifestResult,
  PackageReport,
  ProjectResponse,
  ResearchSummary,
  TrackedPackage,
} from './types';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // Non-JSON response fallback
  }
  if (!response.ok) {
    const detail =
      body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string'
        ? body.detail
        : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return body as T;
}

export const getStatus = () => request<AppStatus>('/api/status');
export const getTracked = () => request<{ packages: TrackedPackage[]; checks_run_while_server_is_on: boolean }>('/api/tracked');
export const getProjects = () => request<ProjectResponse>('/api/projects');
export const getReport = (name: string) =>
  request<PackageReport>(`/api/package/${encodeURIComponent(name)}?_=${Date.now()}`);
export const getLatestReport = (name: string) =>
  request<PackageReport>(`/api/package/${encodeURIComponent(name)}/latest`);
export const getHistory = (name: string) =>
  request<{ package: string; snapshots: HistorySnapshot[] }>(`/api/history/${encodeURIComponent(name)}`);
export const getDiscussionHistory = (name: string) =>
  request<{ package: string; analyses: DiscussionAnalysis[] }>(`/api/discussion-history/${encodeURIComponent(name)}`);
export const runDiscussionAnalysis = (name: string) =>
  request<DiscussionAnalysis>(`/api/package/${encodeURIComponent(name)}/discussions`, { method: 'POST' });

export const addTrackedPackage = (name: string) =>
  request<{ package_name: string; status: string }>(`/api/tracked/${encodeURIComponent(name)}`, { method: 'POST' });
export const removeTrackedPackage = (name: string) =>
  request<{ package_name: string; status: string }>(`/api/tracked/${encodeURIComponent(name)}`, { method: 'DELETE' });

export const importManifest = (payload: { filename: string; project_name: string; content: string }) =>
  request<ImportManifestResult>('/api/import-manifest', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
export const deleteProject = (name: string) =>
  request<{ project_name: string; status: string }>(`/api/projects/${encodeURIComponent(name)}`, { method: 'DELETE' });

export const getDatasetSummary = () => request<DatasetSummary>('/api/dataset/summary');
export const getResearchSummary = () => request<ResearchSummary>('/api/research/summary');
