import { ArrowRight, Play, Plus, Trash2 } from 'lucide-react';
import type { Project, TrackedPackage } from '../types';
import { formatShortDate, scoreTier, type ScoreTier } from '../utils';
import { ScoreBadge, TierIcon } from './ScoreBadge';

const TIERS: { key: ScoreTier; label: string }[] = [
  { key: 'high', label: 'high' },
  { key: 'medium', label: 'some' },
  { key: 'low', label: 'few' },
  { key: 'unknown', label: 'unchecked' },
];

function summarize(deps: TrackedPackage[]) {
  const counts: Record<ScoreTier, number> = { high: 0, medium: 0, low: 0, unknown: 0 };
  let sum = 0;
  let checked = 0;
  for (const dep of deps) {
    counts[scoreTier(dep.score)] += 1;
    if (dep.score !== null) {
      sum += dep.score;
      checked += 1;
    }
  }
  return { counts, avg: checked ? Math.round(sum / checked) : null };
}

function HealthBar({ counts }: { counts: Record<ScoreTier, number> }) {
  const present = TIERS.filter((tier) => counts[tier.key] > 0);
  if (!present.length) return null;
  return (
    <div className="health">
      <div className="health-bar" role="img" aria-label={present.map((t) => `${counts[t.key]} ${t.label}`).join(', ')}>
        {present.map((tier) => (
          <span key={tier.key} className={tier.key} style={{ flex: counts[tier.key] }} />
        ))}
      </div>
      <div className="health-legend" aria-hidden="true">
        {present.map((tier) => (
          <span key={tier.key}>
            <TierIcon tier={tier.key} size={12} /> {counts[tier.key]} {tier.label}
          </span>
        ))}
      </div>
    </div>
  );
}

function DependencyList({ deps, onOpen }: { deps: TrackedPackage[]; onOpen: (name: string) => void }) {
  if (!deps.length) {
    return <p className="muted small">No dependencies in this project are tracked any more.</p>;
  }
  const sorted = [...deps].sort(
    (a, b) => (b.score ?? -1) - (a.score ?? -1) || a.package_name.localeCompare(b.package_name),
  );
  return (
    <ul className="dep-list" tabIndex={0} aria-label="Dependencies, highest risk first">
      {sorted.map((dep) => (
        <li key={dep.package_name}>
          <button type="button" onClick={() => onOpen(dep.package_name)}>
            <TierIcon tier={scoreTier(dep.score)} size={13} />
            <span className="dep-name">{dep.package_name}</span>
            <span className="dep-score">{dep.score ?? '—'}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function ProjectsView({
  canEdit,
  projects,
  unassigned,
  loading,
  failed,
  onOpenImport,
  onOpenPackage,
  onFilterInOverview,
  onCheckProject,
  onDeleteProject,
  batchActive,
}: {
  canEdit: boolean;
  projects: Project[];
  unassigned: TrackedPackage[];
  loading: boolean;
  failed: boolean;
  onOpenImport: () => void;
  onOpenPackage: (name: string) => void;
  onFilterInOverview: (projectName: string) => void;
  onCheckProject: (names: string[], label: string) => Promise<void>;
  onDeleteProject: (projectName: string) => Promise<void>;
  batchActive: boolean;
}) {
  const rest = summarize(unassigned);
  return (
    <div>
      <header className="page-header">
        <div>
          <h1>Projects</h1>
          <p>Dependencies grouped by the manifest they came from. Shared packages are checked once.</p>
        </div>
        {canEdit && (
          <div className="header-actions">
            <button className="btn btn-primary" onClick={onOpenImport}>
              <Plus size={14} /> Import manifest
            </button>
          </div>
        )}
      </header>

      {loading && !projects.length && !unassigned.length ? (
        <div className="projects-grid" aria-busy="true">
          <span className="skeleton block" />
          <span className="skeleton block" />
        </div>
      ) : projects.length ? (
        <div className="projects-grid">
          {projects.map((project) => {
            const { counts, avg } = summarize(project.dependencies);
            const total = project.dependencies.length;
            return (
              <article className="project-card" key={project.name}>
                <header>
                  <div>
                    <h2>{project.name}</h2>
                    <p>
                      {total} package{total === 1 ? '' : 's'} from <span className="mono">{project.source_filename}</span>,
                      imported {formatShortDate(project.imported_at)}
                    </p>
                  </div>
                  <div className="avg">
                    <ScoreBadge score={avg} title="Average heuristic score" />
                    <small>average</small>
                  </div>
                </header>
                <HealthBar counts={counts} />
                <DependencyList deps={project.dependencies} onOpen={onOpenPackage} />
                <footer>
                  {canEdit && <button
                    type="button"
                    className="btn btn-sm"
                    disabled={batchActive || total === 0}
                    onClick={() =>
                      void onCheckProject(
                        project.dependencies.map((d) => d.package_name),
                        project.name,
                      )
                    }
                  >
                    <Play size={12} /> Check project
                  </button>}
                  <button type="button" className="btn btn-sm btn-ghost" onClick={() => onFilterInOverview(project.name)}>
                    View in watchlist <ArrowRight size={12} />
                  </button>
                  {canEdit && <button
                    type="button"
                    className="btn btn-sm btn-icon btn-ghost btn-danger push"
                    title="Delete project group (packages stay in the watchlist)"
                    aria-label={`Delete project group ${project.name}; packages stay in the watchlist`}
                    onClick={() => void onDeleteProject(project.name)}
                  >
                    <Trash2 size={14} />
                  </button>}
                </footer>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="empty-state framed">
          <strong>{failed ? 'Projects not loaded' : 'No projects imported yet'}</strong>
          <p>
            {failed
              ? 'Check that the server is running, then use Retry above.'
              : canEdit
                ? 'Import a requirements.txt or pyproject.toml to see health for each codebase. Nothing gets installed.'
                : 'The owner has not imported any manifests yet.'}
          </p>
        </div>
      )}

      {unassigned.length > 0 && (
        <section className="unassigned" aria-labelledby="unassigned-title">
          <header>
            <div>
              <h2 id="unassigned-title">Unassigned packages</h2>
              <p>
                {unassigned.length} tracked package{unassigned.length === 1 ? '' : 's'} not linked to any imported
                manifest.
              </p>
            </div>
            <div className="header-actions">
              {canEdit && <button
                type="button"
                className="btn btn-sm"
                disabled={batchActive}
                onClick={() =>
                  void onCheckProject(
                    unassigned.map((d) => d.package_name),
                    'unassigned packages',
                  )
                }
              >
                <Play size={12} /> Check all
              </button>}
              <button type="button" className="btn btn-sm btn-ghost" onClick={() => onFilterInOverview('__unassigned__')}>
                View in watchlist <ArrowRight size={12} />
              </button>
            </div>
          </header>
          <HealthBar counts={rest.counts} />
          <DependencyList deps={unassigned} onOpen={onOpenPackage} />
        </section>
      )}
    </div>
  );
}
