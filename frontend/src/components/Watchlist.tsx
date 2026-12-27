import { Fragment } from 'react';
import { ChevronRight, RefreshCw, Trash2 } from 'lucide-react';
import { roseSharply, type PortfolioRow } from '../portfolio';
import { formatRelativeTime, formatShortDate, scoreTier, type ScoreTier } from '../utils';
import { Delta, Risk } from './ScoreBadge';

const GROUPS: Record<ScoreTier, string> = {
  high: 'Needs review',
  medium: 'Some signals',
  low: 'Few signals',
  unknown: 'Not checked yet',
};

/** The watchlist table. The landing page renders it too, from sample data. */
export function Watchlist({
  rows,
  sample,
  grouped = false,
  loading = false,
  canEdit = false,
  checkingName = null,
  onOpen,
  onRecheck,
  onRemove,
}: {
  rows: PortfolioRow[];
  /** Sample dates are shown as dates: "2h ago" would suggest a live check. */
  sample: boolean;
  /** Adds a heading per risk level. Rows must already be sorted by risk. */
  grouped?: boolean;
  loading?: boolean;
  canEdit?: boolean;
  checkingName?: string | null;
  onOpen: (name: string) => void;
  onRecheck?: (name: string) => void;
  onRemove?: (name: string) => void;
}) {
  return (
    <table className="watchlist">
      <thead>
        <tr>
          <th>Package</th>
          <th>Risk score</th>
          <th>Change</th>
          <th>Project</th>
          <th>Last checked</th>
          <th>
            <span className="sr-only">Actions</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {loading &&
          Array.from({ length: 6 }, (_, i) => (
            <tr key={i} aria-hidden="true">
              {[150, 130, 40, 100, 70].map((width) => (
                <td key={width}>
                  <span className="skeleton" style={{ width }} />
                </td>
              ))}
              <td />
            </tr>
          ))}
        {rows.map((row, index) => {
          const tier = scoreTier(row.score);
          const starts = grouped && (index === 0 || scoreTier(rows[index - 1].score) !== tier);
          return (
            <Fragment key={row.package_name}>
              {starts && (
                <tr className="group">
                  <th colSpan={6} scope="colgroup">
                    {GROUPS[tier]} <span>{rows.filter((other) => scoreTier(other.score) === tier).length}</span>
                  </th>
                </tr>
              )}
              <tr className="clickable" onClick={() => onOpen(row.package_name)}>
                <td className="col-package">
                  <button
                    type="button"
                    title={row.repository ?? undefined}
                    onClick={(e) => {
                      e.stopPropagation();
                      onOpen(row.package_name);
                    }}
                  >
                    {row.package_name}
                  </button>
                </td>
                <td className="col-risk">
                  <Risk score={row.score} />
                </td>
                <td className="col-change">
                  {row.score === null ? null : (
                    <Delta delta={row.score_delta} note={roseSharply(row) ? row.alert : null} />
                  )}
                </td>
                <td className="col-project">
                  {row.projects.length ? row.projects.join(', ') : <span className="muted">Unassigned</span>}
                </td>
                <td className="col-date">
                  {row.checked_at ? (
                    <time dateTime={row.checked_at} title={new Date(row.checked_at).toLocaleString()}>
                      {sample ? formatShortDate(row.checked_at) : formatRelativeTime(row.checked_at)}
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
                          className="btn-icon"
                          title="Re-check live"
                          aria-label={`Re-check ${row.package_name} live`}
                          disabled={checkingName === row.package_name}
                          onClick={() => onRecheck?.(row.package_name)}
                        >
                          <RefreshCw size={15} className={checkingName === row.package_name ? 'spin' : ''} />
                        </button>
                        <button
                          type="button"
                          className="btn-icon danger"
                          title="Remove from watchlist"
                          aria-label={`Remove ${row.package_name} from watchlist`}
                          onClick={() => onRemove?.(row.package_name)}
                        >
                          <Trash2 size={15} />
                        </button>
                      </>
                    )}
                    <button
                      type="button"
                      className="btn-icon"
                      title="Open report"
                      tabIndex={-1} // the package name opens it too
                      aria-label={`Open ${row.package_name} report`}
                      onClick={() => onOpen(row.package_name)}
                    >
                      <ChevronRight size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            </Fragment>
          );
        })}
      </tbody>
    </table>
  );
}
