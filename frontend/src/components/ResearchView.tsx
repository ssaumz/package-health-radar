import { Download } from 'lucide-react';
import type { DatasetSummary, ResearchSummary } from '../types';
import { formatShortDate } from '../utils';

const count = (value: number | undefined) => (value === undefined ? '—' : value.toLocaleString());

export function ResearchView({
  dataset,
  research,
  sample,
  loading,
  error,
  onRetry,
}: {
  dataset: DatasetSummary | null;
  research: ResearchSummary | null;
  sample: boolean;
  loading: boolean;
  error: string;
  onRetry: () => void;
}) {
  const bench = research?.discussion_benchmark;
  const cls = bench?.classification;
  const cm = cls?.confusion_matrix;
  const history = research?.historical_backfill;
  const cohort = research?.top_pypi_cohort;
  const pending = loading && !research && !dataset;

  const datasets = [
    {
      name: 'Live watchlist',
      source: 'package_health.db',
      about: dataset?.inactivity_proxy ?? 'Monthly snapshots can be labeled after a 12-month outcome window.',
      note: dataset?.note ?? 'Research proxy only, not verified abandonment.',
      figures: [
        ['Snapshots', count(dataset?.snapshots)],
        ['Labeled examples', count(dataset?.labeled_examples)],
        ['First snapshot', dataset?.first_snapshot ? formatShortDate(dataset.first_snapshot) : '—'],
      ],
    },
    {
      name: 'Historical backfill',
      source: 'datasets/package-health-historical.csv',
      about: 'Monthly GitHub commit windows and PyPI release dates for tracked packages and curated deprecated controls.',
      note:
        history && !history.available
          ? 'Not generated yet. Run scripts/backfill_historical_dataset.py.'
          : `${count(research?.lightgbm_predictions_rows)} LightGBM held-out predictions saved.`,
      figures: [
        ['Monthly rows', count(history?.rows)],
        ['Packages', count(history?.packages)],
        ['Documented labels', count(history?.documented_events)],
      ],
    },
    {
      name: 'Top PyPI cohort',
      source: 'datasets/package-history.sqlite3',
      about: 'Resumable store built from a frozen cohort of top PyPI packages, for broader baseline evaluation.',
      note: 'Continue collecting with python scripts/collect_package_history.py --limit 250.',
      figures: [
        ['Monthly records', count(cohort?.monthly_rows)],
        ['Collected', count(cohort?.packages)],
        ['Target cohort', count(cohort?.cohort_size)],
      ],
    },
  ];

  return (
    <div>
      <header className="page-header">
        <div>
          <h1>Research &amp; data</h1>
          <p>Offline datasets and evaluation results. Nothing on this page feeds the live risk score.</p>
        </div>
        <div className="header-actions">
          {!sample && (
            <a className="btn btn-primary" href="/api/dataset/training.csv" download>
              <Download size={14} /> Download labeled CSV
            </a>
          )}
        </div>
      </header>

      {error && (
        <div className="alert-banner" role="alert">
          <span>
            <strong>Could not load research data.</strong> {error}
          </span>
          <button className="btn btn-sm" onClick={onRetry}>
            Retry
          </button>
        </div>
      )}

      <section className="panel" aria-labelledby="datasets-title" aria-busy={pending}>
        <div className="panel-toolbar">
          <h2 id="datasets-title">Datasets</h2>
        </div>
        <ul className="dataset-list">
          {datasets.map((item) => (
            <li key={item.name}>
              <div>
                <h3>{item.name}</h3>
                <code>{item.source}</code>
                <p>{item.about}</p>
                <p className="muted">{item.note}</p>
              </div>
              <dl>
                {item.figures.map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{pending ? <span className="skeleton" style={{ width: 48 }} /> : value}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
      </section>

      <div className="research-columns">
        <section className="panel" aria-labelledby="benchmark-title">
          <div className="panel-toolbar">
            <h2 id="benchmark-title">AI discussion benchmark</h2>
          </div>
          <div className="panel-body">
            {bench?.available && cls ? (
              <>
                <p>
                  <span className="mono">
                    {bench.provider}/{bench.model}
                  </span>{' '}
                  on <span className="mono">{bench.benchmark}</span>, {cls.examples} real cases.
                </p>
                <div className="benchmark">
                  <dl className="metrics">
                    {(
                      [
                        ['Precision', cls.precision],
                        ['Recall', cls.recall],
                        ['F1 score', cls.f1],
                      ] as [string, number][]
                    ).map(([label, value]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd>{Math.round(value * 100)}%</dd>
                      </div>
                    ))}
                  </dl>
                  {cm && cm.length === 2 && (
                    <table className="confusion">
                      <caption className="sr-only">Confusion matrix</caption>
                      <thead>
                        <tr>
                          <td />
                          <th scope="col">Predicted no concern</th>
                          <th scope="col">Predicted concern</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <th scope="row">No concern</th>
                          <td className="hit">{cm[0][0]}</td>
                          <td>{cm[0][1]}</td>
                        </tr>
                        <tr>
                          <th scope="row">Concern</th>
                          <td>{cm[1][0]}</td>
                          <td className="hit">{cm[1][1]}</td>
                        </tr>
                      </tbody>
                    </table>
                  )}
                </div>
                <p className="muted">
                  Small pilot with provisional annotations. Treat it as a smoke test, not an accuracy guarantee.
                </p>
              </>
            ) : pending ? (
              <span className="skeleton" style={{ width: 220 }} />
            ) : (
              <p>
                No benchmark results on this machine yet. Run <code>python scripts/evaluate_discussions.py</code> to
                generate precision, recall and a confusion matrix.
              </p>
            )}
          </div>
        </section>

        <section className="panel" aria-labelledby="method-title">
          <div className="panel-toolbar">
            <h2 id="method-title">How this relates to the live score</h2>
          </div>
          <div className="panel-body">
            <p>
              The live 0–100 score is a rule-based heuristic. It combines archive and inactive flags, GitHub release
              age, recent commits, stale open pull requests, and unanswered stale issues.
            </p>
            <p>
              The ML scripts (<code>train_baseline.py</code>, <code>train_lightgbm.py</code>) and the discussion agent (
              <code>app/agent.py</code>) stay separate from it, so every risk flag links back to public evidence for
              human review.
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
