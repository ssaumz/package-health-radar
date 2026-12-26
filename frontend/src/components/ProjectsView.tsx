import { ArrowRight, FileCode2, FolderKanban, Play, Plus, Trash2 } from 'lucide-react';
import type { Project, TrackedPackage } from '../types';
import { formatShortDate, scoreTier } from '../utils';

function healthCounts(deps: TrackedPackage[]) {
  let high = 0;
  let medium = 0;
  let low = 0;
  let unknown = 0;
  let sum = 0;
  let checked = 0;
  for (const dep of deps) {
    if (dep.score === null) {
      unknown += 1;
    } else {
      sum += dep.score;
      checked += 1;
      if (dep.score >= 60) high += 1;
      else if (dep.score >= 30) medium += 1;
      else low += 1;
    }
  }
  return { high, medium, low, unknown, total: deps.length, avg: checked ? Math.round(sum / checked) : null };
}

export function ProjectsView({
  projects,
  unassigned,
  onOpenImport,
  onOpenPackage,
  onFilterInOverview,
  onCheckProject,
  onDeleteProject,
  batchActive,
}: {
  projects: Project[];
  unassigned: TrackedPackage[];
  onOpenImport: () => void;
  onOpenPackage: (name: string) => void;
  onFilterInOverview: (projectName: string) => void;
  onCheckProject: (names: string[], label: string) => Promise<void>;
  onDeleteProject: (projectName: string) => Promise<void>;
  batchActive: boolean;
}) {
  return (
    <div>
      <header className="page-header">
        <div>
          <p className="eyebrow">
            DEPENDENCY INTELLIGENCE <span>/</span> PROJECTS
          </p>
          <h1>Project groups</h1>
          <p className="subtitle">
            Imported manifests keep dependencies organized per repository while sharing one deduplicated watchlist.
          </p>
        </div>
        <div className="header-actions">
          <button className="btn btn-primary" onClick={onOpenImport}>
            <Plus size={15} /> Import manifest
          </button>
        </div>
      </header>

      <div className="projects-grid">
        {projects.map((project) => {
          const stats = healthCounts(project.dependencies);
          return (
            <article className="project-card" key={project.name}>
              <div className="project-card-head">
                <div>
                  <h3>{project.name}</h3>
                  <div className="project-meta">
                    <FileCode2 size={12} /> <span>{project.source_filename}</span>
                    <span>·</span>
                    <span>Imported {formatShortDate(project.imported_at)}</span>
                  </div>
                </div>
                <span className={`score-chip ${stats.avg === null ? 'unknown' : scoreTier(stats.avg)}`} title="Average heuristic score">
                  {stats.avg ?? '—'}
                </span>
              </div>

              <div>
                <div className="health-bar" aria-label="Dependency health distribution">
                  {stats.high > 0 && <div className="health-seg high" style={{ flex: stats.high }} />}
                  {stats.medium > 0 && <div className="health-seg medium" style={{ flex: stats.medium }} />}
                  {stats.low > 0 && <div className="health-seg low" style={{ flex: stats.low }} />}
                  {stats.unknown > 0 && <div className="health-seg unknown" style={{ flex: stats.unknown }} />}
                </div>
                <div className="health-legend" style={{ marginTop: 8 }}>
                  <span><strong>{stats.total}</strong> total</span>
                  {stats.high > 0 && <span style={{ color: 'var(--danger)' }}><strong>{stats.high}</strong> high</span>}
                  {stats.medium > 0 && <span style={{ color: 'var(--warn)' }}><strong>{stats.medium}</strong> medium</span>}
                  <span style={{ color: 'var(--accent)' }}><strong>{stats.low}</strong> low</span>
                  {stats.unknown > 0 && <span><strong>{stats.unknown}</strong> unchecked</span>}
                </div>
              </div>

              <div className="project-dep-list">
                {project.dependencies.map((dep) => (
                  <button
                    type="button"
                    className="project-dep-chip"
                    key={dep.package_name}
                    onClick={() => onOpenPackage(dep.package_name)}
                  >
                    <span>{dep.package_name}</span>
                    <span className={`dep-mini-score ${scoreTier(dep.score)}`}>{dep.score ?? '—'}</span>
                  </button>
                ))}
              </div>

              <div className="project-card-foot">
                <div style={{ display: 'flex', gap: 6 }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-soft"
                    onClick={() => onFilterInOverview(project.name)}
                  >
                    Filter table <ArrowRight size={12} />
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={batchActive || project.dependencies.length === 0}
                    onClick={() =>
                      void onCheckProject(
                        project.dependencies.map((d) => d.package_name),
                        project.name,
                      )
                    }
                  >
                    <Play size={12} /> Check
                  </button>
                </div>
                <button
                  type="button"
                  className="btn btn-sm btn-danger-ghost"
                  title={`Remove project group ${project.name} (keeps tracked packages)`}
                  onClick={() => void onDeleteProject(project.name)}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </article>
          );
        })}

        {unassigned.length > 0 && (() => {
          const stats = healthCounts(unassigned);
          return (
            <article className="project-card" style={{ borderStyle: 'dashed' }}>
              <div className="project-card-head">
                <div>
                  <h3>Unassigned watchlist</h3>
                  <div className="project-meta">
                    <FolderKanban size={12} /> Starter or manually tracked packages not linked to an imported manifest
                  </div>
                </div>
                <span className={`score-chip ${stats.avg === null ? 'unknown' : scoreTier(stats.avg)}`}>
                  {stats.avg ?? '—'}
                </span>
              </div>

              <div className="health-bar">
                {stats.high > 0 && <div className="health-seg high" style={{ flex: stats.high }} />}
                {stats.medium > 0 && <div className="health-seg medium" style={{ flex: stats.medium }} />}
                {stats.low > 0 && <div className="health-seg low" style={{ flex: stats.low }} />}
                {stats.unknown > 0 && <div className="health-seg unknown" style={{ flex: stats.unknown }} />}
              </div>

              <div className="project-dep-list">
                {unassigned.map((dep) => (
                  <button
                    type="button"
                    className="project-dep-chip"
                    key={dep.package_name}
                    onClick={() => onOpenPackage(dep.package_name)}
                  >
                    <span>{dep.package_name}</span>
                    <span className={`dep-mini-score ${scoreTier(dep.score)}`}>{dep.score ?? '—'}</span>
                  </button>
                ))}
              </div>

              <div className="project-card-foot">
                <button
                  type="button"
                  className="btn btn-sm btn-soft"
                  onClick={() => onFilterInOverview('__unassigned__')}
                >
                  Filter table <ArrowRight size={12} />
                </button>
                <button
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
                </button>
              </div>
            </article>
          );
        })()}
      </div>

      {!projects.length && !unassigned.length && (
        <div className="panel empty-state">
          <FolderKanban size={28} color="var(--muted-light)" />
          <strong>No projects imported yet</strong>
          <p>Upload a requirements.txt or pyproject.toml file to group your dependencies.</p>
          <button className="btn btn-primary" onClick={onOpenImport}>
            <Plus size={14} /> Import first project
          </button>
        </div>
      )}
    </div>
  );
}
