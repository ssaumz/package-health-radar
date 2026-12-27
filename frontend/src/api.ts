import type {
  AppStatus,
  DatasetSummary,
  DiscussionAnalysis,
  HistorySnapshot,
  ImportManifestResult,
  PackageReport,
  ProjectResponse,
  ResearchSummary,
  Session,
  TrackedPackage,
} from './types';

export const AUTH_EXPIRED_EVENT = 'radar:auth-expired';
let csrfToken = '';

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (csrfToken && init?.method && init.method !== 'GET') headers.set('X-CSRF-Token', csrfToken);
  const response = await fetch(path, { ...init, headers });
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // Non-JSON response fallback
  }
  if (!response.ok) {
    if (response.status === 401 && path !== '/api/auth/login') window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    const detail =
      body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string'
        ? body.detail
        : `Request failed (${response.status})`;
    const code = body && typeof body === 'object' && 'code' in body ? String(body.code) : undefined;
    throw new ApiError(detail, response.status, code);
  }
  return body as T;
}

export const getStatus = () => request<AppStatus>('/api/status');
export const getTracked = () => request<{ packages: TrackedPackage[]; checks_run_while_server_is_on: boolean }>('/api/tracked');
export const getProjects = () => request<ProjectResponse>('/api/projects');
async function withToken(pending: Promise<Session>): Promise<Session> {
  const session = await pending;
  csrfToken = session.csrf_token ?? '';
  return session;
}

export const getSession = () => withToken(request<Session>('/api/auth/session'));
export const login = (password: string) =>
  withToken(
    request<Session>('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password }),
    }),
  );
export const logout = () => withToken(request<Session>('/api/auth/logout', { method: 'POST' }));

/** Live check: uses GitHub quota. Saved only for the owner; both roles have daily limits. */
export const getReport = (name: string) =>
  request<PackageReport>(`/api/package/${encodeURIComponent(name)}/check`, { method: 'POST' });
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
