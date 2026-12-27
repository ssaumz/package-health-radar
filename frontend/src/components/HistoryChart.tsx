import { useState } from 'react';
import type { HistorySnapshot } from '../types';

const WIDTH = 640;
const HEIGHT = 200;
const PAD = { left: 32, right: 32, top: 16, bottom: 16 };
const PLOT_W = WIDTH - PAD.left - PAD.right;
const PLOT_H = HEIGHT - PAD.top - PAD.bottom;

const day = (value: string) => new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });

export function HistoryChart({ snapshots }: { snapshots: HistorySnapshot[] }) {
  const [active, setActive] = useState<number | null>(null);

  if (snapshots.length === 0) {
    return <p className="muted small">No saved checks yet for this package.</p>;
  }
  if (snapshots.length === 1) {
    return (
      <p className="muted small">
        One saved check so far. A trend appears after the next re-check.
      </p>
    );
  }

  const last = snapshots.length - 1;
  const x = (index: number) => PAD.left + (index * PLOT_W) / last;
  const y = (score: number) => PAD.top + PLOT_H - (Math.max(0, Math.min(100, score)) / 100) * PLOT_H;
  const line = snapshots.map((row, i) => `${x(i)},${y(row.score)}`).join(' ');
  const current = active !== null ? snapshots[active] : null;
  const showDots = snapshots.length <= 12;

  function locate(event: React.PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const px = ((event.clientX - box.left) / box.width) * WIDTH;
    setActive(Math.max(0, Math.min(last, Math.round(((px - PAD.left) / PLOT_W) * last))));
  }

  return (
    <div className="chart">
      <div className="chart-plot">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          tabIndex={0}
          aria-label={`Risk score over ${snapshots.length} checks, from ${snapshots[0].score} to ${snapshots[last].score}. Alert threshold 60. Values are listed in the table below.`}
          onPointerMove={locate}
          onPointerLeave={() => setActive(null)}
          onBlur={() => setActive(null)}
          onKeyDown={(e) => {
            const step = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0;
            if (!step) return;
            e.preventDefault();
            setActive((i) => Math.max(0, Math.min(last, (i ?? last + (step > 0 ? 0 : 1)) + step)));
          }}
        >
          <defs>
            <linearGradient id="score-line" gradientUnits="userSpaceOnUse" x1={PAD.left} x2={WIDTH - PAD.right} y1="0" y2="0">
              <stop offset="0%" stopColor="var(--blue)" />
              <stop offset="100%" stopColor="var(--blue-cyan)" />
            </linearGradient>
          </defs>
          {[0, 50, 100].map((tick) => (
            <g key={tick}>
              <line className="chart-grid" x1={PAD.left} x2={WIDTH - PAD.right} y1={y(tick)} y2={y(tick)} />
              <text x={PAD.left - 8} y={y(tick) + 4} textAnchor="end">
                {tick}
              </text>
            </g>
          ))}
          <polygon
            points={`${x(0)},${y(0)} ${line} ${x(last)},${y(0)}`}
            fill="url(#score-line)"
            opacity="0.1"
          />
          <line className="chart-threshold" x1={PAD.left} x2={WIDTH - PAD.right} y1={y(60)} y2={y(60)} />
          <text className="chart-threshold-label" x={PAD.left + 4} y={y(60) - 6}>
            Alert at 60
          </text>
          {active !== null && <line className="chart-crosshair" x1={x(active)} x2={x(active)} y1={PAD.top} y2={y(0)} />}
          <polyline points={line} fill="none" stroke="url(#score-line)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
          {snapshots.map((row, i) =>
            showDots || i === last || i === active ? (
              <circle key={`${row.checked_at}-${i}`} className="chart-dot" cx={x(i)} cy={y(row.score)} r={i === active ? 6 : 4.5} />
            ) : null,
          )}
          <text className="chart-end" x={x(last) + 10} y={y(snapshots[last].score) + 4}>
            {snapshots[last].score}
          </text>
        </svg>
        {current && active !== null && (
          <div className={`tooltip ${active > last / 2 ? 'flip' : ''}`} style={{ left: `${(x(active) / WIDTH) * 100}%` }}>
            <div>
              <strong>{current.score}</strong> {current.level}
            </div>
            <div className="tooltip-more">{new Date(current.checked_at).toLocaleString()}</div>
          </div>
        )}
      </div>
      <div className="chart-labels">
        <span>{day(snapshots[0].checked_at)}</span>
        <span>{snapshots.length} checks, evenly spaced</span>
        <span>{day(snapshots[last].checked_at)}</span>
      </div>
    </div>
  );
}
