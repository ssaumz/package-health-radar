import { REPOSITORY } from '../mode';
import { Trash2 } from 'lucide-react';
import { riskiestFirst, summarizeRisk } from '../portfolio';
import type { ImportManifestResult, Project, TrackedPackage } from '../types';
import { formatShortDate, scoreTier } from '../utils';
import { ImportForm } from './ImportForm';
import { TierMark } from './ScoreBadge';

/** One line on what matters, then the split by risk. */
export function ProjectHealth({ deps }: { deps: TrackedPackage[] }) {
  const risk = summarizeRisk(deps);
  if (!risk.total) return null;
  const parts = [
    ['high', risk.high, 'high'],
    ['medium', risk.medium, 'some'],
    ['low', risk.low, 'few'],
    ['unknown', risk.unchecked, 'not checked'],
  ] as const;
  const present = parts.filter(([, count]) => count > 0);
  return (
    <div className="health">
      <p>
        {risk.high ? (
          <strong>
            {risk.high} of {risk.total} need{risk.high === 1 ? 's' : ''} review
          </strong>
        ) : risk.checked ? (
          <strong>None need review</strong>
        ) : (
          <strong>Not checked yet</strong>
        )}
        {risk.average !== null && <span>Average score {risk.average}</span>}
      </p>
      <div className="health-bar" role="img" aria-label={present.map(([, count, label]) => `${count} ${label}`).join(', ')}>
        {present.map(([tier, count]) => (
          <span key={tier} className={tier} style={{ flex: count }} />
        ))}
      </div>
    </div>
  );
}

function DependencyList({ deps, onOpen }: { deps: TrackedPackage[]; onOpen: (name: string) => void }) {
  if (!deps.length) return <p className="muted small">No dependencies in this project are tracked any more.</p>;
  return (
    <ul className="dep-list" tabIndex={0} aria-label="Dependencies, highest risk first">
      {[...deps].sort(riskiestFirst).map((dep) => (
        <li key={dep.package_name}>
          <button type="button" onClick={() => onOpen(dep.package_name)}>
            <TierMark tier={scoreTier(dep.score)} />
            <span className="dep-name">{dep.package_name}</span>
            <span className="dep-score">{dep.score ?? '—'}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function ProjectsView({
  sample,
  ownerless,
  canEdit,
  projects,
  unassigned,
  loading,
  failed,
  importFocus,
  onImportFocused,
  onImported,
  onSignIn,
  onOpenPackage,
  onFilterInOverview,
  onCheckProject,
  onDeleteProject,
  batchActive,
}: {
  sample: boolean;
  /** The public site: no one can sign in, so nothing can be imported. */
  ownerless: boolean;
  canEdit: boolean;
  projects: Project[];
  unassigned: TrackedPackage[];
  loading: boolean;
  failed: boolean;
  importFocus: boolean;
  onImportFocused: () => void;
  onImported: (result: ImportManifestResult, checkNow: boolean) => void;
  onSignIn: () => void;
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
          <h1>Projects</h1>
          <p>See which codebase depends on which package, and which one carries the most maintenance risk.</p>
        </div>
      </header>

      {!sample && !ownerless && (
        <section className="import" aria-labelledby="import-title">
          <div>
            <h2 id="import-title">Import a project</h2>
            <p>
              Add a <code>requirements.txt</code> or <code>pyproject.toml</code> and its packages are grouped under the
              project name you choose.
            </p>
            <ul>
              <li>Nothing gets installed. Only the package names in the file are used.</li>
              <li>New packages join the watchlist. One shared by two projects is tracked once.</li>
            </ul>
          </div>
          {canEdit ? (
            <ImportForm focus={importFocus} onFocused={onImportFocused} onImported={onImported} />
          ) : (
            <div className="import-note">
              <p>Projects belong to the owner of this server, so importing needs a sign-in.</p>
              <button type="button" className="btn btn-primary" onClick={onSignIn}>
                Owner sign in
              </button>
            </div>
          )}
        </section>
      )}

      <div data-tour="projects">
        <h2 className="section-heading">
          {sample ? 'Sample projects' : 'Imported projects'}
        </h2>
        {loading && !projects.length && !unassigned.length ? (
          <div className="projects" aria-busy="true">
            <span className="skeleton block tall" />
            <span className="skeleton block tall" />
          </div>
        ) : projects.length ? (
          <div className="projects">
            {projects.map((project) => (
              <article className="project" key={project.name}>
                <header>
                  <h2>{project.name}</h2>
                  <p>
                    {project.source_filename}, imported {formatShortDate(project.imported_at)}
                  </p>
                </header>
                <ProjectHealth deps={project.dependencies} />
                <DependencyList deps={project.dependencies} onOpen={onOpenPackage} />
                <footer>
                  <button type="button" className="link" onClick={() => onFilterInOverview(project.name)}>
                    Show in watchlist
                  </button>
                  {canEdit && (
                    <>
                      <button
                        type="button"
                        className="link"
                        disabled={batchActive || project.dependencies.length === 0}
                        onClick={() =>
                          void onCheckProject(
                            project.dependencies.map((d) => d.package_name),
                            project.name,
                          )
                        }
                      >
                        Check project
                      </button>
                      <button
                        type="button"
                        className="btn-icon danger push"
                        title="Delete project group (packages stay in the watchlist)"
                        aria-label={`Delete project group ${project.name}; packages stay in the watchlist`}
                        onClick={() => void onDeleteProject(project.name)}
                      >
                        <Trash2 size={15} />
                      </button>
                    </>
                  )}
                </footer>
              </article>
            ))}
          </div>
        ) : (
          <div className="empty-state framed">
            <strong>{failed ? 'Projects not loaded' : 'No projects imported yet'}</strong>
            <p>
              {failed
                ? 'Check that the server is running, then use Retry above.'
                : ownerless
                  ? 'The public site does not store projects.'
                  : canEdit
                  ? 'Use the form above to add your first one.'
                  : 'The owner has not imported any manifests yet.'}
            </p>
          </div>
        )}
      </div>

      {unassigned.length > 0 && (
        <section className="unassigned" aria-labelledby="unassigned-title">
          <header>
            <h2 id="unassigned-title">Unassigned packages</h2>
            <p>Tracked, but not linked to an imported manifest.</p>
            <button type="button" className="link" onClick={() => onFilterInOverview('__unassigned__')}>
              Show in watchlist
            </button>
            {canEdit && (
              <button
                type="button"
                className="link"
                disabled={batchActive}
                onClick={() =>
                  void onCheckProject(
                    unassigned.map((d) => d.package_name),
                    'unassigned packages',
                  )
                }
              >
                Check all
              </button>
            )}
          </header>
          <div>
            <ProjectHealth deps={unassigned} />
            <DependencyList deps={unassigned} onOpen={onOpenPackage} />
          </div>
        </section>
      )}

      {!sample && ownerless && (
        <p className="after-note">
          The public site keeps no projects. To import your own,{' '}
          <a className="link" href={`${REPOSITORY}#self-hosting`} target="_blank" rel="noreferrer">
            run your own copy
          </a>
          .
        </p>
      )}
      {sample && (
        <p className="after-note">
          In the live app, these come from a <code>requirements.txt</code> or <code>pyproject.toml</code> you import.
          Only the package names are used, and nothing gets installed.
        </p>
      )}
    </div>
  );
}
