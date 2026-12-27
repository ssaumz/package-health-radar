import { LANDING_HASH } from '../route';

export function Brand() {
  return (
    <a className="brand" href={LANDING_HASH} title="About Package Health Radar">
      <svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true">
        <g fill="none" strokeWidth="2.75" strokeLinecap="round" stroke="currentColor">
          <path d="M5 25A20 20 0 0 1 25 5" opacity="0.45" />
          <path d="M13 25a12 12 0 0 1 12-12" />
        </g>
        <circle cx="24" cy="24" r="4" fill="var(--risk)" />
      </svg>
      Package Health Radar
    </a>
  );
}
