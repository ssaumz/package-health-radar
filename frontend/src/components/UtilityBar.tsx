import { useEffect, useRef, useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { switchMode, type AppConfig } from '../mode';
import { LANDING_HASH } from '../route';
import type { AppStatus } from '../types';

/** What kind of data is on screen, and every action that is not a place to go. */
export function UtilityBar({
  config,
  status,
  offline,
  isOwner,
  loading,
  onTour,
  onRefresh,
  onSignIn,
  onSignOut,
  showSignIn,
}: {
  showSignIn: boolean;
  config: AppConfig;
  status: AppStatus | null;
  offline: boolean;
  isOwner: boolean;
  loading: boolean;
  onTour: () => void;
  onRefresh: () => void;
  onSignIn: () => void;
  onSignOut: () => void;
}) {
  const demo = config.mode === 'demo';
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Escape') return;
      setOpen(false);
      buttonRef.current?.focus();
    }
    function onOutside(event: Event) {
      if (!menuRef.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onOutside);
    document.addEventListener('focusin', onOutside);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onOutside);
      document.removeEventListener('focusin', onOutside);
    };
  }, [open]);

  const item = (label: string, action: () => void, disabled = false) => (
    <li>
      <button
        type="button"
        disabled={disabled}
        onClick={() => {
          setOpen(false);
          buttonRef.current?.focus();
          action();
        }}
      >
        {label}
      </button>
    </li>
  );

  return (
    <div className="utility">
      <p className={`mode-note ${config.mode}`} role="note">
        <strong>{demo ? 'Demo · Sample data' : 'Live data'}</strong>
        <span>
          {demo
            ? 'Every package here is fictional, and no real package checks are performed.'
            : config.isStatic
              ? 'Real packages. Checks and AI investigations use a limited, shared free allowance.'
              : 'Real packages, from your own server.'}
        </span>
        {demo && config.liveAvailable && (
          <button type="button" className="link" onClick={() => switchMode('live')}>
            Check real packages
          </button>
        )}
      </p>

      <div className="menu" ref={menuRef}>
        <button
          ref={buttonRef}
          type="button"
          className="btn"
          data-tour="help"
          aria-expanded={open}
          aria-controls="utility-menu"
          onClick={() => setOpen(!open)}
        >
          {isOwner ? 'Owner' : 'Menu'} <ChevronDown size={15} aria-hidden="true" />
        </button>
        {open && (
          <div className="menu-panel" id="utility-menu">
            <ul>
              {item('Take the tour', onTour, !status)}
              <li>
                <a href={LANDING_HASH}>About this product</a>
              </li>
              {!demo && item('View the sample demo', () => switchMode('demo'))}
            </ul>
            {!demo && (
              <ul>
                {item(loading ? 'Refreshing…' : config.isStatic ? 'Refresh data' : 'Sync local data', onRefresh, loading)}
                {isOwner ? item('Sign out', onSignOut) : showSignIn && item('Owner sign in', onSignIn)}
              </ul>
            )}
            {!demo && (
              <dl aria-label="Server status">
                <div>
                  <dt>Server</dt>
                  <dd>{offline ? 'Offline' : status ? 'Connected' : 'Connecting…'}</dd>
                </div>
                <div>
                  <dt>GitHub token</dt>
                  <dd>{status ? (status.github_token_configured ? 'Set' : 'Not set') : 'Unknown'}</dd>
                </div>
                <div>
                  <dt>AI provider</dt>
                  <dd>{status ? (status.llm_configured ? status.llm_provider : 'Not set') : 'Unknown'}</dd>
                </div>
                <div>
                  <dt>Saved checks</dt>
                  <dd>{status?.snapshot_count ?? 'Unknown'}</dd>
                </div>
              </dl>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
