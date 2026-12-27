import { switchMode, type Mode } from '../mode';

export function ModeBanner({ mode, liveAvailable }: { mode: Mode; liveAvailable: boolean }) {
  const demo = mode === 'demo';
  return (
    <div className={`mode-banner ${mode}`} role="note">
      <span>
        <strong>{demo ? 'DEMO · SAMPLE DATA' : 'LIVE'}</strong>
        {demo
          ? 'Fictional packages, for exploring the dashboard. Nothing here is a live result.'
          : 'Data from the live server. Checks run when you ask; free hosting does not monitor continuously.'}
      </span>
      {demo && liveAvailable && (
        <button type="button" className="btn btn-sm" onClick={() => switchMode('live')}>
          Try live checks
        </button>
      )}
      {!demo && (
        <button type="button" className="btn btn-sm" onClick={() => switchMode('demo')}>
          View sample demo
        </button>
      )}
    </div>
  );
}
