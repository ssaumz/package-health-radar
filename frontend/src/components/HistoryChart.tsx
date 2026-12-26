import { useState } from 'react';
import type { HistorySnapshot } from '../types';

export function HistoryChart({ snapshots }: { snapshots: HistorySnapshot[] }) {
  const [hovered, setHovered] = useState<number | null>(null);

  if (snapshots.length === 0) {
    return <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0 }}>No saved checks yet for this package.</p>;
  }
  if (snapshots.length === 1) {
    const only = snapshots[0];
    return (
      <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0 }}>
        One saved check so far (<strong>{only.score}/100</strong> on {new Date(only.checked_at).toLocaleString()}). Re-check later to plot a trend.
      </p>
    );
  }

  const width = 620;
  const height = 175;
  const left = 34;
  const right = 16;
  const top = 16;
  const bottom = 22;
  const plotW = width - left - right;
  const plotH = height - top - bottom;

  const yPos = (score: number) => top + plotH - (Math.max(0, Math.min(100, score)) / 100) * plotH;
  const xPos = (index: number) => left + (index * plotW) / Math.max(1, snapshots.length - 1);

  const linePoints = snapshots.map((row, i) => `${xPos(i)},${yPos(row.score)}`).join(' ');
  const areaPath = [
    `M ${xPos(0)},${top + plotH}`,
    ...snapshots.map((row, i) => `L ${xPos(i)},${yPos(row.score)}`),
    `L ${xPos(snapshots.length - 1)},${top + plotH}`,
    'Z',
  ].join(' ');

  const active = hovered !== null ? snapshots[hovered] : null;

  return (
    <div className="chart-card">
      {active && (
        <div className="chart-tooltip mono">
          {active.score}/100 · {new Date(active.checked_at).toLocaleDateString()} {new Date(active.checked_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
        </div>
      )}
      <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img" aria-label="Risk score history chart" style={{ display: 'block', overflow: 'visible' }}>
        <defs>
          <linearGradient id="scoreAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#1b6545" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#1b6545" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {[0, 30, 60, 100].map((tick) => {
          const y = yPos(tick);
          return (
            <g key={tick}>
              <line
                x1={left}
                x2={width - right}
                y1={y}
                y2={y}
                stroke={tick === 60 ? '#e3a599' : '#e2e8e3'}
                strokeWidth="1"
                strokeDasharray={tick === 60 ? '4 4' : undefined}
              />
              <text
                x={left - 8}
                y={y + 3.5}
                textAnchor="end"
                fontSize="10"
                fill={tick === 60 ? '#b43c2a' : '#85938b'}
                fontFamily="DM Mono, monospace"
              >
                {tick}
              </text>
            </g>
          );
        })}

        <path d={areaPath} fill="url(#scoreAreaGrad)" />
        <polyline
          points={linePoints}
          fill="none"
          stroke="#1b6545"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
        />

        {snapshots.map((row, i) => {
          const cx = xPos(i);
          const cy = yPos(row.score);
          const isHigh = row.score >= 60;
          const isHovered = hovered === i;
          return (
            <g
              key={`${row.checked_at}-${i}`}
              onMouseEnter={() => setHovered(i)}
              onMouseLeave={() => setHovered(null)}
              style={{ cursor: 'pointer' }}
            >
              <circle cx={cx} cy={cy} r={isHovered ? 6 : 3.5} fill={isHigh ? '#dc5b46' : '#1b6545'} stroke="#fff" strokeWidth="1.8" />
              <circle cx={cx} cy={cy} r={11} fill="transparent" />
            </g>
          );
        })}
      </svg>
      <div className="chart-labels">
        <span>{new Date(snapshots[0].checked_at).toLocaleDateString()}</span>
        <span>Dashed line = 60 alert threshold ({snapshots.length} checks)</span>
        <span>{new Date(snapshots[snapshots.length - 1].checked_at).toLocaleDateString()}</span>
      </div>
    </div>
  );
}
