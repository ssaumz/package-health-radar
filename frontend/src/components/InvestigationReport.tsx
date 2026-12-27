import { ArrowUpRight } from 'lucide-react';
import { sourceKey } from '../demo/sources';
import type { DiscussionAnalysis, DiscussionFinding } from '../types';
import { decisionLabel, formatShortDate } from '../utils';
import { TierMark } from './ScoreBadge';

type OnSample = (key: string, from: HTMLElement) => void;

/** A real link in live reports. In the demo it opens the invented page inside the report. */
export function SourceLink({ url, onSample, children }: { url: string; onSample?: OnSample; children: React.ReactNode }) {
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

const KINDS: Record<string, { label: string; why: string }> = {
  concern: {
    label: 'Stated concern',
    why: 'It is a direct statement about the project’s future. Check who wrote it and whether anything has changed since.',
  },
  question: {
    label: 'Maintenance question',
    why: 'It touches on who looks after the project. On its own it does not show the project is unmaintained.',
  },
  api_change: {
    label: 'Feature change',
    why: 'Changing or deprecating a feature may require code updates when you upgrade. It is routine in maintained libraries.',
  },
  discussion: {
    label: 'Discussion',
    why: 'It is context only. The quoted words do not state a maintenance concern.',
  },
};

const DECISION_TIER = { review_alternatives: 'high', keep_watching: 'medium', no_clear_concern: 'low' } as const;

function Finding({ finding, onSample }: { finding: DiscussionFinding; onSample?: OnSample }) {
  const kind = KINDS[finding.category ?? 'discussion'] ?? KINDS.discussion;
  const sources = finding.sources?.length
    ? finding.sources
    : finding.source_url
      ? [{ url: finding.source_url, title: finding.source_title }]
      : [];
  return (
    <li>
      <h5>{finding.source_title || finding.summary}</h5>
      <p className="finding-tags">
        <span className="tag">{kind.label}</span>
        <span>{finding.summary}</span>
        <span>Model confidence: {finding.confidence}</span>
      </p>
      {finding.explanation && (
        <p>
          <b>What it is about (AI explanation, not verified):</b> {finding.explanation}
        </p>
      )}
      <p>
        <b>Why it may matter:</b> {kind.why}
      </p>
      <figure>
        <figcaption>Exact quotation, checked against the source</figcaption>
        <blockquote>“{finding.quote}”</blockquote>
      </figure>
      <div className="finding-meta">
        {sources.map((src, index) =>
          src.url ? (
            <SourceLink key={src.url} url={src.url} onSample={onSample}>
              {sources.length > 1 ? `Read source ${index + 1}` : 'Read the GitHub issue'}
            </SourceLink>
          ) : null,
        )}
      </div>
    </li>
  );
}

export function InvestigationReport({ analysis, onSample }: { analysis: DiscussionAnalysis; onSample?: OnSample }) {
  const tier = DECISION_TIER[analysis.recommendation as keyof typeof DECISION_TIER] ?? 'unknown';
  const { report } = analysis;
  return (
    <article className="analysis">
      <header>
        <strong>
          <TierMark tier={tier} /> {report?.headline ?? decisionLabel(analysis.recommendation)}
        </strong>
        <span>
          {formatShortDate(analysis.checked_at)}, {analysis.discussions_reviewed} thread
          {analysis.discussions_reviewed === 1 ? '' : 's'} read
        </span>
      </header>

      {report && (
        <>
          <section>
            <h4>Summary</h4>
            <p>{report.summary}</p>
          </section>
          <section className="next-step">
            <h4>What to do: {report.action}</h4>
            <p>{report.reason}</p>
          </section>
        </>
      )}

      <section>
        <h4>Findings</h4>
        {!analysis.findings.length ? (
          <p className="muted">No quotation about maintenance could be verified in these threads.</p>
        ) : (
          <ul className="findings">
            {analysis.findings.map((finding, index) => (
              <Finding key={`${finding.quote.slice(0, 24)}-${index}`} finding={finding} onSample={onSample} />
            ))}
          </ul>
        )}
      </section>

      <details className="disclosure">
        <summary>AI notes and investigation steps</summary>
        {analysis.assessment && (
          <>
            <p>
              <b>AI interpretation, not verified:</b>
            </p>
            <p>{analysis.assessment}</p>
          </>
        )}
        <div className="trace">
          {analysis.tool_trace?.map((item, index) => (
            <span className={`tag mono ${item.ok ? '' : 'error'}`} key={`${item.tool}-${index}`}>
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
      </details>
    </article>
  );
}
