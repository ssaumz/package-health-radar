import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';
import { scoreTier } from '../utils';

export function ScoreBadge({ score, size = 'sm' }: { score: number | null; size?: 'sm' | 'lg' }) {
  const tier = scoreTier(score);
  if (size === 'lg') {
    return (
      <div className={`score-chip lg ${tier}`} aria-label={score === null ? 'Not checked' : `Risk score ${score} out of 100`}>
        {score ?? '—'}
        {score !== null && <small>/100</small>}
      </div>
    );
  }
  return (
    <span className={`score-chip ${tier}`} aria-label={score === null ? 'Not checked' : `Risk score ${score} out of 100`}>
      {score ?? '—'}
    </span>
  );
}

export function DeltaPill({ delta }: { delta: number | null }) {
  if (delta === null || delta === undefined) return null;
  if (delta === 0) {
    return (
      <span className="delta-pill flat" title="Unchanged since previous check">
        <Minus size={10} /> 0
      </span>
    );
  }
  if (delta > 0) {
    return (
      <span className="delta-pill up" title={`Score rose by ${delta} since previous check`}>
        <ArrowUpRight size={10} /> +{delta}
      </span>
    );
  }
  return (
    <span className="delta-pill down" title={`Score fell by ${Math.abs(delta)} since previous check`}>
      <ArrowDownRight size={10} /> {delta}
    </span>
  );
}
