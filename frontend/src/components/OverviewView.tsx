import { useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Boxes,
  CircleAlert,
  Play,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import type { Project, TrackedPackage } from '../types';
import { formatRelativeTime, formatShortDate } from '../utils';
import { DeltaPill, ScoreBadge } from './ScoreBadge';

export type RiskFilter = 'all' | 'alerts' | 'high' | 'medium' | 'low' | 'unchecked';
type SortKey = 'score_desc' | 'name_asc' | 'checked_desc' | 'delta_desc';

export type PortfolioRow = TrackedPackage & {
  projects: string[];
};

export function OverviewView({
  rows,
  projects,
  loading,
  checkingName,
  batchState,
  initialProjectFilter,
  onClearProjectFilter,
  onQuickCheck,
  onOpenPackage,
  onRecheckPackage,
  onRemovePackage,
  onCheckBatch,
  onCancelBatch,
  onOpenImport,
}: {
  rows: PortfolioRow[];
  projects: Project[];
  loading: boolean;
  checkingName: string | null;
  batchState: { active: boolean; done: number; total: number; current: string } | null;
  initialProjectFilter: string;
  onClearProjectFilter: () => void;
  onQuickCheck: (name: string, track: boolean) => Promise<void>;
  onOpenPackage: (name: string) => void;
  onRecheckPackage: (name: string) => Promise<void>;
  onRemovePackage: (name: string) => Promise<void>;
  onCheckBatch: (names: string[], label: string) => Promise<void>;
  onCancelBatch: () => void;
  onOpenImport: () => void;
}) {
  const [quickName, setQuickName] = useState('');
  const [trackQuick, setTrackQuick] = useState(true);
  const [quickBusy, setQuickBusy] = useState(false);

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
    if (!name) return;
    setQuickBusy(true);
    try {
      await onQuickCheck(name, trackQuick);
      setQuickName('');
    } finally {
      setQuickBusy(false);
    }
  }

  const uncheckedNames = stats.unchecked.map((r) => r.package_name);

  return (
    <div>
      <header className="page-header">
        <div>
          <p className="eyebrow">
            DEPENDENCY INTELLIGENCE <span>/</span> OVERVIEW
          </p>
          <h1>Portfolio overview</h1>
          <p className="subtitle">
            Monitor maintenance signals across Python dependencies, inspect saved history, and run AI thread reviews on demand.
          </p>
        </div>
        <div className="header-actions">
          {uncheckedNames.length > 0 && !batchState?.active && (
            <button
              className="btn btn-soft"
              onClick={() => void onCheckBatch(uncheckedNames, 'unchecked packages')}
            >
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
          <button className="btn btn-primary" onClick={onOpenImport}>
            <Plus size={15} /> Import manifest
          </button>
        </div>
      </header>

      <form className="quick-check-bar" onSubmit={(e) => void handleQuickSubmit(e)}>
        <div className="quick-check-input-wrap">
          <Search size={16} />
          <input
            value={quickName}
            onChange={(e) => setQuickName(e.target.value)}
            placeholder="Check any PyPI package live — e.g. httpx, flask, boto, onedrivesdk…"
            aria-label="PyPI package name to check"
            autoComplete="off"
          />
          <span className="quick-check-hint">PyPI</span>
        </div>
        <label className="quick-check-toggle">
          <input
            type="checkbox"
            checked={trackQuick}
            onChange={(e) => setTrackQuick(e.target.checked)}
          />
          Add to watchlist
        </label>
        <button type="submit" className="btn btn-primary" disabled={quickBusy || !quickName.trim()}>
          {quickBusy ? <RefreshCw size={14} className="spin" /> : <Sparkles size={14} />}
          {quickBusy ? 'Checking…' : 'Inspect package'}
        </button>
      </form>

      {batchState && batchState.active && (
        <div className="batch-banner" role="status" aria-live="polite">
          <div className="batch-banner-top">
            <span>
              <RefreshCw size={13} className="spin" style={{ verticalAlign: -2, marginRight: 6 }} />
              Checking {batchState.current} ({batchState.done}/{batchState.total})…
            </span>
            <button className="btn btn-sm" onClick={onCancelBatch}>
              Stop
            </button>
          </div>
          <div className="progress-track">
            <div
              className="progress-fill"
              style={{ width: `${batchState.total ? (batchState.done / batchState.total) * 100 : 0}%` }}
            />
          </div>
        </div>
      )}

      <section className="metrics-grid" aria-label="Portfolio summary">
        <button
          type="button"
          className={`metric-card ${riskFilter === 'all' ? 'selected' : ''}`}
          onClick={() => setRiskFilter('all')}
        >
          <div className="metric-head">
            <span>Tracked packages</span>
            <span className="metric-icon">
              <Boxes size={15} />
            </span>
          </div>
          <div className="metric-value">{rows.length}</div>
          <div className="metric-foot">across {projects.length} imported project{projects.length === 1 ? '' : 's'}</div>
        </button>

        <button
          type="button"
          className={`metric-card ${riskFilter === 'high' ? 'selected' : ''}`}
          onClick={() => setRiskFilter(riskFilter === 'high' ? 'all' : 'high')}
        >
          <div className="metric-head">
            <span>Need review</span>
            <span className="metric-icon danger">
              <CircleAlert size={15} />
            </span>
          </div>
          <div className="metric-value">{stats.high.length}</div>
          <div className="metric-foot">
            score ≥ 60 · {stats.alerts.length} active alert{stats.alerts.length === 1 ? '' : 's'}
          </div>
        </button>

        <button
          type="button"
          className={`metric-card ${riskFilter === 'medium' ? 'selected' : ''}`}
          onClick={() => setRiskFilter(riskFilter === 'medium' ? 'all' : 'medium')}
        >
          <div className="metric-head">
            <span>Average score</span>
            <span className="metric-icon warn">
              <Activity size={15} />
            </span>
          </div>
          <div className="metric-value">
            {stats.avg}
            <em>/100</em>
          </div>
          <div className="metric-foot">
            {stats.medium.length} moderate · {stats.low.length} few signals
          </div>
        </button>

        <button
          type="button"
          className={`metric-card ${riskFilter === 'unchecked' ? 'selected' : ''}`}
          onClick={() => setRiskFilter(riskFilter === 'unchecked' ? 'all' : 'unchecked')}
        >
          <div className="metric-head">
            <span>Check coverage</span>
            <span className="metric-icon ok">
              <ShieldCheck size={15} />
            </span>
          </div>
          <div className="metric-value">
            {rows.length ? Math.round((stats.checked.length / rows.length) * 100) : 0}
            <em>%</em>
          </div>
          <div className="metric-foot">
            {stats.checked.length} of {rows.length} have saved snapshots
          </div>
        </button>
      </section>

      <section className="panel">
        <div className="panel-toolbar">
          <div className="filter-pills" role="tablist" aria-label="Filter packages by signal level">
            {(
              [
                ['all', 'All', rows.length],
                ['alerts', 'Alerts', stats.alerts.length],
                ['high', 'High ≥60', stats.high.length],
                ['medium', 'Medium', stats.medium.length],
                ['low', 'Low', stats.low.length],
                ['unchecked', 'Unchecked', stats.unchecked.length],
              ] as [RiskFilter, string, number][]
            ).map(([key, label, count]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={riskFilter === key}
                className={`pill-btn ${riskFilter === key ? 'active' : ''}`}
                onClick={() => setRiskFilter(key)}
              >
                {label} <span className="count">{count}</span>
              </button>
            ))}
          </div>

          <div className="toolbar-right">
            <label className="search-box">
              <Search size={14} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter watchlist…"
                aria-label="Filter watchlist"
              />
            </label>

            <select
              className="select-input"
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
              className="select-input"
              aria-label="Sort packages"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SortKey)}
            >
              <option value="score_desc">Sort: Highest risk</option>
              <option value="delta_desc">Sort: Biggest jump</option>
              <option value="name_asc">Sort: Name (A–Z)</option>
              <option value="checked_desc">Sort: Recently checked</option>
            </select>
          </div>
        </div>

        <div className="table-wrap">
          <table className="portfolio-table">
            <thead>
              <tr>
                <th>Package</th>
                <th>Project</th>
                <th>Status &amp; signals</th>
                <th>Last checked</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => (
                <tr
                  key={row.package_name}
                  tabIndex={0}
                  onClick={() => onOpenPackage(row.package_name)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onOpenPackage(row.package_name);
                    }
                  }}
                >
                  <td>
                    <div className="pkg-cell">
                      <ScoreBadge score={row.score} />
                      <div>
                        <span className="pkg-name">
                          {row.package_name}
                          <DeltaPill delta={row.score_delta} />
                        </span>
                        <span className="pkg-repo">{row.repository ?? 'Repository resolved on first check'}</span>
                      </div>
                    </div>
                  </td>
                  <td>
                    <div className="project-tags">
                      {row.projects.length ? (
                        row.projects.map((p) => (
                          <span className="tag-chip" key={p}>
                            {p}
                          </span>
                        ))
                      ) : (
                        <span className="tag-chip unassigned">Unassigned</span>
                      )}
                    </div>
                  </td>
                  <td>
                    {row.alert ? (
                      <span className="signal-summary alert">
                        <AlertTriangle size={14} style={{ flexShrink: 0 }} /> {row.alert}
                      </span>
                    ) : row.score === null ? (
                      <span className="signal-summary muted">Waiting for first live check</span>
                    ) : row.score >= 30 ? (
                      <span className="signal-summary warn">Some maintenance signals — review evidence</span>
                    ) : (
                      <span className="signal-summary ok">Few warning signals detected</span>
                    )}
                  </td>
                  <td className="date-cell">
                    {formatRelativeTime(row.checked_at)}
                    {row.checked_at && <small>{formatShortDate(row.checked_at)}</small>}
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <div className="row-actions">
                      <button
                        className="btn btn-sm btn-icon"
                        title={`Re-check ${row.package_name} live`}
                        aria-label={`Re-check ${row.package_name} live`}
                        disabled={checkingName === row.package_name}
                        onClick={() => void onRecheckPackage(row.package_name)}
                      >
                        <RefreshCw size={13} className={checkingName === row.package_name ? 'spin' : ''} />
                      </button>
                      <button
                        className="btn btn-sm btn-icon btn-danger-ghost"
                        title={`Remove ${row.package_name} from watchlist`}
                        aria-label={`Remove ${row.package_name} from watchlist`}
                        onClick={() => void onRemovePackage(row.package_name)}
                      >
                        <Trash2 size={13} />
                      </button>
                      <button
                        className="btn btn-sm btn-soft"
                        onClick={() => onOpenPackage(row.package_name)}
                        aria-label={`Open ${row.package_name} report`}
                      >
                        Open <ArrowRight size={13} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {!filtered.length && (
                <tr>
                  <td colSpan={5}>
                    <div className="empty-state">
                      <Boxes size={26} color="var(--muted-light)" />
                      <strong>{loading ? 'Loading watchlist…' : 'No packages match this filter'}</strong>
                      <p>
                        {loading
                          ? 'Fetching tracked dependencies and saved snapshots.'
                          : 'Try clearing your search or filter, or inspect a new package above.'}
                      </p>
                      {!loading && (riskFilter !== 'all' || query || activeProjectFilter !== 'all') && (
                        <button
                          className="btn btn-sm"
                          onClick={() => {
                            setRiskFilter('all');
                            setQuery('');
                            setProjectFilter('all');
                            onClearProjectFilter();
                          }}
                        >
                          Clear all filters
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="panel-footer">
          <span>
            Showing <strong>{filtered.length}</strong> of <strong>{rows.length}</strong> unique tracked packages
          </span>
          <span>Click any row for signals, history chart &amp; AI maintenance investigator</span>
        </div>
      </section>
    </div>
  );
}
