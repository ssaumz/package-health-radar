import { REPOSITORY } from '../mode';
import type { ApiError } from '../api';

export const SELF_HOST = `${REPOSITORY}#self-hosting`;

const TITLES: Record<string, string> = {
  provider_rate_limited: 'The AI provider’s free-tier limit was reached',
  provider_unavailable: 'The AI provider is unavailable',
  investigation_timeout: 'The investigation timed out',
  investigation_busy: 'Another investigation is running',
  invalid_package: 'This package cannot be investigated',
  github_rate_limited: 'GitHub’s limit was reached',
  quota_store_unavailable: 'Live requests are paused',
};

/** The visitor's own allowance is used up. The reset time is only ever the server's. */
export function LimitReached({ detail, resetAt }: { detail?: string; resetAt?: string }) {
  return (
    <div className="alert-banner" role="alert">
      <span>
        <strong>Free-tier AI limit reached.</strong> {detail} Package Health Radar uses a shared free-tier AI provider to
        keep the public application free. Your usage is limited to protect the shared allowance. You can try again when
        your allowance resets{resetAt ? ` (${new Date(resetAt).toLocaleString()})` : ''}, or{' '}
        <a className="link" href={SELF_HOST} target="_blank" rel="noreferrer">
          self-host the application with your own API key
        </a>{' '}
        for greater control.
      </span>
    </div>
  );
}

export function InvestigationError({ error }: { error: ApiError | Error }) {
  const { code, resetAt } = error as ApiError;
  if (code === 'app_quota') return <LimitReached detail={error.message} resetAt={resetAt} />;
  return (
    <div className="alert-banner" role="alert">
      <span>
        <strong>{(code && TITLES[code]) || 'Investigation failed'}.</strong> {error.message}
      </span>
    </div>
  );
}
