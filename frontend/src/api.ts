import { demoResponse } from './demo/api.ts';
import { config, type AppConfig } from './mode.ts';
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
} from './types.ts';

export const AUTH_EXPIRED_EVENT = 'radar:auth-expired';
/** A free host takes about a minute to wake; an investigation can take two. */
export const READ_TIMEOUT_MS = 75_000;
export const WRITE_TIMEOUT_MS = 150_000;
export const UNREACHABLE =
  'The live server is not responding. It may be waking up, which takes about a minute on free hosting. Try again.';
let csrfToken = '';

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function createRequest(settings: AppConfig) {
  return async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const method = init?.method ?? 'GET';
    if (settings.mode === 'demo') {
      const reply = demoResponse(path, method);
      if (reply.status >= 400) throw new ApiError((reply.body as { detail: string }).detail, reply.status);
      return structuredClone(reply.body) as T;
    }

    const headers = new Headers(init?.headers);
    if (csrfToken && method !== 'GET') headers.set('X-CSRF-Token', csrfToken);
    let response: Response;
    let body: unknown = null;
    try {
      response = await fetch(`${settings.apiBase}${path}`, {
        ...init,
        headers,
        signal: AbortSignal.timeout(method === 'GET' ? READ_TIMEOUT_MS : WRITE_TIMEOUT_MS),
      });
    } catch {
      throw new ApiError(UNREACHABLE, 0);
    }
    try {
      body = await response.json();
    } catch {
      // A proxy or host error page rather than the API
    }
    if (!response.ok) {
      if (response.status === 401 && path !== '/api/auth/login') window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
      if (!body || typeof body !== 'object') throw new ApiError(UNREACHABLE, response.status);
      const detail =
        'detail' in body && typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`;
      const code = 'code' in body ? String(body.code) : undefined;
      throw new ApiError(detail, response.status, code);
    }
    if (body === null) throw new ApiError(UNREACHABLE, response.status);
    return body as T;
  };
}

const request = createRequest(config);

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
