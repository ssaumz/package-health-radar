import type { PackageSignal } from './types.ts';

/** The rules in app/scoring.py, in words. The server does the scoring; this only explains it. */
export const SCORE_RULES: { sign: string; points: number[]; note: string }[] = [
  { sign: 'Archived on GitHub, or marked inactive on PyPI', points: [60], note: 'Either one adds the same points.' },
  { sign: 'No recent GitHub release', points: [25, 40], note: '25 after one year, 40 after two.' },
  { sign: 'Few commits in the last year', points: [8, 20, 35], note: '8 below twenty, 20 below five, 35 for none.' },
  { sign: 'Pull requests left waiting', points: [12], note: 'At least three, and a quarter of those open, untouched for 90 days.' },
  { sign: 'Issues left unanswered', points: [8], note: 'At least three, and a fifth of those open, untouched for 90 days.' },
];

/** "25 or 40", "8, 20 or 35" */
export const pointsText = (points: number[]) =>
  points.length < 2 ? String(points[0]) : `${points.slice(0, -1).join(', ')} or ${points[points.length - 1]}`;

/**
 * The points behind a score. Null when they are not known, as in reports saved before points
 * were recorded, or do not explain the score: a wrong sum would be worse than none.
 */
export function scoreSum(signals: PackageSignal[], score: number): { parts: number[]; total: number } | null {
  if (signals.some((signal) => typeof signal.points !== 'number')) return null;
  const parts = signals.map((signal) => signal.points ?? 0).filter((points) => points > 0);
  const total = parts.reduce((sum, points) => sum + points, 0);
  return Math.min(100, total) === score ? { parts, total } : null;
}
