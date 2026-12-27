import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, getLatestReport, UNREACHABLE } from './api';
import { config } from './mode';
import { recentChecks } from './sessionStore';
import type { PackageReport } from './types';

const RECENT_LIMIT = 5;
const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();

export type OpenReport = {
  name: string;
  report: PackageReport | null;
  loading: boolean;
  error: string;
  /** The server answered, and has no saved check for this package. */
  missing: boolean;
};

/** No saved report, as opposed to a server that could not be reached. */
export const isMissing = (issue: unknown) =>
  issue instanceof ApiError && issue.status === 404 && issue.message !== UNREACHABLE;

/**
 * The report named in the address, and the live checks made during this visit. A visitor's
 * checks are not saved on the server, so this is the only place they can be reopened from.
 * Opening a report only ever reads saved data: an address must never spend quota.
 */
export function useReport(name: string | undefined) {
  const [state, setState] = useState<OpenReport | null>(null);
  // Checks made earlier in this tab survive a reload; the demo has none.
  const [recent, setRecent] = useState<PackageReport[]>(() =>
    config.mode === 'live' ? recentChecks().slice(0, RECENT_LIMIT) : [],
  );
  const recentRef = useRef<PackageReport[]>(recent);
  const primed = useRef<PackageReport | null>(null);

  const keep = useCallback((next: PackageReport[]) => {
    recentRef.current = next;
    setRecent(next);
  }, []);
  const remember = useCallback(
    (report: PackageReport) =>
      keep([report, ...recentRef.current.filter((item) => !same(item.name, report.name))].slice(0, RECENT_LIMIT)),
    [keep],
  );
  const forget = useCallback(
    (gone: string) => keep(recentRef.current.filter((item) => !same(item.name, gone))),
    [keep],
  );
  /** Hand over a report that is already loaded, just before opening its address. */
  const prime = useCallback((report: PackageReport) => {
    primed.current = report;
  }, []);
  const update = useCallback(
    (target: string, change: Partial<OpenReport>) =>
      setState((now) => (now && same(now.name, target) ? { ...now, ...change } : now)),
    [],
  );

  useEffect(() => {
    if (!name) return;
    const ready = [primed.current, ...recentRef.current].find((item) => item && same(item.name, name));
    primed.current = null;
    if (ready) {
      setState({ name, report: ready, loading: false, error: '', missing: false });
      return;
    }
    let cancelled = false;
    setState({ name, report: null, loading: true, error: '', missing: false });
    getLatestReport(name)
      .then((report) => !cancelled && update(name, { report, loading: false }))
      .catch((issue: unknown) => {
        if (cancelled) return;
        const missing = isMissing(issue);
        update(name, {
          loading: false,
          missing,
          error: missing ? '' : issue instanceof Error ? issue.message : 'The report could not be loaded.',
        });
      });
    return () => {
      cancelled = true;
    };
  }, [name, update]);

  const open: OpenReport | null = !name
    ? null
    : state && same(state.name, name)
      ? state
      : { name, report: null, loading: true, error: '', missing: false };
  return { open, update, recent, remember, forget, prime };
}
