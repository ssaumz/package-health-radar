import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  ExternalLink,
  History,
  Info,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  getDiscussionHistory,
  getHistory,
  runDiscussionAnalysis,
} from '../api';
import type {
  AppStatus,
  DiscussionAnalysis,
  HistorySnapshot,
  PackageReport,
} from '../types';
import { decisionLabel, formatRelativeTime } from '../utils';
import { HistoryChart } from './HistoryChart';
import { ScoreBadge } from './ScoreBadge';

type Tab = 'signals' | 'history' | 'ai';

function AnalysisCard({ analysis }: { analysis: DiscussionAnalysis }) {
  const decision = analysis.recommendation ?? 'no_clear_concern';
  return (
    <article className="agent-run-card">
      <div className="agent-run-head">
        <span className={`decision-badge ${decision}`}>
          {decision === 'review_alternatives' ? (
            <AlertTriangle size={13} />
          ) : decision === 'keep_watching' ? (
            <Info size={13} />
          ) : (
            <CheckCircle2 size={13} />
          )}
          {decisionLabel(analysis.recommendation)}
        </span>
        <span style={{ fontSize: 11.5, color: 'var(--muted)' }}>
          {new Date(analysis.checked_at).toLocaleString()} · {analysis.discussions_reviewed} threads
        </span>
      </div>

      {analysis.assessment && (
        <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 10px', lineHeight: 1.55 }}>
          {analysis.assessment}
        </p>
      )}

      {(analysis.tool_trace?.length || analysis.model || analysis.latency_ms) && (
        <div className="trace-chips">
          {analysis.tool_trace?.map((item, idx) => (
            <span className={`trace-chip ${item.ok ? '' : 'err'}`} key={`${item.tool}-${idx}`}>
              {item.tool.replaceAll('_', ' ')}
              {item.arguments && typeof item.arguments.query === 'string' ? `: "${item.arguments.query}"` : ''}
              {item.arguments && typeof item.arguments.issue_number === 'number' ? ` #${item.arguments.issue_number}` : ''}
              {!item.ok ? ' (error)' : ''}
            </span>
          ))}
          {analysis.model && (
            <span className="trace-chip">
              {analysis.provider}/{analysis.model}
            </span>
          )}
          {analysis.latency_ms ? (
            <span className="trace-chip">{(analysis.latency_ms / 1000).toFixed(1)}s</span>
          ) : null}
        </div>
      )}

      {!analysis.findings.length ? (
        <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: '8px 0 0' }}>
          No explicit maintenance concern quotes were found in the reviewed discussions.
        </p>
      ) : (
        analysis.findings.map((finding, idx) => {
          const sources = finding.sources?.length
            ? finding.sources
            : finding.source_url
              ? [{ url: finding.source_url, title: finding.source_title }]
              : [];
          return (
            <div className="finding-card" key={`${finding.quote.slice(0, 24)}-${idx}`}>
              <strong>{finding.summary}</strong>
              <blockquote>“{finding.quote}”</blockquote>
              <div className="finding-source-row">
                <span className="tag-chip">{finding.confidence} confidence</span>
                {sources.map((src, sIdx) =>
                  src.url ? (
                    <a key={src.url} href={src.url} target="_blank" rel="noreferrer">
                      {sources.length > 1 ? `Source ${sIdx + 1}` : src.title || 'View source issue'}
                      <ExternalLink size={11} />
                    </a>
                  ) : null,
                )}
              </div>
            </div>
          );
        })
      )}
    </article>
  );
}

export function PackageDrawer({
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

  const [analyses, setAnalyses] = useState<DiscussionAnalysis[]>([]);
  const [analysesLoading, setAnalysesLoading] = useState(false);
  const [agentRunning, setAgentRunning] = useState(false);
  const [agentError, setAgentError] = useState('');

  const packageName = report?.name ?? '';

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose();
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    setAgentError('');
    if (!packageName) return;
    let cancelled = false;
    setHistoryLoading(true);
    setAnalysesLoading(true);
    getHistory(packageName)
      .then((res) => {
        if (!cancelled) setHistory(res.snapshots);
      })
      .catch(() => {
        if (!cancelled) setHistory([]);
      })
      .finally(() => {
        if (!cancelled) setHistoryLoading(false);
      });

    getDiscussionHistory(packageName)
      .then((res) => {
        if (!cancelled) setAnalyses(res.analyses);
      })
      .catch(() => {
        if (!cancelled) setAnalyses([]);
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
    }
  }

  const [latestAnalysis, ...earlierAnalyses] = analyses;

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer-panel" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={packageName ? `${packageName} report` : 'Package report'}>
        <div className="drawer-head">
          <div className="drawer-head-top">
            <div className="drawer-title-group">
              {report ? <ScoreBadge score={report.score} size="lg" /> : <ScoreBadge score={null} size="lg" />}
              <div style={{ minWidth: 0 }}>
                <h2>{report?.name ?? 'Loading package…'}</h2>
                <p className="drawer-summary">
                  {loading
                    ? 'Fetching maintenance signals from PyPI and GitHub…'
                    : error
                      ? error
                      : report
                        ? `${report.summary}${report.version ? ` · v${report.version}` : ''}`
                        : ''}
                </p>
              </div>
            </div>
            <button className="btn btn-icon" onClick={onClose} aria-label="Close report">
              <X size={16} />
            </button>
          </div>

          {report && (
            <div className="drawer-meta-row">
              <button
                type="button"
                className="btn btn-sm btn-primary"
                disabled={loading}
                onClick={() => void onRecheck(report.name)}
              >
                <RefreshCw size={13} className={loading ? 'spin' : ''} />
                {report.cached ? 'Re-check live' : 'Refresh live'}
              </button>
              <button
                type="button"
                className={`btn btn-sm ${tracked ? 'btn-danger-ghost' : 'btn-soft'}`}
                onClick={() => void onToggleTrack(report.name, tracked)}
              >
                {tracked ? (
                  <>
                    <Trash2 size={13} /> Untrack
                  </>
                ) : (
                  <>
                    <Plus size={13} /> Add to watchlist
                  </>
                )}
              </button>
              <a className="btn btn-sm" href={report.repository} target="_blank" rel="noreferrer">
                GitHub <ExternalLink size={12} />
              </a>
              {report.pypi_url && (
                <a className="btn btn-sm" href={report.pypi_url} target="_blank" rel="noreferrer">
                  PyPI <ExternalLink size={12} />
                </a>
              )}
              <span style={{ fontSize: 11.5, color: 'var(--muted)', marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <Clock size={12} /> {formatRelativeTime(report.checked_at)}
              </span>
            </div>
          )}
        </div>

        <nav className="drawer-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'signals'}
            className={`drawer-tab ${tab === 'signals' ? 'active' : ''}`}
            onClick={() => setTab('signals')}
          >
            <ShieldCheck size={14} /> Signals &amp; evidence
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'history'}
            className={`drawer-tab ${tab === 'history' ? 'active' : ''}`}
            onClick={() => setTab('history')}
          >
            <History size={14} /> History ({history.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'ai'}
            className={`drawer-tab ${tab === 'ai' ? 'active' : ''}`}
            onClick={() => setTab('ai')}
          >
            <Bot size={14} /> AI investigator ({analyses.length})
          </button>
        </nav>

        <div className="drawer-body">
          {error && !report && <div className="alert-banner">{error}</div>}
          {loading && !report && (
            <div className="empty-state">
              <RefreshCw size={22} className="spin" color="var(--accent)" />
              <strong>Checking PyPI &amp; GitHub…</strong>
              <p>Collecting release dates, commits, open PRs, and unanswered issues.</p>
            </div>
          )}

          {report && tab === 'signals' && (
            <>
              {report.cached && (
                <div className="cache-banner">
                  <span>Showing saved local check from {new Date(report.checked_at).toLocaleString()}.</span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={loading}
                    onClick={() => void onRecheck(report.name)}
                  >
                    <RefreshCw size={12} className={loading ? 'spin' : ''} /> Fetch live
                  </button>
                </div>
              )}

              <div className="note-box">
                <strong>{report.level} ({report.score}/100):</strong> {report.score_note}
              </div>

              <div className="signals-list">
                {report.signals.map((signal) => {
                  const badgeText =
                    signal.effect === 'raises'
                      ? 'Risk signal'
                      : signal.effect === 'lowers'
                        ? 'Recent activity'
                        : signal.effect === 'unknown'
                          ? 'Unknown'
                          : 'Context';
                  return (
                    <article className={`signal-card ${signal.effect}`} key={signal.label}>
                      <div>
                        <strong>{signal.label}</strong>
                        <p>{signal.detail}</p>
                      </div>
                      <div className="signal-right">
                        <span className="signal-val">{String(signal.value)}</span>
                        <span className={`signal-badge ${signal.effect}`}>{badgeText}</span>
                      </div>
                    </article>
                  );
                })}
              </div>

              <h3 className="section-title">Source evidence links</h3>
              <div className="evidence-grid">
                {report.evidence.map((item) => (
                  <a className="evidence-link" href={item.url} target="_blank" rel="noreferrer" key={item.url}>
                    <span>{item.label}</span>
                    <ExternalLink size={13} style={{ flexShrink: 0 }} />
                  </a>
                ))}
              </div>
            </>
          )}

          {report && tab === 'history' && (
            <>
              <h3 className="section-title">Saved risk score trend</h3>
              {historyLoading ? (
                <p style={{ fontSize: 12.5, color: 'var(--muted)' }}>Loading check history…</p>
              ) : (
                <HistoryChart snapshots={history} />
              )}

              {history.length > 0 && (
                <div className="panel" style={{ marginTop: 12 }}>
                  <div className="table-wrap">
                    <table className="portfolio-table">
                      <thead>
                        <tr>
                          <th>Score</th>
                          <th>Level</th>
                          <th>Checked</th>
                        </tr>
                      </thead>
                      <tbody>
                        {[...history].reverse().map((row, idx) => (
                          <tr key={`${row.checked_at}-${idx}`} style={{ cursor: 'default' }}>
                            <td>
                              <ScoreBadge score={row.score} />
                            </td>
                            <td style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>{row.level}</td>
                            <td className="date-cell">{new Date(row.checked_at).toLocaleString()}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}

          {report && tab === 'ai' && (
            <>
              <div className="agent-hero">
                <div>
                  <h3>
                    <Sparkles size={16} color="var(--accent)" /> AI maintenance investigator
                  </h3>
                  <p>
                    Runs a bounded read-only agent (max 4 tool steps) that checks repo status, searches issues, and reads threads. Every quote is verified verbatim against fetched text.
                  </p>
                  {status && (
                    <div style={{ marginTop: 8, fontSize: 11.5, color: status.llm_configured ? 'var(--accent)' : 'var(--warn)', fontWeight: 600 }}>
                      {status.llm_configured
                        ? `Configured: ${status.llm_provider} / ${status.llm_model}`
                        : `Provider "${status.llm_provider}" API key not detected in .env`}
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={agentRunning}
                  onClick={() => void handleRunAgent()}
                >
                  {agentRunning ? <RefreshCw size={14} className="spin" /> : <Bot size={14} />}
                  {agentRunning ? 'Investigating…' : 'Investigate signals'}
                </button>
              </div>

              {agentError && <div className="alert-banner">{agentError}</div>}

              {analysesLoading ? (
                <p style={{ fontSize: 12.5, color: 'var(--muted)' }}>Loading saved reviews…</p>
              ) : latestAnalysis ? (
                <>
                  <AnalysisCard analysis={latestAnalysis} />
                  {earlierAnalyses.length > 0 && (
                    <details className="previous-runs">
                      <summary>Show previous reviews ({earlierAnalyses.length})</summary>
                      <div style={{ marginTop: 8 }}>
                        {earlierAnalyses.map((item, i) => (
                          <AnalysisCard key={item.id ?? `${item.checked_at}-${i}`} analysis={item} />
                        ))}
                      </div>
                    </details>
                  )}
                  <p style={{ fontSize: 11.5, color: 'var(--muted)', marginTop: 10 }}>
                    Saved reviews are clues for human review — quotes are verified against fetched public issue text.
                  </p>
                </>
              ) : (
                <div className="panel empty-state">
                  <Bot size={26} color="var(--muted-light)" />
                  <strong>No discussion reviews yet</strong>
                  <p>Click “Investigate signals” to inspect public GitHub issues for {report.name} on demand.</p>
                </div>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
