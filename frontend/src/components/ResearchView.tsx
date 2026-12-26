import { Bot, Database, Download, FlaskConical, History, Info } from 'lucide-react';
import type { DatasetSummary, ResearchSummary } from '../types';
import { formatShortDate } from '../utils';

export function ResearchView({
  dataset,
  research,
  loading,
}: {
  dataset: DatasetSummary | null;
  research: ResearchSummary | null;
  loading: boolean;
}) {
  const bench = research?.discussion_benchmark;
  const cls = bench?.classification;
  const cm = cls?.confusion_matrix;

  return (
    <div>
      <header className="page-header">
        <div>
          <p className="eyebrow">
            DEPENDENCY INTELLIGENCE <span>/</span> RESEARCH &amp; DATA
          </p>
          <h1>ML research &amp; evaluation data</h1>
          <p className="subtitle">
            Local datasets, historical activity stores, and discussion benchmark results. Kept strictly separate from the live heuristic score.
          </p>
        </div>
        <div className="header-actions">
          <a className="btn btn-primary" href="/api/dataset/training.csv" download>
            <Download size={14} /> Download labeled CSV
          </a>
        </div>
      </header>

      <div className="research-grid">
        <article className="research-card">
          <h3>
            <Database size={17} color="var(--accent)" /> Live watchlist dataset
          </h3>
          <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0, lineHeight: 1.5 }}>
            {dataset?.inactivity_proxy ?? 'Monthly snapshots become labelable after a 12-month future outcome window.'}
          </p>
          <div className="research-stats">
            <div className="research-stat">
              <strong>{loading ? '…' : (dataset?.snapshots ?? 0)}</strong>
              <span>Saved snapshots</span>
            </div>
            <div className="research-stat">
              <strong>{loading ? '…' : (dataset?.labeled_examples ?? 0)}</strong>
              <span>Labeled examples</span>
            </div>
            <div className="research-stat">
              <strong>{dataset?.first_snapshot ? formatShortDate(dataset.first_snapshot) : '—'}</strong>
              <span>First snapshot</span>
            </div>
          </div>
          <p style={{ fontSize: 11.5, color: 'var(--muted)', margin: 0 }}>
            {dataset?.note ?? 'Research proxy only — not verified abandonment.'}
          </p>
        </article>

        <article className="research-card">
          <h3>
            <History size={17} color="var(--accent)" /> Historical backfill CSV
          </h3>
          <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0, lineHeight: 1.5 }}>
            Monthly GitHub commit windows and PyPI release dates for tracked packages and curated deprecated controls.
          </p>
          <div className="research-stats">
            <div className="research-stat">
              <strong>{research?.historical_backfill.rows.toLocaleString() ?? 0}</strong>
              <span>Monthly rows</span>
            </div>
            <div className="research-stat">
              <strong>{research?.historical_backfill.packages ?? 0}</strong>
              <span>Packages</span>
            </div>
            <div className="research-stat">
              <strong>{research?.historical_backfill.documented_events ?? 0}</strong>
              <span>Documented labels</span>
            </div>
          </div>
          <p style={{ fontSize: 11.5, color: 'var(--muted)', margin: 0 }}>
            {research?.historical_backfill.available
              ? `Source: datasets/package-health-historical.csv · ${research.lightgbm_predictions_rows} LightGBM held-out predictions saved.`
              : 'Run scripts/backfill_historical_dataset.py to generate this dataset.'}
          </p>
        </article>

        <article className="research-card">
          <h3>
            <FlaskConical size={17} color="var(--accent)" /> Top PyPI cohort store
          </h3>
          <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0, lineHeight: 1.5 }}>
            Resumable SQLite store built from a frozen cohort of top PyPI packages for broader baseline evaluation.
          </p>
          <div className="research-stats">
            <div className="research-stat">
              <strong>{research?.top_pypi_cohort.packages ?? 0}</strong>
              <span>Collected packages</span>
            </div>
            <div className="research-stat">
              <strong>{research?.top_pypi_cohort.cohort_size ?? 250}</strong>
              <span>Target cohort</span>
            </div>
            <div className="research-stat">
              <strong>{research?.top_pypi_cohort.monthly_rows.toLocaleString() ?? 0}</strong>
              <span>Monthly records</span>
            </div>
          </div>
          <p style={{ fontSize: 11.5, color: 'var(--muted)', margin: 0 }}>
            Run <code>python scripts/collect_package_history.py --limit 250</code> to continue filling <code>datasets/package-history.sqlite3</code>.
          </p>
        </article>

        <article className="research-card">
          <h3>
            <Bot size={17} color="var(--accent)" /> Discussion benchmark
          </h3>
          {bench?.available && cls ? (
            <>
              <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0 }}>
                <span className="mono">{bench.provider}/{bench.model}</span> on <strong>{bench.benchmark}</strong> ({cls.examples} real cases)
              </p>
              <div className="research-stats">
                <div className="research-stat">
                  <strong>{Math.round(cls.precision * 100)}%</strong>
                  <span>Precision</span>
                </div>
                <div className="research-stat">
                  <strong>{Math.round(cls.recall * 100)}%</strong>
                  <span>Recall</span>
                </div>
                <div className="research-stat">
                  <strong>{Math.round(cls.f1 * 100)}%</strong>
                  <span>F1 score</span>
                </div>
              </div>
              {cm && cm.length === 2 && (
                <div className="confusion-matrix" aria-label="Confusion matrix">
                  <div />
                  <div style={{ textAlign: 'center', fontSize: 10.5, color: 'var(--muted)', fontWeight: 600 }}>Pred: Neg</div>
                  <div style={{ textAlign: 'center', fontSize: 10.5, color: 'var(--muted)', fontWeight: 600 }}>Pred: Pos</div>
                  <div style={{ fontSize: 10.5, color: 'var(--muted)', fontWeight: 600 }}>Actual: Neg</div>
                  <div className="cm-cell tn">{cm[0][0]}<small>TN</small></div>
                  <div className="cm-cell fp">{cm[0][1]}<small>FP</small></div>
                  <div style={{ fontSize: 10.5, color: 'var(--muted)', fontWeight: 600 }}>Actual: Pos</div>
                  <div className="cm-cell fn">{cm[1][0]}<small>FN</small></div>
                  <div className="cm-cell tp">{cm[1][1]}<small>TP</small></div>
                </div>
              )}
              <p style={{ fontSize: 11, color: 'var(--muted)', margin: 0 }}>
                Small pilot benchmark with provisional annotations — treat as a smoke test, not a broad accuracy guarantee.
              </p>
            </>
          ) : (
            <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0 }}>
              Run <code>python scripts/evaluate_discussions.py</code> to generate benchmark metrics.
            </p>
          )}
        </article>
      </div>

      <section className="panel" style={{ padding: '18px 20px' }}>
        <div className="section-title" style={{ marginBottom: 6 }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
            <Info size={15} color="var(--accent)" /> Methodology &amp; guardrails
          </span>
        </div>
        <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0, lineHeight: 1.6 }}>
          The live 0–100 score is a transparent rule-based heuristic combining explicit archive/inactive flags, GitHub release age, recent commit activity, stale open pull requests, and unanswered stale issues. Exploratory ML scripts (<code>scripts/train_baseline.py</code>, <code>scripts/train_lightgbm.py</code>) and the tool-using discussion agent (<code>app/agent.py</code>) stay strictly separated so every risk flag links directly back to public source evidence for human review.
        </p>
      </section>
    </div>
  );
}
