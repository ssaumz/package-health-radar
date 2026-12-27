import assert from 'node:assert/strict';
import { test } from 'node:test';

import data from '../src/demo/data.json' with { type: 'json' };
import { buildPortfolio, headline, mostNotable, summarizeRisk } from '../src/portfolio.ts';
import { sampleSource, sourceKey } from '../src/demo/sources.ts';
import { parseRoute, reportHash, viewHash } from '../src/route.ts';
import { SCORE_RULES, scoreSum } from '../src/scoring.ts';
import { DOCK_WIDTH, markTourDone, placeTour, requestTour, takeTourRequest, tourDone, tourSteps } from '../src/tour/tour.ts';

function memoryStore() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => void items.set(key, value),
    removeItem: (key: string) => void items.delete(key),
  };
}

test('the landing page is the default, and its section links do not open the app', () => {
  for (const hash of ['', '#', '#/', '#features', '#how-it-works', '#/unknown', '#/app/unknown']) {
    assert.deepEqual(parseRoute(hash), { page: 'landing' }, hash);
  }
});

test('every app view has an address that leads back to it', () => {
  for (const view of ['overview', 'projects', 'research'] as const) {
    assert.deepEqual(parseRoute(viewHash(view)), { page: 'app', view });
  }
});

test('a report has its own address, on the view it was opened from', () => {
  for (const view of ['overview', 'projects', 'research'] as const) {
    for (const tab of ['signals', 'history', 'investigation'] as const) {
      for (const open of [{ name: 'demo-legacy-sdk', tab }, { name: 'zope.interface', tab, source: 'issue-41' }]) {
        assert.deepEqual(parseRoute(reportHash(open, view)), { page: 'app', view, open });
      }
    }
  }
  for (const hash of ['#/app/package/', '#/app/package/a%2Fb', '#/app/package/a/other', '#/app/package/../x/y']) {
    assert.deepEqual(parseRoute(hash), { page: 'landing' }, hash);
  }
});

test('the points shown always explain the score', () => {
  const allowed = SCORE_RULES.flatMap((rule) => rule.points);
  for (const report of Object.values(data.reports)) {
    const sum = scoreSum(report.signals, report.score);
    assert.ok(sum, report.name);
    assert.ok(sum.parts.every((points) => allowed.includes(points)), report.name);
  }
  assert.deepEqual(scoreSum(data.reports['demo-flask-plugin'].signals, 60), { parts: [40, 20], total: 60 });
  assert.equal(scoreSum(data.reports['demo-legacy-sdk'].signals, 100)?.total, 155);
});

test('no sum is shown when points are missing or do not match', () => {
  const signals = data.reports['demo-flask-plugin'].signals;
  assert.equal(scoreSum(signals.map(({ points: _, ...rest }) => rest), 60), null, 'saved before points existed');
  assert.equal(scoreSum(signals, 45), null);
});

test('every evidence link in the demo opens a sample page inside the app', () => {
  for (const [name, report] of Object.entries(data.reports)) {
    for (const link of [...report.evidence.map((item) => item.url), report.repository]) {
      assert.ok(sampleSource(name, sourceKey(link)), `${name} ${link}`);
    }
  }
  for (const [name, analyses] of Object.entries(data.investigations)) {
    for (const finding of analyses.flatMap((item) => item.findings)) {
      const page = sampleSource(name, sourceKey(finding.source_url));
      assert.ok(page?.thread?.text.includes(finding.quote), `${name}: the quote is in its source`);
    }
  }
  assert.equal(sampleSource('demo-legacy-sdk', 'constructor'), null);
});

test('every sample shown on the landing page has a report, history and quote behind its link', () => {
  assert.ok(data.reports['demo-flask-plugin'].signals.some((signal) => signal.effect === 'raises'));
  assert.ok(data.history['demo-legacy-sdk'].length >= 3);
  const [finding] = data.investigations['demo-legacy-sdk'][0].findings;
  assert.ok(finding.quote && finding.source_title);
});

test('the backend dashboard address opens the app but can still reach the landing page', () => {
  assert.deepEqual(parseRoute('', '/dashboard'), { page: 'app', view: 'overview' });
  assert.deepEqual(parseRoute('#/', '/dashboard'), { page: 'landing' });
});

test('the tour is offered once, and remembered after it ends', () => {
  const local = memoryStore();
  const session = memoryStore();
  requestTour(local, session);
  assert.equal(takeTourRequest(session), true);
  assert.equal(takeTourRequest(session), false, 'a request is used only once');
  markTourDone(local);
  assert.equal(tourDone(local), true);
  requestTour(local, session);
  assert.equal(takeTourRequest(session), false);
});

test('blocked storage never breaks the demo', () => {
  const blocked = {
    getItem: () => { throw new Error('denied'); },
    setItem: () => { throw new Error('denied'); },
    removeItem: () => { throw new Error('denied'); },
  };
  requestTour(blocked, blocked);
  markTourDone(blocked);
  assert.equal(tourDone(blocked), false);
  assert.equal(takeTourRequest(blocked), false);
});

test('the tour is short, and leaves out the report steps when nothing can be opened', () => {
  assert.deepEqual(tourSteps(true).map((s) => s.id), ['search', 'score', 'investigation', 'overview', 'projects', 'finish']);
  assert.ok(!tourSteps(false).some((s) => s.tab));
  assert.ok(data.investigations['demo-legacy-sdk'][0].findings.length, 'the package the tour opens has a quote');
  assert.equal(mostNotable(data.tracked), 'demo-legacy-sdk');
  assert.equal(mostNotable(data.tracked.filter((row) => row.score === null)), null);
});

test('the tour card always fits on screen and never covers a target it points at', () => {
  const card = { width: 340, height: 220 };
  const targets = [
    { top: 60, left: 280, width: 1100, height: 330 },
    { top: 20, left: 280, width: 1100, height: 2400 },
    { top: 0, left: 760, width: 680, height: 900 },
    { top: 740, left: 16, width: 200, height: 32 },
    { top: 700, left: 280, width: 1100, height: 150 },
  ];
  for (const viewport of [{ width: 1440, height: 900 }, { width: 1024, height: 700 }]) {
    for (const target of targets) {
      const { hole, card: at } = placeTour(target, card, viewport);
      if (typeof at === 'string') continue;
      assert.ok(at.left >= 0 && at.top >= 0, 'top left');
      assert.ok(at.left + card.width <= viewport.width && at.top + card.height <= viewport.height, 'bottom right');
      const clear = !hole || at.left >= hole.left + hole.width || at.left + card.width <= hole.left
        || at.top >= hole.top + hole.height || at.top + card.height <= hole.top;
      assert.ok(clear, JSON.stringify({ viewport, target, hole, at }));
    }
  }
});

test('on small screens the card docks and the highlight stays above it', () => {
  const viewport = { width: 390, height: 844 };
  assert.ok(viewport.width < DOCK_WIDTH);
  const { hole, card } = placeTour({ top: 72, left: 20, width: 350, height: 1600 }, { width: 366, height: 220 }, viewport);
  assert.equal(card, 'docked');
  assert.ok(hole && hole.top + hole.height <= viewport.height - 220);
});

test('a missing or off-screen target gives a centered card and no highlight', () => {
  const card = { width: 340, height: 220 };
  const viewport = { width: 1440, height: 900 };
  assert.deepEqual(placeTour(null, card, viewport), { hole: null, card: 'centered' });
  assert.equal(placeTour({ top: 2000, left: 0, width: 100, height: 100 }, card, viewport).hole, null);
});

test('the overview headline and counts agree with the sample data', () => {
  const rows = buildPortfolio(data.tracked, data.projects);
  const risk = summarizeRisk(rows);
  assert.equal(risk.high + risk.medium + risk.low + risk.unchecked, risk.total);
  assert.equal(headline(risk), `${risk.high} packages need a closer look`);
  assert.equal(headline({ ...risk, high: 1 }), '1 package needs a closer look');
  assert.equal(headline({ ...risk, high: 0 }), 'Nothing needs a closer look');
  assert.equal(headline(summarizeRisk([])), 'No packages are tracked yet');
  assert.deepEqual(rows.find((r) => r.package_name === 'demo-http-client')?.projects.length, 2);
});
