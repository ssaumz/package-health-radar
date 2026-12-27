import type { Project, TrackedPackage } from './types.ts';

/** A jump this large raises an alert, whatever the score. */
export const SHARP_RISE = 20;
export const roseSharply = (row: TrackedPackage) => (row.score_delta ?? 0) >= SHARP_RISE;

export type PortfolioRow = TrackedPackage & { projects: string[] };

/** Tracked packages with the projects each belongs to. */
export function buildPortfolio(tracked: TrackedPackage[], projects: Project[]): PortfolioRow[] {
  const memberships = new Map<string, string[]>();
  for (const project of projects) {
    for (const dep of project.dependencies) {
      const key = dep.package_name.toLowerCase();
      const names = memberships.get(key) ?? [];
      if (!names.includes(project.name)) names.push(project.name);
      memberships.set(key, names);
    }
  }
  return tracked.map((pkg) => ({ ...pkg, projects: memberships.get(pkg.package_name.toLowerCase()) ?? [] }));
}

export function summarizeRisk(rows: TrackedPackage[]) {
  const scores = rows.flatMap((row) => (row.score === null ? [] : [row.score]));
  return {
    total: rows.length,
    checked: scores.length,
    unchecked: rows.length - scores.length,
    high: scores.filter((score) => score >= 60).length,
    medium: scores.filter((score) => score >= 30 && score < 60).length,
    low: scores.filter((score) => score < 30).length,
    rises: rows.filter(roseSharply).length,
    average: scores.length ? Math.round(scores.reduce((sum, score) => sum + score, 0) / scores.length) : null,
  };
}

export type RiskSummary = ReturnType<typeof summarizeRisk>;

/** The one sentence the overview leads with. */
export function headline(risk: RiskSummary): string {
  if (!risk.total) return 'No packages are tracked yet';
  if (!risk.checked) return 'Waiting for the first checks';
  if (!risk.high) return 'Nothing needs a closer look';
  return risk.high === 1 ? '1 package needs a closer look' : `${risk.high} packages need a closer look`;
}

export function riskiestFirst(a: TrackedPackage, b: TrackedPackage): number {
  return (b.score ?? -1) - (a.score ?? -1) || a.package_name.localeCompare(b.package_name);
}

/** The checked package with the most to show, used by the tour. */
export function mostNotable(rows: TrackedPackage[]): string | null {
  return [...rows].filter((row) => row.score !== null).sort(riskiestFirst)[0]?.package_name ?? null;
}
