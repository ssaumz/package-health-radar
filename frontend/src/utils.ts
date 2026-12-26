export type ScoreTier = 'high' | 'medium' | 'low' | 'unknown';

export function scoreTier(score: number | null): ScoreTier {
  if (score === null || score === undefined) return 'unknown';
  if (score >= 60) return 'high';
  if (score >= 30) return 'medium';
  return 'low';
}

export function scoreLabel(score: number | null): string {
  if (score === null || score === undefined) return 'Not checked';
  if (score >= 60) return 'High signals';
  if (score >= 30) return 'Some signals';
  return 'Few signals';
}

export function formatShortDate(value: string | null): string {
  if (!value) return 'Never';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Unknown';
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export function formatRelativeTime(value: string | null): string {
  if (!value) return 'Waiting for check';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 0) return 'just now';
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  const months = Math.round(days / 30);
  if (months < 12) return `${months}mo ago`;
  return `${Math.round(months / 12)}y ago`;
}

export function decisionLabel(recommendation: string | null | undefined): string {
  switch (recommendation) {
    case 'review_alternatives':
      return 'Review alternatives';
    case 'keep_watching':
      return 'Keep watching';
    case 'no_clear_concern':
      return 'No clear concern';
    default:
      return 'Assessment saved';
  }
}
