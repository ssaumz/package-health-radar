import { useMemo, useState } from 'react';
import type { RiskSummary } from '../portfolio';
import type { TrackedPackage } from '../types';
import { scoreTier } from '../utils';

type Band = 'low' | 'medium' | 'high';

const BIN_SIZE = 5;
const BIN_COUNT = 100 / BIN_SIZE;
const PLOT_HEIGHT = 76;
const DOT = 14; // dot plus its gap
const MAX_DOTS = Math.floor(PLOT_HEIGHT / DOT); // taller stacks become solid columns

const BANDS: { key: Band; label: string; range: string; span: number }[] = [
  { key: 'low', label: 'Few signals', range: '0–29', span: 30 },
  { key: 'medium', label: 'Some signals', range: '30–59', span: 30 },
  { key: 'high', label: 'Needs review', range: '60–100', span: 40 },
];

/** Every checked package as a dot on the 0–100 risk scale. */
export function RiskDistribution({
  rows,
  risk,
  noData,
  selected,
  onSelect,
}: {
  rows: TrackedPackage[];
  risk: RiskSummary;
  noData: boolean;
  selected: string;
  onSelect: (band: Band) => void;
}) {
  const [active, setActive] = useState<number | null>(null);

  const bins = useMemo(() => {
    const result: TrackedPackage[][] = Array.from({ length: BIN_COUNT }, () => []);
    for (const row of rows) {
      if (row.score === null) continue;
      result[Math.min(BIN_COUNT - 1, Math.floor(Math.max(0, row.score) / BIN_SIZE))].push(row);
    }
    for (const bin of result) bin.sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
    return result;
  }, [rows]);

  const tallest = Math.max(1, ...bins.map((bin) => bin.length));
  const asDots = tallest <= MAX_DOTS;
  const filtering = selected === 'low' || selected === 'medium' || selected === 'high';
  const tip = active !== null ? bins[active] : null;

  return (
    <figure className="strip">
      <figcaption>
        <h2>Risk scores</h2>
        <span>{asDots ? 'Each dot is one package' : 'Packages at each score'}</span>
      </figcaption>

      <div className="strip-plot" style={{ height: PLOT_HEIGHT }} onMouseLeave={() => setActive(null)}>
        {risk.checked === 0 && !noData && <p className="strip-empty">Scores appear after the first live check.</p>}
        {bins.map((bin, index) => {
          const from = index * BIN_SIZE;
          const to = index === BIN_COUNT - 1 ? 100 : from + BIN_SIZE - 1;
          if (!bin.length) return <span key={from} onMouseEnter={() => setActive(null)} />;
          const tier = scoreTier(from) as Band;
          return (
            <button
              key={from}
              type="button"
              tabIndex={-1} // the band buttons below do the same with the keyboard
              className={`${tier} ${filtering && selected !== tier ? 'faded' : ''}`}
              aria-label={`Scores ${from} to ${to}: ${bin.map((p) => `${p.package_name} ${p.score}`).join(', ')}`}
              onMouseEnter={() => setActive(index)}
              onFocus={() => setActive(index)}
              onBlur={() => setActive(null)}
              onClick={() => onSelect(tier)}
            >
              {asDots ? (
                bin.map((p) => <i key={p.package_name} />)
              ) : (
                <i className="column" style={{ height: Math.max(6, (bin.length / tallest) * PLOT_HEIGHT) }} />
              )}
            </button>
          );
        })}
        {tip && tip.length > 0 && active !== null && (
          <div
            className={`tooltip ${active > BIN_COUNT / 2 ? 'flip' : ''}`}
            style={{ left: `${((active + 0.5) / BIN_COUNT) * 100}%` }}
            aria-hidden="true"
          >
            {tip.slice(0, 6).map((p) => (
              <div key={p.package_name}>
                <strong>{p.score}</strong> {p.package_name}
              </div>
            ))}
            {tip.length > 6 && <div>and {tip.length - 6} more</div>}
          </div>
        )}
      </div>

      <div className="strip-bands" role="group" aria-label="Filter watchlist by risk band">
        {BANDS.map((band) => (
          <button
            key={band.key}
            type="button"
            className={band.key}
            style={{ flex: band.span }}
            aria-pressed={selected === band.key}
            onClick={() => onSelect(band.key)}
          >
            <span>
              <strong>{noData ? '—' : risk[band.key]}</strong> {band.label}
            </span>
            <small>{band.range}</small>
          </button>
        ))}
      </div>
    </figure>
  );
}
