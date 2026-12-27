import { ArrowDownRight, ArrowUpRight, CircleAlert, CircleCheck, CircleDashed, Minus, TriangleAlert } from 'lucide-react';
import { scoreLabel, scoreTier, type ScoreTier } from '../utils';

const TIER_ICON = {
  high: TriangleAlert,
  medium: CircleAlert,
  low: CircleCheck,
  unknown: CircleDashed,
} as const;

export function TierIcon({ tier, size = 14 }: { tier: ScoreTier; size?: number }) {
  const Icon = TIER_ICON[tier];
  return <Icon size={size} className={`tier-icon ${tier}`} aria-hidden="true" />;
}

export function ScoreBadge({ score, title }: { score: number | null; title?: string }) {
  return (
    <span
      className={`score-chip ${scoreTier(score)}`}
      title={title}
      role="img"
      aria-label={score === null ? 'Not checked' : `Risk score ${score} out of 100`}
    >
      {score ?? '—'}
    </span>
  );
}

/** Icon + words, so status never depends on color alone. */
export function StatusLabel({ score }: { score: number | null }) {
  return (
    <span className="status-label">
      <TierIcon tier={scoreTier(score)} />
      {scoreLabel(score)}
    </span>
  );
}

/** Large score with its position on the 0–100 scale and the 30 / 60 band limits. */
export function ScoreScale({ score }: { score: number | null }) {
  const tier = scoreTier(score);
  return (
    <div className="score-scale" role="img" aria-label={score === null ? 'Not checked' : `Risk score ${score} out of 100, ${scoreLabel(score)}`}>
      <div className="score-scale-value">
        {score ?? '—'}
        {score !== null && <small>/100</small>}
      </div>
      <div className="score-scale-track">
        <span className="low" />
        <span className="medium" />
        <span className="high" />
        {score !== null && <i style={{ left: `${Math.min(100, Math.max(0, score))}%` }} />}
      </div>
      <div className="score-scale-label">
        <TierIcon tier={tier} size={13} /> {scoreLabel(score)}
      </div>
    </div>
  );
}

export function DeltaPill({ delta }: { delta: number | null }) {
  if (delta === null || delta === undefined) return null;
  if (delta === 0) {
    return (
      <span className="delta flat" title="Unchanged since previous check">
        <Minus size={12} aria-hidden="true" /> 0
      </span>
    );
  }
  const up = delta > 0;
  return (
    <span
      className={`delta ${up ? 'up' : 'down'}`}
      title={`Score ${up ? 'rose' : 'fell'} by ${Math.abs(delta)} since previous check`}
    >
      {up ? <ArrowUpRight size={12} aria-hidden="true" /> : <ArrowDownRight size={12} aria-hidden="true" />}
      {up ? '+' : ''}
      {delta}
    </span>
  );
}
