import { useSyncExternalStore } from 'react';

export type View = 'overview' | 'projects' | 'research';
export type ReportTab = 'signals' | 'history' | 'investigation';
export type ReportLink = {
  name: string;
  tab: ReportTab;
  /** A sample evidence page shown inside the report. Demo only. */
  source?: string;
};
/** `open` is a package's report, shown on top of the view it was opened from. */
export type Route = { page: 'landing' } | { page: 'app'; view: View; open?: ReportLink };

const REPORT =
  /^#\/app(?:\/(projects|research))?\/package\/([A-Za-z0-9._-]+)(?:\/(history|investigation))?(?:\/source\/([a-z0-9-]+))?\/?$/;

/**
 * Routes live in the hash because the static host has no page rewrites. Anything that is
 * not an app route is the landing page, so its own "#section" anchors keep working.
 * The backend also serves this page at /dashboard, which opens the app directly.
 */
export function parseRoute(hash: string, pathname = '/'): Route {
  if (!hash && /\/dashboard\/?$/.test(pathname)) return { page: 'app', view: 'overview' };
  const report = hash.match(REPORT);
  if (report) {
    const open: ReportLink = { name: report[2], tab: (report[3] as ReportTab | undefined) ?? 'signals' };
    if (report[4]) open.source = report[4];
    return { page: 'app', view: (report[1] as View | undefined) ?? 'overview', open };
  }
  const match = hash.match(/^#\/app(?:\/(projects|research))?\/?$/);
  return match ? { page: 'app', view: (match[1] as View | undefined) ?? 'overview' } : { page: 'landing' };
}

export const LANDING_HASH = '#/';
export const viewHash = (view: View) => (view === 'overview' ? '#/app' : `#/app/${view}`);
export const reportHash = ({ name, tab, source }: ReportLink, view: View = 'overview') =>
  `${viewHash(view)}/package/${name}${tab === 'signals' ? '' : `/${tab}`}${source ? `/source/${source}` : ''}`;

/** Which entries this visit added, so closing can step back over them instead of adding more. */
type Trail = { report?: boolean; source?: boolean } | null;
const trail = () => window.history.state as Trail;

export function navigate(hash: string, { replace = false, state = null }: { replace?: boolean; state?: Trail } = {}) {
  if (window.location.hash === hash) return;
  window.history[replace ? 'replaceState' : 'pushState'](state, '', hash);
  window.dispatchEvent(new Event('hashchange'));
}

export const goTo = (view: View) => navigate(viewHash(view));

function current() {
  const route = parseRoute(window.location.hash, window.location.pathname);
  return route.page === 'app' ? route : { view: 'overview' as View, open: undefined };
}

/** Opens a report as a new history entry, so the browser's Back button closes it. */
export function openReport(name: string, tab: ReportTab = 'signals') {
  const { view, open } = current();
  navigate(reportHash({ name, tab }, view), open ? { replace: true, state: trail() } : { state: { report: true } });
}

/** Tabs replace the entry: Back leaves the report, not the tab. */
export function showTab(tab: ReportTab) {
  const { view, open } = current();
  if (open) navigate(reportHash({ name: open.name, tab }, view), { replace: true, state: trail() });
}

export function openSource(source: string) {
  const { view, open } = current();
  if (open) navigate(reportHash({ ...open, source }, view), { state: { report: trail()?.report, source: true } });
}

export function closeSource() {
  const { view, open } = current();
  if (trail()?.source) window.history.back();
  else if (open) navigate(reportHash({ name: open.name, tab: open.tab }, view), { replace: true });
}

export function closeReport() {
  const steps = trail();
  if (steps?.report) window.history.go(steps.source ? -2 : -1);
  else navigate(viewHash(current().view), { replace: true });
}

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange);
  return () => window.removeEventListener('hashchange', onChange);
}

export function useRoute(): Route {
  const key = useSyncExternalStore(subscribe, () => `${window.location.pathname}${window.location.hash}`);
  const at = key.indexOf('#');
  return at < 0 ? parseRoute('', key) : parseRoute(key.slice(at), key.slice(0, at));
}
