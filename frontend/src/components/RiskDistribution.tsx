import { useMemo, useState } from 'react';
import type { TrackedPackage } from '../types';
import { TierIcon } from './ScoreBadge';

type Band = 'low' | 'medium' | 'high';

const BIN_SIZE = 5;
const BIN_COUNT = 100 / BIN_SIZE;
const PLOT_HEIGHT = 128;
const MIN_UNIT = 10; // below this, blocks are too thin to count, so columns become solid

const BANDS: { key: Band; label: string; range: string; span: number }[] = [
  { key: 'low', label: 'Few signals', range: '0–29', span: 30 },
  { key: 'medium', label: 'Some signals', range: '30–59', span: 30 },
  { key: 'high', label: 'High signals', range: '60–100', span: 40 },
];

/** Every checked package placed on the 0–100 risk scale, in bins of five points. */
export function RiskDistribution({
  rows,
  counts,
  noData,
  selected,
  onSelect,
}: {
  rows: TrackedPackage[];
  counts: Record<Band, number>;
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

  const max = Math.max(1, ...bins.map((bin) => bin.length));
  const unit = Math.min(32, Math.floor(PLOT_HEIGHT / max));
  const stacked = unit >= MIN_UNIT;
  const heightOf = (count: number) => (stacked ? count * unit - 2 : Math.max(4, (count / max) * PLOT_HEIGHT));
  const total = counts.low + counts.medium + counts.high;
  const tip = active !== null ? bins[active] : null;

  return (
    <figure className="distribution">
      <figcaption>
        <h2>Risk score distribution</h2>
        <span>{stacked ? 'One block per checked package' : 'Checked packages per five-point range'}</span>
      </figcaption>

      <div className="distribution-plot" style={{ height: PLOT_HEIGHT + 8 }} onMouseLeave={() => setActive(null)}>
        {total > 0 && (
          <>
            <i className="distribution-limit" style={{ left: '30%' }} />
            <i className="distribution-limit" style={{ left: '60%' }} />
          </>
        )}
        {total === 0 && !noData && <p className="distribution-empty">Scores appear here after the first live check.</p>}
        {bins.map((bin, index) => {
          const from = index * BIN_SIZE;
          const to = index === BIN_COUNT - 1 ? 100 : from + BIN_SIZE - 1;
          if (!bin.length) return <span key={from} className="distribution-slot" onMouseEnter={() => setActive(null)} />;
          return (
            <button
              key={from}
              type="button"
              className="distribution-slot filled"
              aria-label={`Scores ${from} to ${to}: ${bin.map((p) => `${p.package_name} ${p.score}`).join(', ')}`}
              onMouseEnter={() => setActive(index)}
              onFocus={() => setActive(index)}
              onBlur={() => setActive(null)}
              onClick={() => onSelect(from >= 60 ? 'high' : from >= 30 ? 'medium' : 'low')}
            >
              <span
                className={`distribution-bar ${stacked ? 'stacked' : ''}`}
                style={{ height: heightOf(bin.length), '--unit': `${unit}px` } as React.CSSProperties}
              />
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
            {tip.length > 6 && <div className="tooltip-more">and {tip.length - 6} more</div>}
          </div>
        )}
      </div>

      <div className="distribution-bands" role="group" aria-label="Filter watchlist by risk band">
        {BANDS.map((band) => (
          <button
            key={band.key}
            type="button"
            className={`band ${band.key}`}
            style={{ flex: band.span }}
            aria-pressed={selected === band.key}
            onClick={() => onSelect(band.key)}
          >
            <span className="band-range">{band.range}</span>
            <span className="band-name">
              <TierIcon tier={band.key} size={13} />
              <span>{band.label}</span>
              <strong>{noData ? '—' : counts[band.key]}</strong>
            </span>
          </button>
        ))}
      </div>
    </figure>
  );
}
