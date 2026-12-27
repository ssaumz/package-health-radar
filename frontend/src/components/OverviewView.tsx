import { useMemo, useRef, useState } from 'react';
import { ArrowRight, Play, Plus, RefreshCw, Search, Trash2 } from 'lucide-react';
import type { Project, TrackedPackage } from '../types';
import { formatRelativeTime, formatShortDate } from '../utils';
import type { BatchState } from './BatchProgress';
import { RiskDistribution } from './RiskDistribution';
import { DeltaPill, ScoreBadge, StatusLabel } from './ScoreBadge';

export type RiskFilter = 'all' | 'alerts' | 'high' | 'medium' | 'low' | 'unchecked';
type SortKey = 'score_desc' | 'name_asc' | 'checked_desc' | 'delta_desc';

export type PortfolioRow = TrackedPackage & {
  projects: string[];
};

export function OverviewView({
  canEdit,
  canCheck,
  checkNote,
  rows,
  projects,
  loading,
  failed,
  checkingName,
  batchState,
  initialProjectFilter,
  onClearProjectFilter,
  onQuickCheck,
  onOpenPackage,
  onRecheckPackage,
  onRemovePackage,
  onCheckBatch,
  onOpenImport,
}: {
  canEdit: boolean;
  canCheck: boolean;
  checkNote: string;
  rows: PortfolioRow[];
  projects: Project[];
  loading: boolean;
  failed: boolean;
  checkingName: string | null;
  batchState: BatchState | null;
  initialProjectFilter: string;
  onClearProjectFilter: () => void;
  onQuickCheck: (name: string, track: boolean) => Promise<void>;
  onOpenPackage: (name: string) => void;
  onRecheckPackage: (name: string) => Promise<void>;
  onRemovePackage: (name: string) => Promise<void>;
  onCheckBatch: (names: string[], label: string) => Promise<void>;
  onOpenImport: () => void;
}) {
  const [quickName, setQuickName] = useState('');
  const [trackQuick, setTrackQuick] = useState(true);
  const [quickBusy, setQuickBusy] = useState(false);
  const quickRef = useRef<HTMLInputElement>(null);

  const [query, setQuery] = useState('');
  const [riskFilter, setRiskFilter] = useState<RiskFilter>('all');
  const [projectFilter, setProjectFilter] = useState<string>(initialProjectFilter || 'all');
  const [sortBy, setSortBy] = useState<SortKey>('score_desc');

  const activeProjectFilter = initialProjectFilter && initialProjectFilter !== 'all' ? initialProjectFilter : projectFilter;

  const stats = useMemo(() => {
    const checked = rows.filter((r) => r.score !== null);
    const high = rows.filter((r) => (r.score ?? -1) >= 60);
    const medium = rows.filter((r) => r.score !== null && r.score >= 30 && r.score < 60);
    const low = rows.filter((r) => r.score !== null && r.score < 30);
    const unchecked = rows.filter((r) => r.score === null);
    const alerts = rows.filter((r) => Boolean(r.alert));
    const avg = checked.length
      ? Math.round(checked.reduce((sum, r) => sum + (r.score ?? 0), 0) / checked.length)
      : 0;
    return { checked, high, medium, low, unchecked, alerts, avg };
  }, [rows]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = rows.filter((row) => {
      if (activeProjectFilter === '__unassigned__') {
        if (row.projects.length > 0) return false;
      } else if (activeProjectFilter !== 'all') {
        if (!row.projects.includes(activeProjectFilter)) return false;
      }
      if (riskFilter === 'alerts' && !row.alert) return false;
      if (riskFilter === 'high' && (row.score ?? -1) < 60) return false;
      if (riskFilter === 'medium' && (row.score === null || row.score < 30 || row.score >= 60)) return false;
      if (riskFilter === 'low' && (row.score === null || row.score >= 30)) return false;
      if (riskFilter === 'unchecked' && row.score !== null) return false;

      if (q) {
        const hay = `${row.package_name} ${row.repository ?? ''} ${row.projects.join(' ')}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      if (sortBy === 'name_asc') return a.package_name.localeCompare(b.package_name);
      if (sortBy === 'checked_desc') {
        return (b.checked_at ?? '').localeCompare(a.checked_at ?? '');
      }
      if (sortBy === 'delta_desc') {
        return (b.score_delta ?? -999) - (a.score_delta ?? -999);
      }
      const sa = a.score ?? -1;
      const sb = b.score ?? -1;
      if (sb !== sa) return sb - sa;
      return a.package_name.localeCompare(b.package_name);
    });
  }, [rows, query, riskFilter, activeProjectFilter, sortBy]);

  async function handleQuickSubmit(event: React.FormEvent) {
    event.preventDefault();
    const name = quickName.trim();
    if (!name) {
      quickRef.current?.focus();
      return;
    }
    setQuickBusy(true);
    try {
      await onQuickCheck(name, canEdit && trackQuick);
      setQuickName('');
    } finally {
      setQuickBusy(false);
    }
  }

  const uncheckedNames = stats.unchecked.map((r) => r.package_name);
  const coverage = rows.length ? Math.round((stats.checked.length / rows.length) * 100) : 0;
  const firstLoad = loading && rows.length === 0;
  // Nothing loaded yet, or loading failed: show unknown values, never zeros.
  const noData = rows.length === 0 && (loading || failed);
  const isFiltered = riskFilter !== 'all' || Boolean(query) || activeProjectFilter !== 'all';
  const toggleFilter = (key: RiskFilter) => setRiskFilter(riskFilter === key ? 'all' : key);

  return (
    <div>
      <header className="page-header">
        <div>
          <h1>Portfolio overview</h1>
          <p>Maintenance signals across your Python dependencies, each one traceable to its public source.</p>
        </div>
        {canEdit && <div className="header-actions">
          {uncheckedNames.length > 0 && !batchState?.active && (
            <button className="btn" onClick={() => void onCheckBatch(uncheckedNames, 'unchecked packages')}>
              <Play size={14} /> Check {uncheckedNames.length} unchecked
            </button>
          )}
          <button
            className="btn"
            disabled={loading || batchState?.active || rows.length === 0}
            onClick={() =>
              void onCheckBatch(
                rows.map((r) => r.package_name),
                'all tracked packages',
              )
            }
          >
            <RefreshCw size={14} className={batchState?.active ? 'spin' : ''} /> Re-check all
          </button>
          <button className="btn" onClick={onOpenImport}>
            <Plus size={14} /> Import manifest
          </button>
        </div>}
      </header>

      {canCheck && <form className="quick-check" onSubmit={(e) => void handleQuickSubmit(e)}>
        <label className="field quick-check-field">
          <Search size={16} aria-hidden="true" />
          <input
            ref={quickRef}
            className="mono"
            value={quickName}
            onChange={(e) => setQuickName(e.target.value)}
            placeholder="Check any PyPI package, e.g. httpx"
            aria-label="PyPI package name to check"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
          />
        </label>
        {canEdit && <label className="checkbox">
          <input type="checkbox" checked={trackQuick} onChange={(e) => setTrackQuick(e.target.checked)} />
          Add to watchlist
        </label>}
        <button type="submit" className="btn btn-primary" disabled={quickBusy}>
          {quickBusy && <RefreshCw size={14} className="spin" />}
          {quickBusy ? 'Checking…' : 'Inspect package'}
        </button>
      </form>}
      {canCheck && checkNote && <p className="muted small quota-note">{checkNote}</p>}

      <section className="health-panel" aria-label="Portfolio health" aria-busy={firstLoad}>
        <div className="health-summary">
          <button type="button" className="health-lead" aria-pressed={riskFilter === 'high'} onClick={() => toggleFilter('high')}>
            <strong>{firstLoad ? <span className="skeleton" style={{ width: 40 }} /> : noData ? '—' : stats.high.length}</strong>
            <span>
              {stats.high.length === 1 ? 'package needs review' : 'packages need review'}
              <small>Score of 60 or higher</small>
            </span>
          </button>
          <div className="health-rows">
            <button type="button" title="Show all packages" onClick={() => setRiskFilter('all')}>
              <span>Tracked packages</span>
              <small>{!noData && `${projects.length} project${projects.length === 1 ? '' : 's'}`}</small>
              <strong>{noData ? '—' : rows.length}</strong>
            </button>
            <div>
              <span>Average score</span>
              <small>{!noData && `of ${stats.checked.length} checked`}</small>
              <strong>{stats.checked.length ? stats.avg : '—'}</strong>
            </div>
            <button type="button" aria-pressed={riskFilter === 'unchecked'} onClick={() => toggleFilter('unchecked')}>
              <span>Check coverage</span>
              <small>{!noData && `${stats.checked.length} of ${rows.length}`}</small>
              <strong>{noData ? '—' : `${coverage}%`}</strong>
            </button>
            <button type="button" aria-pressed={riskFilter === 'alerts'} onClick={() => toggleFilter('alerts')}>
              <span>Active alerts</span>
              <small>high score or sharp rise</small>
              <strong>{noData ? '—' : stats.alerts.length}</strong>
            </button>
          </div>
        </div>
        <RiskDistribution
          rows={rows}
          counts={{ low: stats.low.length, medium: stats.medium.length, high: stats.high.length }}
          noData={noData}
          selected={riskFilter}
          onSelect={toggleFilter}
        />
      </section>

      <section className="panel" aria-label="Watchlist">
        <div className="panel-toolbar">
          <h2>Watchlist</h2>
          <div className="segmented" role="group" aria-label="Filter packages by signal level">
            {(
              [
                ['all', 'All', rows.length],
                ['alerts', 'Alerts', stats.alerts.length],
                ['high', 'High', stats.high.length],
                ['medium', 'Some', stats.medium.length],
                ['low', 'Few', stats.low.length],
                ['unchecked', 'Unchecked', stats.unchecked.length],
              ] as [RiskFilter, string, number][]
            ).map(([key, label, count]) => (
              <button key={key} type="button" aria-pressed={riskFilter === key} onClick={() => setRiskFilter(key)}>
                {label} {!noData && <span>{count}</span>}
              </button>
            ))}
          </div>

          <div className="toolbar-right">
            <label className="field">
              <Search size={14} aria-hidden="true" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter watchlist"
                aria-label="Filter watchlist"
              />
            </label>
            <select
              className="select"
              aria-label="Filter by project"
              value={activeProjectFilter}
              onChange={(e) => {
                onClearProjectFilter();
                setProjectFilter(e.target.value);
              }}
            >
              <option value="all">All projects</option>
              {projects.map((p) => (
                <option key={p.name} value={p.name}>
                  {p.name}
                </option>
              ))}
              <option value="__unassigned__">Unassigned</option>
            </select>
            <select
              className="select"
              aria-label="Sort packages"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SortKey)}
            >
              <option value="score_desc">Highest risk</option>
              <option value="delta_desc">Biggest jump</option>
              <option value="name_asc">Name A–Z</option>
              <option value="checked_desc">Recently checked</option>
            </select>
          </div>
        </div>

        <table className="data-table watchlist">
          <thead>
            <tr>
              <th className="col-score">Score</th>
              <th>Package</th>
              <th>Signals</th>
              <th>Project</th>
              <th>Last checked</th>
              <th>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {firstLoad &&
              Array.from({ length: 6 }, (_, i) => (
                <tr key={i} className="skeleton-row" aria-hidden="true">
                  <td className="col-score">
                    <span className="skeleton" style={{ width: 44, height: 28 }} />
                  </td>
                  <td>
                    <span className="skeleton" style={{ width: 140 }} />
                  </td>
                  <td>
                    <span className="skeleton" style={{ width: 110 }} />
                  </td>
                  <td>
                    <span className="skeleton" style={{ width: 90 }} />
                  </td>
                  <td>
                    <span className="skeleton" style={{ width: 70 }} />
                  </td>
                  <td />
                </tr>
              ))}
            {filtered.map((row) => (
              <tr key={row.package_name} className="clickable" onClick={() => onOpenPackage(row.package_name)}>
                <td className="col-score">
                  <ScoreBadge score={row.score} />
                </td>
                <td className="col-package">
                  <div className="pkg-name">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenPackage(row.package_name);
                      }}
                    >
                      {row.package_name}
                    </button>
                    <DeltaPill delta={row.score_delta} />
                  </div>
                  <div className="pkg-repo">{row.repository ?? 'Repository found on first check'}</div>
                </td>
                <td className="col-signals">
                  <StatusLabel score={row.score} />
                  {/* At 60+ the alert only repeats the status label; a sharp rise is new information. */}
                  {row.alert && (row.score ?? 0) < 60 && <div className="row-note">{row.alert}</div>}
                </td>
                <td className="col-project">
                  {row.projects.length ? (
                    <div className="tags">
                      {row.projects.map((p) => (
                        <span className="tag" key={p}>
                          {p}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="muted">Unassigned</span>
                  )}
                </td>
                <td className="col-date">
                  {row.checked_at ? (
                    <time dateTime={row.checked_at} title={new Date(row.checked_at).toLocaleString()}>
                      {formatRelativeTime(row.checked_at)}
                      <small>{formatShortDate(row.checked_at)}</small>
                    </time>
                  ) : (
                    <span className="muted">Never</span>
                  )}
                </td>
                <td className="col-actions" onClick={(e) => e.stopPropagation()}>
                  <div>
                    {canEdit && (
                      <>
                        <button
                          type="button"
                          className="btn btn-icon btn-ghost"
                          title="Re-check live"
                          aria-label={`Re-check ${row.package_name} live`}
                          disabled={checkingName === row.package_name}
                          onClick={() => void onRecheckPackage(row.package_name)}
                        >
                          <RefreshCw size={14} className={checkingName === row.package_name ? 'spin' : ''} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-icon btn-ghost btn-danger"
                          title="Remove from watchlist"
                          aria-label={`Remove ${row.package_name} from watchlist`}
                          onClick={() => void onRemovePackage(row.package_name)}
                        >
                          <Trash2 size={14} />
                        </button>
                      </>
                    )}
                    <button
                      type="button"
                      className="btn btn-icon btn-ghost"
                      title="Open report"
                      aria-label={`Open ${row.package_name} report`}
                      onClick={() => onOpenPackage(row.package_name)}
                    >
                      <ArrowRight size={14} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {!filtered.length && !firstLoad && (
          <div className="empty-state">
            <strong>
              {rows.length ? 'No packages match these filters' : failed ? 'Watchlist not loaded' : 'Your watchlist is empty'}
            </strong>
            <p>
              {rows.length
                ? 'Clear the filters to see all tracked packages.'
                : failed
                  ? 'Check that the server is running, then use Retry above.'
                  : canEdit
                  ? 'Inspect a package above, or import a requirements.txt or pyproject.toml.'
                  : 'The owner has not added any packages yet.'}
            </p>
            {isFiltered && rows.length > 0 ? (
              <button
                className="btn"
                onClick={() => {
                  setRiskFilter('all');
                  setQuery('');
                  setProjectFilter('all');
                  onClearProjectFilter();
                }}
              >
                Clear all filters
              </button>
            ) : (
              !rows.length &&
              !failed &&
              canEdit && (
                <button className="btn" onClick={onOpenImport}>
                  <Plus size={14} /> Import manifest
                </button>
              )
            )}
          </div>
        )}

        {!noData && (
          <div className="panel-footer">
            Showing {filtered.length} of {rows.length} tracked packages
          </div>
        )}
      </section>
    </div>
  );
}
