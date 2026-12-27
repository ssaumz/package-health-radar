import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, X } from 'lucide-react';
import { getDiscussionHistory, getHistory, type ApiError } from '../api';
import { investigate, pendingRun, visitResults } from '../investigations';
import { config, switchMode } from '../mode';
import { InvestigationError, LimitReached, SELF_HOST } from './InvestigationNotice';
import { sourceKey } from '../demo/sources';
import { reportHash, type ReportTab } from '../route';
import { pointsText, SCORE_RULES, scoreSum } from '../scoring';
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
import { SampleSource } from './SampleSource';
import { Risk, ScoreScale, TierMark } from './ScoreBadge';

type Tab = ReportTab;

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

/** A real link in live reports. In the demo it opens the invented page inside the report. */
function SourceLink({ url, onSample, children }: { url: string; onSample?: (key: string, from: HTMLElement) => void; children: React.ReactNode }) {
  return onSample ? (
    <button type="button" className="source-link" onClick={(event) => onSample(sourceKey(url), event.currentTarget)}>
      {children}
    </button>
  ) : (
    <a className="source-link" href={url} target="_blank" rel="noreferrer">
      {children} <ArrowUpRight size={13} aria-hidden="true" />
    </a>
  );
}

/** How the score adds up, in one line. */
function ScoreSum({ report }: { report: PackageReport }) {
  const sum = scoreSum(report.signals, report.score);
  if (!sum) return null;
  const { parts, total } = sum;
  return (
    <p className="score-sum">
      {!parts.length ? (
        'No signal added any points.'
      ) : parts.length === 1 ? (
        <strong>One signal added all {total} points</strong>
      ) : (
        <strong>
          {parts.join(' + ')} = {total}
        </strong>
      )}
      {total > 100 && <span>The score stops at 100.</span>}
    </p>
  );
}

/** Signals grouped by effect, each with the points it added and its source. */
function SignalGroups({ report, onSample }: { report: PackageReport; onSample?: (key: string, from: HTMLElement) => void }) {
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
              <TierMark tier={group.tier} /> {group.title}
            </h3>
            <ul>
              {signals.map((signal) => {
                const source = sourceFor(signal);
                return (
                  <li key={signal.label}>
                    <div className="signal-head">
                      <strong>{signal.label}</strong>
                      <span className="signal-value">{String(signal.value)}</span>
                      {signal.points ? <span className="signal-points">+{signal.points}</span> : null}
                    </div>
                    <p>{signal.detail}</p>
                    {source && (
                      <SourceLink url={source.url} onSample={onSample}>
                        {source.label}
                      </SourceLink>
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

function AnalysisCard({ analysis, onSample }: { analysis: DiscussionAnalysis; onSample?: (key: string, from: HTMLElement) => void }) {
  const tier = DECISION_TIER[analysis.recommendation as keyof typeof DECISION_TIER] ?? 'unknown';
  const hasTrace = Boolean(analysis.tool_trace?.length || analysis.model || analysis.latency_ms);
  return (
    <article className="analysis">
      <header>
        <strong>
          <TierMark tier={tier} /> {decisionLabel(analysis.recommendation)}
        </strong>
        <span className="mono">
          {formatShortDate(analysis.checked_at)}, {analysis.discussions_reviewed} thread
          {analysis.discussions_reviewed === 1 ? '' : 's'} read
        </span>
      </header>

      {analysis.assessment && (
        <>
          <h4>AI interpretation, not verified</h4>
          <p>{analysis.assessment}</p>
        </>
      )}

      <h4>Verified quotes from public discussions</h4>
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
                      <SourceLink key={src.url} url={src.url} onSample={onSample}>
                        {sources.length > 1 ? `Source ${sIdx + 1}` : src.title || 'View source issue'}
                      </SourceLink>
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
  guided,
  tab,
  onTab: setTab,
  source,
  onSource,
  onCloseSource,
  canEdit,
  canCheck,
  aiAllowance,
  aiResetAt,
  onQuotaUsed,
  name,
  report,
  missing,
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
  /** Opened by the tour, which manages focus and Escape itself. */
  guided: boolean;
  tab: ReportTab;
  onTab: (tab: ReportTab) => void;
  /** The sample evidence page being shown, if any. */
  source?: string;
  onSource: (key: string) => void;
  onCloseSource: () => void;
  canEdit: boolean;
  canCheck: boolean;
  aiAllowance: Allowance | null;
  aiResetAt?: string;
  onQuotaUsed: () => void;
  name: string;
  report: PackageReport | null;
  /** Never checked, as opposed to failed to load. */
  missing: boolean;
  loading: boolean;
  error: string;
  tracked: boolean;
  status: AppStatus | null;
  onClose: () => void;
  onRecheck: (name: string) => Promise<void>;
  onToggleTrack: (name: string, isTracked: boolean) => Promise<void>;
  onAnalysisSaved: (name: string) => void;
}) {
  const [history, setHistory] = useState<HistorySnapshot[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');

  const [analyses, setAnalyses] = useState<DiscussionAnalysis[]>([]);
  const [analysesLoading, setAnalysesLoading] = useState(false);
  const [analysesError, setAnalysesError] = useState('');
  const [agentRunning, setAgentRunning] = useState(false);
  const [agentError, setAgentError] = useState<ApiError | Error | null>(null);
  const [justFinished, setJustFinished] = useState(false);
  const mounted = useRef(true);

  const packageName = report?.name ?? '';

  // Escape goes back one level: from a sample source to the report, then out of the report.
  const dialogRef = useDialog<HTMLElement>(source ? onCloseSource : onClose, !guided);
  const openedFrom = useRef<HTMLElement | null>(null);
  const openSample = sample
    ? (key: string, from: HTMLElement) => {
        openedFrom.current = from;
        onSource(key);
      }
    : undefined;
  useEffect(() => {
    if (!source) openedFrom.current?.focus();
  }, [source]);

  useEffect(() => {
    setAgentError(null);
    setJustFinished(false);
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
        if (!cancelled) setAnalyses([...visitResults(packageName), ...res.analyses]);
      })
      .catch((issue: unknown) => {
        if (cancelled) return;
        setAnalyses(visitResults(packageName));
        setAnalysesError(issue instanceof Error ? issue.message : 'Could not load saved investigations.');
      })
      .finally(() => {
        if (!cancelled) setAnalysesLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [packageName, report?.checked_at]);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  // A run started before the report was closed is picked up again.
  useEffect(() => {
    if (packageName && pendingRun(packageName)) void handleRunAgent();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [packageName]);

  async function handleRunAgent() {
    if (!packageName) return;
    setAgentRunning(true);
    setAgentError(null);
    setJustFinished(false);
    try {
      const result = await investigate(packageName, !canEdit);
      if (mounted.current) {
        setAnalyses((prev) => (prev.includes(result) ? prev : [result, ...prev]));
        setJustFinished(true);
      }
      onAnalysisSaved(packageName);
    } catch (issue) {
      if (mounted.current) setAgentError(issue instanceof Error ? issue : new Error('The investigation failed.'));
    } finally {
      if (mounted.current) setAgentRunning(false);
      onQuotaUsed();
    }
  }

  const aiAvailable = canCheck && Boolean(status?.llm_configured);
  const usedUp = aiAvailable && aiAllowance?.remaining === 0;

  // Links already shown beside a signal are not repeated.
  const cited = new Set(report?.signals.map((signal) => SIGNAL_SOURCE[signal.label]));
  const otherSources = report?.evidence.filter((item) => !cited.has(item.label)) ?? [];

  const [latestAnalysis, ...earlierAnalyses] = analyses;

  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: 'signals', label: 'Signals & evidence' },
    { key: 'history', label: 'History', count: history.length },
    { key: 'investigation', label: 'AI investigation', count: analyses.length },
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
        data-tour="report"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={`${name} report`}
      >
        <header className="drawer-head">
          <button type="button" className="btn-icon drawer-close" onClick={onClose} aria-label="Close report">
            <X size={18} />
          </button>
          <div className="drawer-identity">
            <div>
              <h2>{report?.name ?? name}</h2>
              {report && (
                <p className="drawer-meta">
                  {report.version && <span>v{report.version}</span>}
                  {openSample ? (
                    <button type="button" onClick={(event) => openSample('repository', event.currentTarget)}>
                      Sample repository
                    </button>
                  ) : (
                    <a href={report.repository} target="_blank" rel="noreferrer">
                      {report.repository.replace(/^https:\/\/(?:github\.com\/)?/, '')} <ArrowUpRight size={12} aria-hidden="true" />
                    </a>
                  )}
                  {report.pypi_url && (
                    <a href={report.pypi_url} target="_blank" rel="noreferrer">
                      PyPI <ArrowUpRight size={12} aria-hidden="true" />
                    </a>
                  )}
                </p>
              )}
              {report && !report.cached && <p className="drawer-summary">{report.summary.replace(/^SAMPLE DATA\. /, '')}</p>}
            </div>
            {(report || missing) && <ScoreScale score={report?.score ?? null} />}
          </div>

          {report && (
            <div className="drawer-actions">
              {canCheck && (
                <>
                  <button type="button" className="btn" disabled={loading} onClick={() => void onRecheck(report.name)}>
                    {loading ? 'Checking…' : 'Re-check live'}
                  </button>
                </>
              )}
              {canEdit && (
                <>
                  <button
                    type="button"
                    className={`btn ${tracked ? 'btn-danger' : ''}`}
                    onClick={() => void onToggleTrack(report.name, tracked)}
                  >
                    {tracked ? 'Untrack' : 'Add to watchlist'}
                  </button>
                </>
              )}
              <span title={new Date(report.checked_at).toLocaleString()}>
                {sample
                  ? `Sample data, dated ${formatShortDate(report.checked_at)}`
                  : `${report.cached ? 'Saved check from' : canEdit ? 'Checked live' : 'Not saved, checked'} ${formatRelativeTime(report.checked_at)}`}
              </span>
            </div>
          )}
        </header>

        {source && <SampleSource name={name} source={source} onBack={onCloseSource} />}

        {report && !source && (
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
          hidden={Boolean(source)}
          role={report ? 'tabpanel' : undefined}
          aria-labelledby={report ? `tab-${tab}` : undefined}
          aria-busy={loading}
        >
          {error && (
            <div className="alert-banner" role="alert">
              <span>
                <strong>{report ? 'Live check failed.' : 'The report could not be loaded.'}</strong> {error}
                {report && ' The saved report is still shown below.'}
              </span>
            </div>
          )}
          {missing && !report && !loading && (
            <div className="not-checked">
              <h3>{tracked ? 'Not checked yet' : `No report for ${name}`}</h3>
              <p>
                {sample && !tracked
                  ? 'The demo has no package with this name.'
                  : 'A check reads releases, commits, pull requests and issues, then adds up the score from what it finds.'}
              </p>
              {canCheck ? (
                <button type="button" className="btn btn-primary" onClick={() => void onRecheck(name)}>
                  Check package
                </button>
              ) : (
                (!sample || tracked) && (
                  <p className="muted small">
                    {sample
                      ? 'This sample package was left unchecked to show what a new dependency looks like.'
                      : 'New checks on this server are for its signed-in owner.'}
                  </p>
                )
              )}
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
              <div data-tour="signals">
                <ScoreSum report={report} />
                <details className="score-help">
                  <summary>How scoring works</summary>
                  <ul>
                    {SCORE_RULES.map((rule) => (
                      <li key={rule.sign}>
                        <strong>{rule.sign}</strong>
                        <span>+{pointsText(rule.points)}</span>
                        <p>{rule.note}</p>
                      </li>
                    ))}
                  </ul>
                  <p>The points are added up and the total stops at 100. {report.score_note}</p>
                </details>
                <SignalGroups report={report} onSample={openSample} />
              </div>
              {otherSources.length > 0 && (
                <section className="signal-group">
                  <h3>More sources</h3>
                  <div className="sources">
                    {otherSources.map((item) => (
                      <SourceLink url={item.url} key={item.url} onSample={openSample}>
                        {item.label}
                      </SourceLink>
                    ))}
                  </div>
                </section>
              )}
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
                <table className="history-table">
                  <thead>
                    <tr>
                      <th>Checked</th>
                      <th>Risk score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...history].reverse().map((row, idx) => (
                      <tr key={`${row.checked_at}-${idx}`}>
                        <td title={new Date(row.checked_at).toLocaleString()}>{formatShortDate(row.checked_at)}</td>
                        <td>
                          <Risk score={row.score} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}

          {report && tab === 'investigation' && (
            <div data-tour="investigation">
              <div className="agent-intro">
                <div>
                  <h3 className="section-title">Investigate public discussions</h3>
                  <p>
                    A read-only agent checks repository status, searches issues and reads threads in at most four steps.
                    Every quote it returns is matched word for word against the source.
                  </p>
                  {sample ? (
                    latestAnalysis && (
                      <p>This is a sample investigation of an invented discussion. Nothing was sent to any provider.</p>
                    )
                  ) : canEdit ? (
                    status && (
                      <p className="mono">
                        {status.llm_configured
                          ? `${status.llm_provider} / ${status.llm_model}`
                          : `No API key found for ${status.llm_provider}. Add one to .env and restart the server.`}
                      </p>
                    )
                  ) : aiAvailable ? (
                    <p>
                      AI investigations use a shared free-tier provider. Usage is limited to keep the public application
                      free and prevent abuse. Your result is shown only to you and is not saved.
                    </p>
                  ) : (
                    <p>
                      New AI investigations are not enabled on this server.{' '}
                      <a className="link" href={SELF_HOST} target="_blank" rel="noreferrer">
                        How to run your own
                      </a>
                    </p>
                  )}
                  {aiAvailable && aiAllowance && (
                    <p className="mono">
                      {usedUp
                        ? 'No investigations left today'
                        : `${aiAllowance.remaining} of ${aiAllowance.limit} investigations left today`}
                    </p>
                  )}
                </div>
                {aiAvailable && (
                  <button type="button" className="btn btn-primary" disabled={agentRunning || usedUp} onClick={() => void handleRunAgent()}>
                    {agentRunning ? 'Investigating…' : 'Run investigation'}
                  </button>
                )}
                {sample && config.liveAvailable && (
                  <button type="button" className="btn btn-primary" onClick={() => switchMode('live')}>
                    Investigate real packages
                  </button>
                )}
              </div>

              <p className="muted small" role="status">
                {agentRunning
                  ? 'Reading public issues. This can take a few minutes on a free tier.'
                  : justFinished
                    ? 'Investigation complete.'
                    : ''}
              </p>
              {agentError ? (
                <InvestigationError error={agentError} />
              ) : (
                usedUp && <LimitReached resetAt={aiResetAt} />
              )}

              {analysesLoading ? (
                <span className="skeleton block tall" />
              ) : analysesError ? (
                <div className="alert-banner" role="alert">
                  <span>
                    <strong>Could not load saved investigations.</strong> {analysesError}
                  </span>
                </div>
              ) : latestAnalysis ? (
                <>
                  <AnalysisCard analysis={latestAnalysis} onSample={openSample} />
                  {earlierAnalyses.length > 0 && (
                    <details className="previous-runs">
                      <summary>Earlier investigations ({earlierAnalyses.length})</summary>
                      {earlierAnalyses.map((item, i) => (
                        <AnalysisCard key={item.id ?? `${item.checked_at}-${i}`} analysis={item} onSample={openSample} />
                      ))}
                    </details>
                  )}
                  <p className="muted small">An investigation offers clues for human judgment, not a verdict on the project.</p>
                </>
              ) : (
                <div className="empty-state framed">
                  <strong>{sample ? `No sample investigation for ${name}` : 'No investigation yet'}</strong>
                  <p>
                    {aiAvailable
                      ? `Run an investigation to look for maintainer statements about ${report.name}.`
                      : sample ? (
                          <a className="link" href={reportHash({ name: 'demo-legacy-sdk', tab: 'investigation' })}>
                            Read the one for demo-legacy-sdk
                          </a>
                        )
                      : `No investigation has been saved for ${report.name}.`}
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
