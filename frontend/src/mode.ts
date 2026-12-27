export const REPOSITORY = 'https://github.com/ssaumz/package-health-radar';

export type Mode = 'demo' | 'live';

export type AppConfig = {
  mode: Mode;
  /** False on a static deployment with no backend configured. */
  liveAvailable: boolean;
  /** True when the dashboard is hosted without the backend serving it. */
  isStatic: boolean;
  apiBase: string;
};

/**
 * A static deployment opens on bundled sample data and calls nothing until the visitor
 * asks for live mode. When the backend serves the dashboard, it opens live.
 */
export function resolveConfig(env: Record<string, unknown>, search: string): AppConfig {
  const isStatic = env.VITE_STATIC === 'true';
  const apiUrl = typeof env.VITE_API_URL === 'string' ? env.VITE_API_URL.trim() : '';
  const liveAvailable = !isStatic || apiUrl !== '';
  const requested = new URLSearchParams(search).get('mode');
  const fallback: Mode = isStatic ? 'demo' : 'live';
  const mode: Mode = requested === 'demo' ? 'demo' : requested === 'live' && liveAvailable ? 'live' : fallback;
  return { mode, liveAvailable, isStatic, apiBase: apiUrl.replace(/\/+$/, '') };
}

export const config = resolveConfig(
  import.meta.env ?? {},
  typeof window === 'undefined' ? '' : window.location.search,
);

/** Switching reloads the page, so sample and live state can never mix. */
export function switchMode(mode: Mode): void {
  window.location.assign(`${window.location.pathname}?mode=${mode}#/app`);
}
