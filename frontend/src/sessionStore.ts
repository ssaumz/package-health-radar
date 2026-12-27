import type { DiscussionAnalysis, HistorySnapshot, PackageReport } from './types.ts';

/**
 * A visitor's results are never saved on the server. These are kept in this browser tab
 * only (sessionStorage), and are gone when it is closed.
 */
const CHECKS = 'radar.session.checks';
const RUNS = 'radar.session.investigations';
const MAX_PACKAGES = 8;
const MAX_EACH = 10;

type Store = Pick<Storage, 'getItem' | 'setItem'>;
/** Newest package first; newest result first within it. */
type Saved<T> = [string, T[]][];

const tab = (): Store | undefined => {
  try {
    return window.sessionStorage;
  } catch {
    return undefined;
  }
};

function read<T>(store: Store | undefined, key: string): Saved<T> {
  try {
    const value: unknown = JSON.parse(store?.getItem(key) ?? '[]');
    return Array.isArray(value) ? (value as Saved<T>) : [];
  } catch {
    return [];
  }
}

function add<T>(store: Store | undefined, key: string, name: string, item: T): void {
  const all = read<T>(store, key);
  const id = name.toLowerCase();
  const items = all.find(([entry]) => entry === id)?.[1] ?? [];
  const next: Saved<T> = [[id, [item, ...items].slice(0, MAX_EACH)], ...all.filter(([entry]) => entry !== id)];
  try {
    store?.setItem(key, JSON.stringify(next.slice(0, MAX_PACKAGES)));
  } catch {
    // Storage is full or blocked: the result is still on screen.
  }
}

const list = <T>(store: Store | undefined, key: string, name: string): T[] =>
  read<T>(store, key).find(([entry]) => entry === name.toLowerCase())?.[1] ?? [];

export const saveCheck = (report: PackageReport, store = tab()) => add(store, CHECKS, report.name, report);

export const recentChecks = (store = tab()): PackageReport[] =>
  read<PackageReport>(store, CHECKS).map(([, reports]) => reports[0]);

/** Oldest first, as the chart and table expect. */
export const sessionHistory = (name: string, store = tab()): HistorySnapshot[] =>
  list<PackageReport>(store, CHECKS, name)
    .map(({ score, level, checked_at }) => ({ score, level, checked_at }))
    .reverse();

export const saveInvestigation = (name: string, result: DiscussionAnalysis, store = tab()) =>
  add(store, RUNS, name, result);

export const sessionInvestigations = (name: string, store = tab()) => list<DiscussionAnalysis>(store, RUNS, name);
