import type { PackageReport, ProjectResponse, TrackedPackage } from './types';

async function request<T>(path: string): Promise<T> {
  const response = await fetch(path);
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail ?? `Request failed (${response.status})`);
  return body as T;
}

export const getTracked = () => request<{ packages: TrackedPackage[] }>('/api/tracked');
export const getProjects = () => request<ProjectResponse>('/api/projects');
export const getReport = (name: string) => request<PackageReport>(`/api/package/${encodeURIComponent(name)}`);
