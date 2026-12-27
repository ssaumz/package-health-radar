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

  const tag = (ready: boolean | undefined) => (pending || error ? '' : ready ? 'On this server' : 'Not generated yet');
  // The demo has no such data, so a zero would read as a result.
  const offline = (value: number | undefined) => (sample ? '—' : count(value));
  const datasets = [
    {
      name: 'Watchlist snapshots',
      source: 'package_health.db',
      tag: sample ? 'Sample figures' : tag(Boolean(dataset?.snapshots)),
      about:
        'Every saved check of a tracked package. After 12 months, a snapshot can be labeled by whether the package went quiet.',
      note: sample
        ? 'These counts describe the demo’s fictional packages.'
        : (dataset?.note ?? 'A research proxy only, not verified abandonment.'),
      figures: [
        ['Snapshots', count(dataset?.snapshots)],
        ['Labeled examples', count(dataset?.labeled_examples)],
        ['First snapshot', dataset?.first_snapshot ? formatShortDate(dataset.first_snapshot) : '—'],
      ],
    },
    {
      name: 'Historical backfill',
      source: 'datasets/package-health-historical.csv',
      tag: sample ? 'Not in the demo' : tag(history?.available),
      about:
        'Past monthly commit activity and release dates for tracked packages, plus known deprecated packages for comparison. It lets a model be tested without waiting a year.',
      note: sample
        ? 'Built by a script when you run the project yourself.'
        : history && !history.available
          ? 'Run scripts/backfill_historical_dataset.py to build it.'
          : `${count(research?.lightgbm_predictions_rows)} held-out LightGBM predictions saved.`,
      figures: [
        ['Monthly rows', offline(history?.rows)],
        ['Packages', offline(history?.packages)],
        ['Documented labels', offline(history?.documented_events)],
      ],
    },
    {
      name: 'Top PyPI cohort',
      source: 'datasets/package-history.sqlite3',
      tag: sample ? 'Not in the demo' : tag(cohort?.available),
      about:
        'A fixed list of the most downloaded PyPI packages, collected month by month. It shows what ordinary maintenance looks like beyond one watchlist.',
      note: sample
        ? 'Built by a script when you run the project yourself.'
        : 'Continue collecting with python scripts/collect_package_history.py --limit 250.',
      figures: [
        ['Monthly records', offline(cohort?.monthly_rows)],
        ['Collected', offline(cohort?.packages)],
        ['Target cohort', offline(cohort?.cohort_size)],
      ],
    },
  ];

  return (
    <div>
      <header className="page-header">
        <div>
          <h1>Research &amp; data</h1>
          <p>Datasets and experiments that ask how well maintenance trouble can be spotted early.</p>
        </div>
        <div className="header-actions">
          {!sample && (
            <a className="btn btn-primary" href="/api/dataset/training.csv" download>
              Download labeled CSV
            </a>
          )}
        </div>
      </header>

      {error && (
        <div className="alert-banner" role="alert">
          <span>
            <strong>Could not load research data.</strong> {error}
          </span>
          <button className="btn" onClick={onRetry}>
            Retry
          </button>
        </div>
      )}

      <section className="relation" aria-labelledby="method-title">
        <h2 id="method-title">Nothing on this page changes a live score</h2>
        <dl>
          <div>
            <dt>Live score</dt>
            <dd>
              Fixed, published rules applied to what PyPI and GitHub say at the time of a check: archive status, release
              age, recent commits, stale pull requests and unanswered issues.
            </dd>
          </div>
          <div>
            <dt>Research</dt>
            <dd>
              Data collected offline to test statistical models (<code>train_baseline.py</code>,{' '}
              <code>train_lightgbm.py</code>) and to measure the AI investigation. None of it is read during a check.
            </dd>
          </div>
        </dl>
      </section>

      <section className="datasets" aria-labelledby="datasets-title" aria-busy={pending} data-tour="datasets">
        <h2 id="datasets-title">Datasets</h2>
        <ul className="dataset-list">
          {datasets.map((item) => (
            <li key={item.name}>
              <div>
                <h3>
                  {item.name} {item.tag && <span className="tag">{item.tag}</span>}
                </h3>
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

      <section className="benchmark-section" aria-labelledby="benchmark-title">
        <h2 id="benchmark-title">AI discussion benchmark</h2>
        <p className="section-intro">
          How often the AI investigation agrees with people who read the same public discussions. This measures the
          investigation, not the risk score.
        </p>
        <div className="prose">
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
          ) : sample ? (
            <p>The demo includes no benchmark results, because made-up accuracy figures would be misleading.</p>
          ) : (
            <p>
              No benchmark results on this machine yet. Run <code>python scripts/evaluate_discussions.py</code> to
              generate precision, recall and a confusion matrix.
            </p>
          )}
        </div>
      </section>
    </div>
  );
}
