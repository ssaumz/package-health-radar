import data from './data.json' with { type: 'json' };

/** Answers the dashboard's read requests from bundled sample data. Never touches the network. */
export function demoResponse(path: string, method: string): { status: number; body: unknown } {
  const readOnly = { status: 403, body: { detail: 'The demo shows sample data and cannot be changed.' } };
  if (method !== 'GET') return readOnly;
  const url = path.split('?')[0];
  const match = url.match(/^\/api\/(package|history|discussion-history)\/([^/]+)(\/latest)?$/);
  if (match) {
    const [, kind, encoded] = match;
    const name = decodeURIComponent(encoded);
    if (kind === 'history') {
      return { status: 200, body: { package: name, snapshots: lookup(data.history, name) ?? [] } };
    }
    if (kind === 'discussion-history') {
      return { status: 200, body: { package: name, analyses: lookup(data.investigations, name) ?? [] } };
    }
    const report = lookup(data.reports, name);
    return report
      ? { status: 200, body: report }
      : { status: 404, body: { detail: 'The demo has no sample report for this package.' } };
  }
  const routes: Record<string, unknown> = {
    '/api/tracked': { packages: data.tracked, checks_run_while_server_is_on: false },
    '/api/projects': { projects: data.projects, unassigned_packages: data.unassigned },
    '/api/status': data.status,
    '/api/dataset/summary': data.dataset,
    '/api/research/summary': data.research,
    '/api/auth/session': { configured: false, authenticated: false, demo: false, csrf_token: null, quota: null },
  };
  return url in routes ? { status: 200, body: routes[url] } : readOnly;
}

function lookup<T>(table: Record<string, T>, name: string): T | undefined {
  return Object.prototype.hasOwnProperty.call(table, name) ? table[name] : undefined;
}
