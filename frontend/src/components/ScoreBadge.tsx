import { ArrowDown, ArrowUp } from 'lucide-react';
import { scoreLabel, scoreTier, type ScoreTier } from '../utils';

/** Shape as well as color: filled, half, outline and dashed marks for the four tiers. */
export function TierMark({ tier }: { tier: ScoreTier }) {
  return <span className={`tier ${tier}`} aria-hidden="true" />;
}

/** Score, risk level in words, and a mark, so level never depends on color alone. */
export function Risk({ score }: { score: number | null }) {
  const tier = scoreTier(score);
  return (
    <span className={`risk ${tier}`}>
      <TierMark tier={tier} />
      <strong aria-label={score === null ? undefined : `Risk score ${score} out of 100`}>{score ?? '—'}</strong>
      <span>{scoreLabel(score)}</span>
    </span>
  );
}

/** Large score with its position on the 0–100 scale and the 30 / 60 band limits. */
export function ScoreScale({ score }: { score: number | null }) {
  return (
    <div
      className={`score-scale ${scoreTier(score)}`}
      role="img"
      aria-label={score === null ? 'Not checked' : `Risk score ${score} out of 100, ${scoreLabel(score)}`}
    >
      <div className="score-scale-value">
        {score ?? '—'}
        {score !== null && <small>of 100</small>}
      </div>
      <div className="score-scale-track">
        <span className="low" />
        <span className="medium" />
        <span className="high" />
        {score !== null && <i style={{ left: `${Math.min(100, Math.max(0, score))}%` }} />}
      </div>
      <div className="score-scale-label">{scoreLabel(score)}</div>
    </div>
  );
}

export function Delta({ delta, note }: { delta: number | null; note?: string | null }) {
  if (delta === null || delta === undefined) return <span className="muted">—</span>;
  if (delta === 0) return <span className="muted">No change</span>;
  const up = delta > 0;
  return (
    <span
      className={`delta ${up ? 'up' : 'down'}`}
      title={note ?? `Score ${up ? 'rose' : 'fell'} by ${Math.abs(delta)} since the previous check`}
    >
      {up ? <ArrowUp size={13} aria-hidden="true" /> : <ArrowDown size={13} aria-hidden="true" />}
      <span className="sr-only">{up ? 'Up' : 'Down'}</span>
      {Math.abs(delta)}
      {note && <small>sharp rise</small>}
    </span>
  );
}
