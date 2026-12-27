import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';

import { ApiError, createRequest, TIMED_OUT, UNREACHABLE } from '../src/api.ts';
import data from '../src/demo/data.json' with { type: 'json' };
import { resolveConfig } from '../src/mode.ts';

const vercel = { VITE_STATIC: 'true' };
const demo = createRequest(resolveConfig(vercel, ''));
const live = createRequest(resolveConfig({ VITE_STATIC: 'true', VITE_API_URL: '/' }, '?mode=live'));
let calls: string[] = [];

function network(reply: () => Response | Promise<Response>) {
  globalThis.fetch = (async (input: unknown) => {
    calls.push(String(input));
    return reply();
  }) as typeof fetch;
}

beforeEach(() => {
  calls = [];
  network(() => {
    throw new TypeError('offline');
  });
});

test('a static deployment opens on the demo and offers live only with a backend', () => {
  assert.deepEqual([resolveConfig(vercel, '').mode, resolveConfig(vercel, '').liveAvailable], ['demo', false]);
  assert.equal(resolveConfig(vercel, '?mode=live').mode, 'demo');
  const configured = resolveConfig({ ...vercel, VITE_API_URL: '/' }, '');
  assert.deepEqual([configured.mode, configured.liveAvailable, configured.apiBase], ['demo', true, '']);
});

test('a dashboard served by the backend opens live, as before', () => {
  assert.equal(resolveConfig({}, '').mode, 'live');
  assert.equal(resolveConfig({}, '?mode=demo').mode, 'demo');
});

test('every dashboard view works in the demo without a single network call', async () => {
  const tracked = await demo<{ packages: { package_name: string; score: number | null }[] }>('/api/tracked');
  assert.ok(tracked.packages.length >= 10);
  for (const path of ['/api/projects', '/api/status', '/api/dataset/summary', '/api/research/summary',
    '/api/auth/session']) {
    assert.ok(await demo(path), path);
  }
  for (const { package_name: name, score } of tracked.packages) {
    if (score === null) continue;
    const report = await demo<{ score: number; summary: string }>(`/api/package/${name}/latest`);
    assert.equal(report.score, score);
    assert.match(report.summary, /^SAMPLE DATA/);
    const history = await demo<{ snapshots: unknown[] }>(`/api/history/${name}`);
    assert.ok(history.snapshots.length >= 2, name);
    await demo(`/api/discussion-history/${name}`);
  }
  assert.deepEqual(calls, []);
});

test('sample data covers every risk band and cannot pass for real projects', () => {
  const scores = data.tracked.flatMap((row) => (row.score === null ? [] : [row.score]));
  assert.ok(scores.some((s) => s >= 60) && scores.some((s) => s >= 30 && s < 60) && scores.some((s) => s < 30));
  assert.ok(data.tracked.every((row) => row.package_name.startsWith('demo-')));
  const links = JSON.stringify(data).match(/https?:\/\/[^"#\s]+/g) ?? [];
  assert.ok(links.length > 0 && links.every((link) => link.startsWith('https://example.com/sample/')));
  assert.ok(Object.values(data.investigations).flat().every((a) => a.assessment.startsWith('SAMPLE')));
});

test('the demo cannot be changed and runs no live operation', async () => {
  for (const [method, path] of [['POST', '/api/package/demo-http-client/check'],
    ['POST', '/api/package/demo-http-client/discussions'], ['POST', '/api/tracked/x'],
    ['DELETE', '/api/tracked/demo-http-client'], ['POST', '/api/auth/login']]) {
    await assert.rejects(demo(path, { method }), (e: ApiError) => e.status === 403);
  }
  assert.deepEqual(calls, []);
});

test('demo callers cannot alter the bundled data', async () => {
  const first = await demo<{ packages: unknown[] }>('/api/tracked');
  first.packages.length = 0;
  assert.ok((await demo<{ packages: unknown[] }>('/api/tracked')).packages.length > 0);
});

test('an offline backend gives a clear error and never sample data', async () => {
  await assert.rejects(live('/api/tracked'), (e: ApiError) => e.status === 0 && e.message === UNREACHABLE);
  assert.deepEqual(calls, ['/api/tracked']);
});

test('a host error page or a missing rewrite is reported, not rendered as data', async () => {
  for (const status of [200, 404, 502, 504]) {
    network(() => new Response('<html>Service waking up</html>', { status }));
    await assert.rejects(live('/api/tracked'), (e: ApiError) => e.message === UNREACHABLE && e.status === status);
  }
});

test('quota and rate-limit messages from the server are shown as sent', async () => {
  network(() => Response.json({ detail: 'You have used your 3 live checks.' }, { status: 429 }));
  await assert.rejects(live('/api/package/x/check', { method: 'POST' }),
    (e: ApiError) => e.status === 429 && e.message === 'You have used your 3 live checks.');
  network(() => Response.json({ detail: 'GitHub is busy.', code: 'github_rate_limited' }, { status: 503 }));
  await assert.rejects(live('/api/tracked'), (e: ApiError) => e.code === 'github_rate_limited');
});

test('live requests carry a timeout', async () => {
  let signal: AbortSignal | null | undefined;
  globalThis.fetch = (async (_: unknown, init?: RequestInit) => {
    signal = init?.signal;
    return Response.json({});
  }) as typeof fetch;
  await live('/api/status');
  assert.ok(signal instanceof AbortSignal);
});

test('a used-up allowance keeps the server\'s reset time', async () => {
  network(() => Response.json({ detail: 'Used up.', code: 'app_quota', reset_at: '2027-01-01T00:00:00+00:00' }, { status: 429 }));
  await assert.rejects(live('/api/package/x/discussions', { method: 'POST' }),
    (e: ApiError) => e.code === 'app_quota' && e.resetAt === '2027-01-01T00:00:00+00:00');
});

test('a cut-off investigation is reported as timed out, never as a result', async () => {
  network(() => new Response('<html>FUNCTION_INVOCATION_TIMEOUT</html>', { status: 504 }));
  await assert.rejects(live('/api/package/x/discussions', { method: 'POST' }),
    (e: ApiError) => e.code === 'investigation_timeout' && e.message === TIMED_OUT);
});

test('a failed live investigation returns no sample data', async () => {
  network(() => Response.json({ detail: 'Unavailable.', code: 'provider_unavailable' }, { status: 502 }));
  await assert.rejects(live('/api/package/demo-legacy-sdk/discussions', { method: 'POST' }),
    (e: ApiError) => e.code === 'provider_unavailable');
});
