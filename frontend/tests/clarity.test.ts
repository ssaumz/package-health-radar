import assert from 'node:assert/strict';
import { test } from 'node:test';

import data from '../src/demo/data.json' with { type: 'json' };
import rows from '../src/scoreRules.json' with { type: 'json' };
import { SCORE_RULES } from '../src/scoring.ts';
import { recentChecks, saveCheck, saveInvestigation, sessionHistory, sessionInvestigations } from '../src/sessionStore.ts';
import type { DiscussionAnalysis, PackageReport } from '../src/types.ts';

function memory() {
  const values = new Map<string, string>();
  return { getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => void values.set(key, value) };
}
const check = (name: string, score: number, day: number) =>
  ({ name, score, level: 'x', checked_at: `2026-01-0${day}T00:00:00Z` }) as PackageReport;

test('session history keeps each check, oldest first, without mixing packages', () => {
  const store = memory();
  saveCheck(check('Pandas', 10, 1), store);
  saveCheck(check('flask', 20, 2), store);
  saveCheck(check('pandas', 30, 3), store);
  assert.deepEqual(sessionHistory('PANDAS', store).map((row) => row.score), [10, 30]);
  assert.deepEqual(recentChecks(store).map((report) => report.score), [30, 20]);
  assert.deepEqual(sessionHistory('django', store), []);
});

test('session history is bounded', () => {
  const store = memory();
  for (let i = 0; i < 30; i += 1) saveCheck(check(`p${i}`, i, 1), store);
  for (let i = 0; i < 30; i += 1) saveCheck(check('same', i, 1), store);
  assert.equal(recentChecks(store).length, 8);
  assert.equal(sessionHistory('same', store).length, 10);
});

test('broken or blocked storage never breaks a result', () => {
  const broken = { getItem: () => '{not json', setItem: () => { throw new Error('full'); } };
  saveCheck(check('a', 1, 1), broken);
  saveInvestigation('a', {} as DiscussionAnalysis, broken);
  assert.deepEqual(sessionHistory('a', broken), []);
  assert.deepEqual(sessionInvestigations('a', undefined), []);
});

test('the score table shows the same points as the short rules on the landing page', () => {
  assert.deepEqual(
    [...rows.map((row) => row.points)].sort((a, b) => a - b),
    SCORE_RULES.flatMap((rule) => rule.points).sort((a, b) => a - b),
  );
});

test('every sample investigation has a readable report', () => {
  for (const analyses of Object.values(data.investigations)) {
    for (const analysis of analyses) {
      assert.ok(analysis.report.headline && analysis.report.summary && analysis.report.action && analysis.report.reason);
    }
  }
});
