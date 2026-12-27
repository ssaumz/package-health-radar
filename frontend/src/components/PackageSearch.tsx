import { useRef, useState } from 'react';
import { Loader2, Search } from 'lucide-react';
import { config, REPOSITORY, switchMode } from '../mode';
import type { PackageReport } from '../types';
import { isMissing } from '../useReport';
import { formatRelativeTime } from '../utils';
import { Risk } from './ScoreBadge';

const SUGGESTIONS = ['requests', 'django', 'numpy', 'pandas', 'fastapi', 'flask', 'pydantic'];

const SAMPLES = ['demo-legacy-sdk', 'demo-flask-plugin', 'demo-cli-kit', 'demo-http-client'];

/** The app's main action: look up a package, then see its actual report. */
export function PackageSearch({
  sample,
  sampleCount,
  canCheck,
  canEdit,
  sessionKnown,
  authConfigured,
  note,
  recent,
  onSearch,
  onAddOnly,
  onReopen,
  onSignIn,
}: {
  /** The demo looks names up among its own packages and never runs a check. */
  sample: boolean;
  sampleCount: number;
  /** False when this visitor may only open saved reports. */
  canCheck: boolean;
  canEdit: boolean;
  sessionKnown: boolean;
  authConfigured: boolean;
  note: string;
  recent: PackageReport[];
  /** Rejects when there is no report to show. */
  onSearch: (name: string, track: boolean) => Promise<void>;
  onAddOnly: (name: string) => Promise<void>;
  onReopen: (report: PackageReport) => void;
  onSignIn: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [name, setName] = useState('');
  const [track, setTrack] = useState(true);
  const [busy, setBusy] = useState<'check' | 'add' | null>(null);
  const [message, setMessage] = useState<{ kind: 'error' | 'info' | 'success'; text: string; signIn?: boolean; goLive?: boolean } | null>(null);

  async function run(kind: 'check' | 'add') {
    const wanted = name.trim();
    if (!wanted) {
      setMessage({ kind: 'error', text: `Enter a package name first, for example ${sample ? SAMPLES[0] : SUGGESTIONS[0]}.` });
      inputRef.current?.focus();
      return;
    }
    setBusy(kind);
    setMessage(null);
    try {
      if (kind === 'add') {
        await onAddOnly(wanted);
        setMessage({ kind: 'success', text: `${wanted} added. It will be included in the next daily check.` });
      } else {
        await onSearch(wanted, canEdit && track);
      }
      setName('');
    } catch (issue) {
      if (sample) {
        setMessage({
          kind: 'info',
          text: `The demo has no package called ${wanted}. It holds ${sampleCount} fictional packages. Checking real ones needs the live app.`,
          goLive: true,
        });
      } else if (!canCheck && isMissing(issue)) {
        setMessage({
          kind: 'info',
          text: `There is no saved report for ${wanted} yet, and ${authConfigured ? 'new checks on this server are for its owner' : 'new checks are not enabled on this server'}.`,
          signIn: authConfigured,
        });
      } else {
        setMessage({ kind: 'error', text: issue instanceof Error ? issue.message : 'The package lookup failed. Try again.' });
      }
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="lookup" aria-labelledby="lookup-title" data-tour="search">
      <h1 id="lookup-title">{sample ? 'Look up a package' : 'Check the health of a package'}</h1>
      <p className="lookup-intro">
        {sample
          ? `See what raised its score, how the points add up, and the source of each signal. The demo holds ${sampleCount} fictional packages; the live app checks any package on PyPI.`
          : 'Search for any Python package on PyPI to see its maintenance signals: releases, commits, pull requests and unanswered issues, each linked to its source.'}
      </p>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          void run('check');
        }}
      >
        <div className="lookup-row">
          <label className="field">
            <Search size={20} aria-hidden="true" />
            <input
              ref={inputRef}
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                setMessage(null);
              }}
              readOnly={busy !== null}
              placeholder={sample ? `e.g. ${SAMPLES[1]}` : `Package name, e.g. ${SUGGESTIONS[0]}`}
              aria-label="Python package name"
              aria-describedby="lookup-status"
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={100}
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy !== null}>
            {sample ? 'Look up package' : busy === 'check' ? 'Checking…' : 'Check package'}
          </button>
        </div>

        <div className="suggestions" role="group" aria-label={sample ? 'Sample packages' : 'Popular packages'}>
          <span>{sample ? 'Sample packages' : 'Popular packages'}</span>
          {(sample ? SAMPLES : SUGGESTIONS).map((item) => (
            <button
              key={item}
              type="button"
              disabled={busy !== null}
              aria-label={`Fill in ${item}`}
              aria-pressed={name === item}
              onClick={() => {
                setName(item);
                setMessage(null);
                inputRef.current?.focus();
              }}
            >
              {item}
            </button>
          ))}
        </div>

        {canEdit && (
          <div className="lookup-owner">
            <label className="checkbox">
              <input type="checkbox" checked={track} onChange={(event) => setTrack(event.target.checked)} />
              Add to my watchlist after checking
            </label>
            <button type="button" className="link" disabled={busy !== null} onClick={() => void run('add')}>
              {busy === 'add' ? 'Adding…' : 'Add without checking'}
            </button>
          </div>
        )}
      </form>

      <div id="lookup-status" className="lookup-status" role="status">
        {busy === 'check' ? (
          <p>
            <Loader2 size={16} className="spin" aria-hidden="true" />{' '}
            {canCheck
              ? `Checking ${name.trim()}. Reading PyPI and GitHub usually takes a few seconds.`
              : `Looking for a saved report on ${name.trim()}.`}
          </p>
        ) : message && !(message.signIn && canCheck) ? (
          <p className={message.kind}>
            {message.text}{' '}
            {message.signIn && (
              <button type="button" className="link" onClick={onSignIn}>
                Sign in to check it
              </button>
            )}
            {message.goLive &&
              (config.liveAvailable ? (
                <button type="button" className="link" onClick={() => switchMode('live')}>
                  Check real packages
                </button>
              ) : (
                <a className="link" href={`${REPOSITORY}#quickstart`} target="_blank" rel="noreferrer">
                  Run it yourself
                </a>
              ))}
          </p>
        ) : sample ? null : canCheck ? (
          note && <p>{note}</p>
        ) : (
          sessionKnown &&
          (!authConfigured ? (
            <p>
              New checks are not enabled on this server.{' '}
              <a className="link" href={`${REPOSITORY}#self-hosting`} target="_blank" rel="noreferrer">
                How to run your own
              </a>
            </p>
          ) : (
            <p>
              Without signing in, search opens reports that are already saved.{' '}
              <button type="button" className="link" onClick={onSignIn}>
                Sign in to run new checks
              </button>
            </p>
          ))
        )}
      </div>

      {recent.length > 0 && (
        <div className="recent">
          <h2>Recently checked in this tab</h2>
          <ul>
            {recent.map((report) => (
              <li key={report.name}>
                <button type="button" onClick={() => onReopen(report)}>
                  <span className="mono">{report.name}</span>
                  <Risk score={report.score} />
                  <span className="muted small">{formatRelativeTime(report.checked_at)}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
