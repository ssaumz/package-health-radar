import { useEffect, useState } from 'react';
import { ArrowUpRight, Bot, Plus, RefreshCw, Trash2, X } from 'lucide-react';
import {
  getDiscussionHistory,
  getHistory,
  runDiscussionAnalysis,
} from '../api';
import type {
  Allowance,
  AppStatus,
  DiscussionAnalysis,
  HistorySnapshot,
  PackageReport,
  PackageSignal,
} from '../types';
import { decisionLabel, formatRelativeTime, formatShortDate } from '../utils';
import { HistoryChart } from './HistoryChart';
import { useDialog } from '../useDialog';
import { ScoreBadge, ScoreScale, TierIcon } from './ScoreBadge';

type Tab = 'signals' | 'history' | 'ai';

/** Which evidence link backs each signal, so a claim and its source sit together. */
const SIGNAL_SOURCE: Record<string, string> = {
  'Published maintenance status': 'GitHub repository',
  'Latest release': 'GitHub releases',
  'Commits in last year': 'GitHub commits',
  'Stale open pull requests': 'Pull requests unchanged for 90+ days',
  'Unanswered stale issues': 'Unanswered issues unchanged for 90+ days',
  'Open issues': 'GitHub issues',
};

const SIGNAL_GROUPS: { title: string; tier: 'high' | 'low' | 'unknown'; match: (effect: string) => boolean }[] = [
  { title: 'Raising the score', tier: 'high', match: (e) => e === 'raises' },
  { title: 'Recent activity', tier: 'low', match: (e) => e === 'lowers' },
  { title: 'Context, not scored', tier: 'unknown', match: (e) => e !== 'raises' && e !== 'lowers' },
];

function SignalGroups({ report }: { report: PackageReport }) {
  const sourceFor = (signal: PackageSignal) =>
    report.evidence.find((item) => item.label === SIGNAL_SOURCE[signal.label]);
  return (
    <>
      {SIGNAL_GROUPS.map((group) => {
        const signals = report.signals.filter((signal) => group.match(signal.effect));
        if (!signals.length) return null;
        return (
          <section className="signal-group" key={group.title}>
            <h3>
              <TierIcon tier={group.tier} /> {group.title} <span>{signals.length}</span>
            </h3>
            <ul>
              {signals.map((signal) => {
                const source = sourceFor(signal);
                return (
                  <li key={signal.label}>
                    <div className="signal-head">
                      <strong>{signal.label}</strong>
                      <span className="signal-value">{String(signal.value)}</span>
                    </div>
                    <p>{signal.detail}</p>
                    {source && (
                      <a className="source-link" href={source.url} target="_blank" rel="noreferrer">
                        {source.label} <ArrowUpRight size={13} aria-hidden="true" />
                      </a>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </>
  );
}

const DECISION_TIER = { review_alternatives: 'high', keep_watching: 'medium', no_clear_concern: 'low' } as const;

function AnalysisCard({ analysis }: { analysis: DiscussionAnalysis }) {
  const tier = DECISION_TIER[analysis.recommendation as keyof typeof DECISION_TIER] ?? 'unknown';
  const hasTrace = Boolean(analysis.tool_trace?.length || analysis.model || analysis.latency_ms);
  return (
    <article className="analysis">
      <header>
        <strong>
          <TierIcon tier={tier} size={16} /> {decisionLabel(analysis.recommendation)}
        </strong>
        <span className="mono">
          {new Date(analysis.checked_at).toLocaleString()}, {analysis.discussions_reviewed} threads
        </span>
      </header>

      {analysis.assessment && <p>{analysis.assessment}</p>}

      {!analysis.findings.length ? (
        <p className="muted">No quotes expressing an explicit maintenance concern were found in these threads.</p>
      ) : (
        <ul className="findings">
          {analysis.findings.map((finding, idx) => {
            const sources = finding.sources?.length
              ? finding.sources
              : finding.source_url
                ? [{ url: finding.source_url, title: finding.source_title }]
                : [];
            return (
              <li key={`${finding.quote.slice(0, 24)}-${idx}`}>
                <strong>{finding.summary}</strong>
                <blockquote>“{finding.quote}”</blockquote>
                <div className="finding-meta">
                  <span>{finding.confidence} confidence</span>
                  {sources.map((src, sIdx) =>
                    src.url ? (
                      <a className="source-link" key={src.url} href={src.url} target="_blank" rel="noreferrer">
                        {sources.length > 1 ? `Source ${sIdx + 1}` : src.title || 'View source issue'}
                        <ArrowUpRight size={13} aria-hidden="true" />
                      </a>
                    ) : null,
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {hasTrace && (
        <div className="trace">
          <span className="muted">Agent steps</span>
          {analysis.tool_trace?.map((item, idx) => (
            <span className={`tag mono ${item.ok ? '' : 'error'}`} key={`${item.tool}-${idx}`}>
              {item.tool.replaceAll('_', ' ')}
              {typeof item.arguments?.query === 'string' ? `: "${item.arguments.query}"` : ''}
              {typeof item.arguments?.issue_number === 'number' ? ` #${item.arguments.issue_number}` : ''}
              {!item.ok ? ' (error)' : ''}
            </span>
          ))}
          {analysis.model && (
            <span className="tag mono">
              {analysis.provider}/{analysis.model}
            </span>
          )}
          {analysis.latency_ms ? <span className="tag mono">{(analysis.latency_ms / 1000).toFixed(1)}s</span> : null}
        </div>
      )}
    </article>
  );
}

export function PackageDrawer({
  sample,
  canEdit,
  canCheck,
  aiAllowance,
  onQuotaUsed,
  report,
  loading,
  error,
  tracked,
  status,
  onClose,
  onRecheck,
  onToggleTrack,
  onAnalysisSaved,
}: {
  sample: boolean;
  canEdit: boolean;
  canCheck: boolean;
  aiAllowance: Allowance | null;
  onQuotaUsed: () => void;
  report: PackageReport | null;
  loading: boolean;
  error: string;
  tracked: boolean;
  status: AppStatus | null;
  onClose: () => void;
  onRecheck: (name: string) => Promise<void>;
  onToggleTrack: (name: string, isTracked: boolean) => Promise<void>;
  onAnalysisSaved: (name: string) => void;
}) {
  const [tab, setTab] = useState<Tab>('signals');
  const [history, setHistory] = useState<HistorySnapshot[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');

  const [analyses, setAnalyses] = useState<DiscussionAnalysis[]>([]);
  const [analysesLoading, setAnalysesLoading] = useState(false);
  const [analysesError, setAnalysesError] = useState('');
  const [agentRunning, setAgentRunning] = useState(false);
  const [agentError, setAgentError] = useState('');

  const packageName = report?.name ?? '';

  const dialogRef = useDialog<HTMLElement>(onClose);

  useEffect(() => {
    setAgentError('');
    if (!packageName) return;
    let cancelled = false;
    setHistoryLoading(true);
    setAnalysesLoading(true);
    setHistoryError('');
    setAnalysesError('');
    getHistory(packageName)
      .then((res) => {
        if (!cancelled) setHistory(res.snapshots);
      })
      .catch((issue: unknown) => {
        if (cancelled) return;
        setHistory([]);
        setHistoryError(issue instanceof Error ? issue.message : 'Could not load check history.');
      })
      .finally(() => {
        if (!cancelled) setHistoryLoading(false);
      });

    getDiscussionHistory(packageName)
      .then((res) => {
        if (!cancelled) setAnalyses(res.analyses);
      })
      .catch((issue: unknown) => {
        if (cancelled) return;
        setAnalyses([]);
        setAnalysesError(issue instanceof Error ? issue.message : 'Could not load saved reviews.');
      })
      .finally(() => {
        if (!cancelled) setAnalysesLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [packageName, report?.checked_at]);

  async function handleRunAgent() {
    if (!packageName) return;
    setAgentRunning(true);
    setAgentError('');
    try {
      const result = await runDiscussionAnalysis(packageName);
      setAnalyses((prev) => [result, ...prev]);
      onAnalysisSaved(packageName);
    } catch (issue) {
      setAgentError(issue instanceof Error ? issue.message : 'AI discussion review failed.');
    } finally {
      setAgentRunning(false);
      onQuotaUsed();
    }
  }

  const [latestAnalysis, ...earlierAnalyses] = analyses;

  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: 'signals', label: 'Signals & evidence' },
    { key: 'history', label: 'History', count: history.length },
    { key: 'ai', label: 'AI investigator', count: analyses.length },
  ];

  function onTabKey(event: React.KeyboardEvent) {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const index = tabs.findIndex((item) => item.key === tab);
    const next = tabs[(index + step + tabs.length) % tabs.length].key;
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside
        ref={dialogRef}
        tabIndex={-1}
        className="drawer"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={packageName ? `${packageName} report` : 'Package report'}
      >
        <header className="drawer-head">
          <button type="button" className="btn btn-icon btn-ghost drawer-close" onClick={onClose} aria-label="Close report">
            <X size={16} />
          </button>
          <div className="drawer-identity">
            <div>
              <h2>{report?.name ?? (error ? 'Package not loaded' : 'Loading package…')}</h2>
              {report && (
                <p className="drawer-meta mono">
                  {report.version && <span>v{report.version}</span>}
                  <a href={report.repository} target="_blank" rel="noreferrer">
                    {report.repository.replace('https://github.com/', '')} <ArrowUpRight size={12} aria-hidden="true" />
                  </a>
                  {report.pypi_url && (
                    <a href={report.pypi_url} target="_blank" rel="noreferrer">
                      PyPI <ArrowUpRight size={12} aria-hidden="true" />
                    </a>
                  )}
                </p>
              )}
              {report && !report.cached && <p className="drawer-summary">{report.summary}</p>}
            </div>
            {report && <ScoreScale score={report.score} />}
          </div>

          {report && (
            <div className="drawer-actions">
              {canCheck && (
                <>
                  <button type="button" className="btn btn-sm" disabled={loading} onClick={() => void onRecheck(report.name)}>
                    <RefreshCw size={13} className={loading ? 'spin' : ''} />
                    {loading ? 'Checking…' : 'Re-check live'}
                  </button>
                </>
              )}
              {canEdit && (
                <>
                  <button
                    type="button"
                    className={`btn btn-sm ${tracked ? 'btn-danger' : ''}`}
                    onClick={() => void onToggleTrack(report.name, tracked)}
                  >
                    {tracked ? <Trash2 size={13} /> : <Plus size={13} />}
                    {tracked ? 'Untrack' : 'Add to watchlist'}
                  </button>
                </>
              )}
              <span className="mono" title={new Date(report.checked_at).toLocaleString()}>
                {sample
                  ? `Sample data, dated ${formatShortDate(report.checked_at)}`
                  : `${report.cached ? 'Saved check from' : canEdit ? 'Checked live' : 'Not saved, checked'} ${formatRelativeTime(report.checked_at)}`}
              </span>
            </div>
          )}
        </header>

        {report && (
          <div className="tabs" role="tablist" aria-label="Report sections" onKeyDown={onTabKey}>
            {tabs.map((item) => (
              <button
                key={item.key}
                id={`tab-${item.key}`}
                type="button"
                role="tab"
                aria-selected={tab === item.key}
                aria-controls="drawer-panel"
                tabIndex={tab === item.key ? 0 : -1}
                onClick={() => setTab(item.key)}
              >
                {item.label}
                {item.count ? <span>{item.count}</span> : null}
              </button>
            ))}
          </div>
        )}

        <div
          className="drawer-body"
          id="drawer-panel"
          role={report ? 'tabpanel' : undefined}
          aria-labelledby={report ? `tab-${tab}` : undefined}
          aria-busy={loading}
        >
          {error && (
            <div className="alert-banner" role="alert">
              <span>
                <strong>{report ? 'Live check failed.' : 'Could not load this package.'}</strong> {error}
                {report && ' The saved report is still shown below.'}
              </span>
            </div>
          )}
          {loading && !report && (
            <div className="drawer-loading" role="status">
              <p>Collecting releases, commits, pull requests and issues from PyPI and GitHub…</p>
              {Array.from({ length: 4 }, (_, i) => (
                <span className="skeleton block" key={i} />
              ))}
            </div>
          )}

          {report && tab === 'signals' && (
            <>
              <p className="score-note">{report.score_note}</p>
              <SignalGroups report={report} />
              <section className="signal-group">
                <h3>All sources</h3>
                <div className="sources">
                  {report.evidence.map((item) => (
                    <a className="source-link" href={item.url} target="_blank" rel="noreferrer" key={item.url}>
                      {item.label} <ArrowUpRight size={13} aria-hidden="true" />
                    </a>
                  ))}
                </div>
              </section>
            </>
          )}

          {report && tab === 'history' && (
            <>
              <h3 className="section-title">Risk score over time</h3>
              {historyLoading ? (
                <span className="skeleton block tall" />
              ) : historyError ? (
                <div className="alert-banner" role="alert">
                  <span>
                    <strong>Could not load history.</strong> {historyError}
                  </span>
                </div>
              ) : (
                <HistoryChart snapshots={history} />
              )}

              {!historyLoading && history.length > 0 && (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th className="col-score">Score</th>
                      <th>Signals</th>
                      <th>Checked</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...history].reverse().map((row, idx) => (
                      <tr key={`${row.checked_at}-${idx}`}>
                        <td className="col-score">
                          <ScoreBadge score={row.score} />
                        </td>
                        <td>{row.level}</td>
                        <td className="col-date">{new Date(row.checked_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}

          {report && tab === 'ai' && (
            <>
              <div className="agent-intro">
                <div>
                  <h3 className="section-title">Investigate public discussions</h3>
                  <p>
                    A read-only agent checks repository status, searches issues and reads threads in at most four steps.
                    Every quote it returns is matched word for word against the source.
                  </p>
                  {!canEdit && (
                    <p>
                      {canCheck
                        ? 'Your result is shown only to you and is not saved.'
                        : sample
                          ? 'This is a sample investigation of an invented discussion. Nothing was sent to any provider.'
                          : 'Only the owner can run new investigations. Saved reviews are shown below.'}
                    </p>
                  )}
                  {canCheck && aiAllowance && (
                    <p className="mono">
                      {aiAllowance.remaining} of {aiAllowance.limit} investigations left today
                    </p>
                  )}
                  {canEdit && status && (
                    <p className="mono">
                      {status.llm_configured
                        ? `${status.llm_provider} / ${status.llm_model}`
                        : `No API key found for ${status.llm_provider}. Add one to .env and restart the server.`}
                    </p>
                  )}
                </div>
                {canCheck && <button type="button" className="btn btn-primary" disabled={agentRunning} onClick={() => void handleRunAgent()}>
                  {agentRunning ? <RefreshCw size={14} className="spin" /> : <Bot size={14} />}
                  {agentRunning ? 'Investigating…' : 'Investigate signals'}
                </button>}
              </div>

              {agentError && (
                <div className="alert-banner" role="alert">
                  <span>
                    <strong>Investigation failed.</strong> {agentError}
                  </span>
                </div>
              )}

              {analysesLoading ? (
                <span className="skeleton block tall" />
              ) : analysesError ? (
                <div className="alert-banner" role="alert">
                  <span>
                    <strong>Could not load saved reviews.</strong> {analysesError}
                  </span>
                </div>
              ) : latestAnalysis ? (
                <>
                  <AnalysisCard analysis={latestAnalysis} />
                  {earlierAnalyses.length > 0 && (
                    <details className="previous-runs">
                      <summary>Previous reviews ({earlierAnalyses.length})</summary>
                      {earlierAnalyses.map((item, i) => (
                        <AnalysisCard key={item.id ?? `${item.checked_at}-${i}`} analysis={item} />
                      ))}
                    </details>
                  )}
                  <p className="muted small">Reviews are clues for human judgment, not a verdict on the project.</p>
                </>
              ) : (
                <div className="empty-state framed">
                  <strong>No reviews yet</strong>
                  <p>
                    {canCheck
                      ? `Run an investigation to look for maintainer statements about ${report.name}.`
                      : `No investigation has been saved for ${report.name}.`}
                  </p>
                </div>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
