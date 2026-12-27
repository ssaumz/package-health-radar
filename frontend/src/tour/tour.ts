import type { ReportTab, View } from '../route.ts';

export type TourStep = {
  id: 'search' | 'score' | 'investigation' | 'overview' | 'projects' | 'finish';
  view: View;
  /** Set when the step needs a report open, on this tab. */
  tab?: ReportTab;
  /** Value of the data-tour attribute to highlight. */
  target: string;
  title: string;
  body: string;
};

const STEPS: TourStep[] = [
  {
    id: 'search',
    view: 'overview',
    target: 'search',
    title: 'Start with a package',
    body: 'Look one up before you rely on it. Its report shows how well it is being maintained.',
  },
  {
    id: 'score',
    view: 'overview',
    tab: 'signals',
    target: 'signals',
    title: 'See how the score adds up',
    body: 'Each signal shows the points it added and links to its source. The rules are fixed, and no AI is involved in the score.',
  },
  {
    id: 'investigation',
    view: 'overview',
    tab: 'investigation',
    target: 'investigation',
    title: 'Read what people have said',
    body: 'An optional AI investigation reads public issues. A quote appears only if it matches its source word for word.',
  },
  {
    id: 'overview',
    view: 'overview',
    target: 'summary',
    title: 'See what needs review',
    body: 'Each dot is a tracked package, placed by its score. The watchlist below groups them by risk and can be filtered.',
  },
  {
    id: 'projects',
    view: 'projects',
    target: 'projects',
    title: 'Find the exposed project',
    body: 'Packages are grouped by the requirements.txt or pyproject.toml they came from.',
  },
  {
    id: 'finish',
    view: 'overview',
    target: 'help',
    title: 'Now have a look around',
    body: 'Choose Check real packages at the top for actual results. This menu has Take the tour if you want to see it again.',
  },
];

/** The report steps need a checked package to open, so they are left out when there is none. */
export function tourSteps(hasReport: boolean): TourStep[] {
  return STEPS.filter((step) => !step.tab || hasReport);
}

/* ------------------------------------------------------------- Remembering */

const DONE_KEY = 'radar.tour.done';
const PENDING_KEY = 'radar.tour.pending';
type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

/** Storage can be blocked; the tour then simply shows again next time. */
function attempt<T>(action: () => T, fallback: T): T {
  try {
    return action();
  } catch {
    return fallback;
  }
}

export const tourDone = (local: Store) => attempt(() => local.getItem(DONE_KEY) === '1', false);
export const markTourDone = (local: Store) => attempt(() => local.setItem(DONE_KEY, '1'), undefined);

/** Ask for the tour on arrival in the app. Survives the reload that switching mode causes. */
export function requestTour(local: Store, session: Store): void {
  if (!tourDone(local)) attempt(() => session.setItem(PENDING_KEY, '1'), undefined);
}

export function takeTourRequest(session: Store): boolean {
  return attempt(() => {
    const pending = session.getItem(PENDING_KEY) === '1';
    session.removeItem(PENDING_KEY);
    return pending;
  }, false);
}

/* ---------------------------------------------------------------- Placement */

export type Box = { top: number; left: number; width: number; height: number };
export type Size = { width: number; height: number };
export type Placement = { hole: Box | null; card: { top: number; left: number } | 'docked' | 'centered' };

const GAP = 16;
const EDGE = 16;
const PAD = 8;
const MIN_HOLE = 96;
export const DOCK_WIDTH = 720;

const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

/** Where the highlight and the card go. A target taller than the screen is highlighted in part. */
export function placeTour(target: Box | null, card: Size, viewport: Size): Placement {
  const docked = viewport.width < DOCK_WIDTH;
  if (!target) return { hole: null, card: docked ? 'docked' : 'centered' };

  const top = clamp(target.top - PAD, 0, viewport.height);
  const left = clamp(target.left - PAD, 0, viewport.width);
  const right = clamp(target.left + target.width + PAD, 0, viewport.width);
  const bottom = clamp(target.top + target.height + PAD, 0, viewport.height);
  const hole = { top, left, width: right - left, height: bottom - top };
  if (hole.width < 8 || hole.height < 8) return { hole: null, card: docked ? 'docked' : 'centered' };

  if (docked) {
    const limit = viewport.height - card.height - GAP;
    hole.height = Math.min(hole.height, Math.max(MIN_HOLE, limit - top));
    return top > limit - 40 ? { hole: null, card: 'docked' } : { hole, card: 'docked' };
  }

  const besideTop = clamp(top, EDGE, viewport.height - card.height - EDGE);
  if (viewport.width - right >= card.width + GAP + EDGE) return { hole, card: { top: besideTop, left: right + GAP } };
  if (left >= card.width + GAP + EDGE) return { hole, card: { top: besideTop, left: left - GAP - card.width } };

  const alongLeft = clamp(left, EDGE, viewport.width - card.width - EDGE);
  const roomBelow = viewport.height - card.height - GAP - EDGE;
  if (roomBelow - top >= MIN_HOLE) {
    hole.height = Math.min(hole.height, roomBelow - top);
    return { hole, card: { top: top + hole.height + GAP, left: alongLeft } };
  }
  return { hole, card: { top: Math.max(EDGE, top - GAP - card.height), left: alongLeft } };
}
