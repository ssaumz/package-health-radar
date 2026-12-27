import { useMemo, useRef, useState, type ReactNode } from 'react';
import { Search } from 'lucide-react';
import { headline, riskiestFirst, roseSharply, summarizeRisk, type PortfolioRow } from '../portfolio';
import type { Project } from '../types';
import type { BatchState } from './BatchProgress';
import { RiskDistribution } from './RiskDistribution';
import { Watchlist } from './Watchlist';

type RiskFilter = 'all' | 'rises' | 'high' | 'medium' | 'low' | 'unchecked';
type SortKey = 'score_desc' | 'name_asc' | 'checked_desc' | 'delta_desc';

const matchesRisk: Record<RiskFilter, (row: PortfolioRow) => boolean> = {
  all: () => true,
  rises: roseSharply,
  high: (row) => row.score !== null && row.score >= 60,
  medium: (row) => row.score !== null && row.score >= 30 && row.score < 60,
  low: (row) => row.score !== null && row.score < 30,
  unchecked: (row) => row.score === null,
};

/** How many packages the summary names before it says "more". */
const NAMED = 3;

export function OverviewView({
  sample,
  ownerless = false,
  canEdit,
  intro,
  rows,
  projects,
  loading,
  failed,
  checkingName,
  batchState,
  initialProjectFilter,
  onClearProjectFilter,
  onOpenPackage,
  onRecheckPackage,
  onRemovePackage,
  onCheckBatch,
  onOpenImport,
}: {
  sample: boolean;
  ownerless?: boolean;
  canEdit: boolean;
  /** Package search, which leads the page. */
  intro: ReactNode;
  rows: PortfolioRow[];
  projects: Project[];
  loading: boolean;
  failed: boolean;
  checkingName: string | null;
  batchState: BatchState | null;
  initialProjectFilter: string;
  onClearProjectFilter: () => void;
  onOpenPackage: (name: string) => void;
  onRecheckPackage: (name: string) => Promise<void>;
  onRemovePackage: (name: string) => Promise<void>;
  onCheckBatch: (names: string[], label: string) => Promise<void>;
  onOpenImport: () => void;
}) {
  const listRef = useRef<HTMLElement>(null);

  const [query, setQuery] = useState('');
  const [riskFilter, setRiskFilter] = useState<RiskFilter>('all');
  const [projectFilter, setProjectFilter] = useState<string>(initialProjectFilter || 'all');
  const [sortBy, setSortBy] = useState<SortKey>('score_desc');

  const activeProjectFilter = initialProjectFilter && initialProjectFilter !== 'all' ? initialProjectFilter : projectFilter;

  const risk = useMemo(() => summarizeRisk(rows), [rows]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = rows.filter((row) => {
      if (activeProjectFilter === '__unassigned__') {
        if (row.projects.length > 0) return false;
      } else if (activeProjectFilter !== 'all' && !row.projects.includes(activeProjectFilter)) {
        return false;
      }
      if (!matchesRisk[riskFilter](row)) return false;
      return !q || `${row.package_name} ${row.repository ?? ''} ${row.projects.join(' ')}`.toLowerCase().includes(q);
    });

    return list.sort((a, b) => {
      if (sortBy === 'name_asc') return a.package_name.localeCompare(b.package_name);
      if (sortBy === 'checked_desc') return (b.checked_at ?? '').localeCompare(a.checked_at ?? '');
      if (sortBy === 'delta_desc') return (b.score_delta ?? -999) - (a.score_delta ?? -999);
      return riskiestFirst(a, b);
    });
  }, [rows, query, riskFilter, activeProjectFilter, sortBy]);

  const uncheckedNames = rows.filter((row) => row.score === null).map((row) => row.package_name);
  const firstLoad = loading && rows.length === 0;
  // Nothing loaded yet, or loading failed: show unknown values, never zeros.
  const noData = rows.length === 0 && (loading || failed);
  const isFiltered = riskFilter !== 'all' || Boolean(query) || activeProjectFilter !== 'all';
  function toggleFilter(key: RiskFilter) {
    if (riskFilter === key) return setRiskFilter('all');
    // On a phone the list is below the fold, so the result of the tap would go unseen.
    const top = listRef.current?.getBoundingClientRect().top ?? 0;
    if (top > window.innerHeight * 0.8) showInList(key);
    else setRiskFilter(key);
  }
  const show = (value: number | string | null) => (noData || value === null ? '—' : value);

  function clearFilters() {
    setRiskFilter('all');
    setQuery('');
    setProjectFilter('all');
    onClearProjectFilter();
  }

  function showInList(key: RiskFilter) {
    setRiskFilter(key);
    listRef.current?.scrollIntoView({ block: 'start' });
  }

  const filters: [RiskFilter, string, number][] = [
    ['all', 'All', risk.total],
    ['high', 'Needs review', risk.high],
    ['medium', 'Some signals', risk.medium],
    ['low', 'Few signals', risk.low],
    ['rises', 'Rose sharply', risk.rises],
    ['unchecked', 'Not checked', risk.unchecked],
  ];

  const toReview = rows.filter(matchesRisk.high).sort(riskiestFirst);
  const figures: [string, number | string | null, RiskFilter | null][] = [
    ['Tracked packages', risk.total, 'all'],
    ['Rose sharply', risk.rises, 'rises'],
    ['Not checked yet', risk.unchecked, 'unchecked'],
    ['Average score, of 100', risk.average, null],
  ];

  return (
    <div>
      {intro}
      {rows.length > 0 && (
        <div data-tour="summary">
          <header className="page-header lead">
            <div>
              <h2 className="overview-title">
                {noData ? (failed ? 'Overview unavailable' : 'Loading your packages') : headline(risk)}
              </h2>
              {!noData && toReview.length > 0 && (
                <p>
                  {toReview.slice(0, NAMED).map((row, index) => (
                    <span key={row.package_name}>
                      {index > 0 && (index === Math.min(toReview.length, NAMED) - 1 && toReview.length <= NAMED ? ' and ' : ', ')}
                      <button type="button" className="link mono" onClick={() => onOpenPackage(row.package_name)}>
                        {row.package_name}
                      </button>
                    </span>
                  ))}
                  {toReview.length > NAMED && (
                    <>
                      {' and '}
                      <button type="button" className="link" onClick={() => showInList('high')}>
                        {toReview.length - NAMED} more
                      </button>
                    </>
                  )}{' '}
                  {toReview.length === 1 ? 'scores' : 'score'} 60 or higher on maintenance signals.
                </p>
              )}
            </div>
            {canEdit && (
              <div className="header-actions">
                {uncheckedNames.length > 0 && !batchState?.active && (
                  <button className="btn" onClick={() => void onCheckBatch(uncheckedNames, 'unchecked packages')}>
                    Check {uncheckedNames.length} unchecked
                  </button>
                )}
                <button
                  className="btn"
                  disabled={loading || batchState?.active || rows.length === 0}
                  onClick={() =>
                    void onCheckBatch(
                      rows.map((row) => row.package_name),
                      'all tracked packages',
                    )
                  }
                >
                  Re-check all
                </button>
                <button className="btn" onClick={onOpenImport}>
                  Import a project
                </button>
              </div>
            )}
          </header>

          <section className="summary" aria-label="Portfolio health" aria-busy={firstLoad}>
            <dl className="figures">
              {figures.map(([label, value, filter]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>
                    {filter && !noData && value ? (
                      <button
                        type="button"
                        aria-label={`${value}. Show ${label.toLowerCase()} in the watchlist`}
                        onClick={() => showInList(filter)}
                      >
                        {value}
                      </button>
                    ) : (
                      show(value)
                    )}
                  </dd>
                </div>
              ))}
            </dl>
            <RiskDistribution rows={rows} risk={risk} noData={noData} selected={riskFilter} onSelect={toggleFilter} />
          </section>
        </div>
      )}

      {/* The public site can never have a watchlist, so it shows none. */}
      {!(ownerless && !rows.length && !loading && !failed) && (
        <section className="panel" aria-labelledby="watchlist-title" data-tour="watchlist" ref={listRef}>
          <div className="panel-head">
            <h2 id="watchlist-title">
              Watchlist{sample && <span className="tag">Sample</span>}
            </h2>
            <div className="panel-tools">
              <label className="field">
                <Search size={15} aria-hidden="true" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search this list"
                  aria-label="Search this list"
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
                <option value="score_desc">Highest risk first</option>
                <option value="delta_desc">Biggest rise first</option>
                <option value="name_asc">Name, A to Z</option>
                <option value="checked_desc">Recently checked</option>
              </select>
            </div>
            <div className="filters" role="group" aria-label="Filter packages by risk">
              {filters.map(([key, label, count]) => (
                <button key={key} type="button" aria-pressed={riskFilter === key} onClick={() => setRiskFilter(key)}>
                  {label} {!noData && <span>{count}</span>}
                </button>
              ))}
            </div>
          </div>

          <Watchlist
            rows={filtered}
            sample={sample}
            grouped={sortBy === 'score_desc' && riskFilter === 'all'}
            loading={firstLoad}
            canEdit={canEdit}
            checkingName={checkingName}
            onOpen={onOpenPackage}
            onRecheck={(name) => void onRecheckPackage(name)}
            onRemove={(name) => void onRemovePackage(name)}
          />

          {!filtered.length && !firstLoad && (
            <div className="empty-state">
              <strong>
                {rows.length ? 'No packages match these filters' : failed ? 'Watchlist not loaded' : 'Your watchlist is empty'}
              </strong>
              <p>
                {rows.length
                  ? query
                    ? 'This searches the tracked packages only. To look up another one, use the search at the top of the page.'
                    : 'Clear the filters to see every tracked package.'
                  : failed
                    ? 'Check that the server is running, then use Retry above.'
                    : ownerless
                      ? 'The public site keeps no watchlist. Search for a package above.'
                      : canEdit
                      ? 'Check a package above and add it, or import a project’s requirements.txt or pyproject.toml.'
                      : 'The owner of this server has not added any packages yet.'}
              </p>
              {isFiltered && rows.length > 0 ? (
                <button className="btn" onClick={clearFilters}>
                  Clear filters
                </button>
              ) : (
                !rows.length &&
                !failed &&
                canEdit && (
                  <button className="btn" onClick={onOpenImport}>
                    Import a project
                  </button>
                )
              )}
            </div>
          )}

          {!noData && filtered.length > 0 && isFiltered && (
            <p className="panel-foot">
              Showing {filtered.length} of {rows.length}.{' '}
              <button type="button" className="link" onClick={clearFilters}>
                Clear filters
              </button>
            </p>
          )}
        </section>
      )}
    </div>
  );
}
