import { config, REPOSITORY, switchMode } from '../mode';

/** The product's two experiences, always on screen, with the active one filled in. */
export function ModeSwitch() {
  const demo = config.mode === 'demo';
  return (
    <div className="mode-switch" role="group" aria-label="Choose sample data or real packages">
      <button type="button" aria-pressed={demo} onClick={() => !demo && switchMode('demo')}>
        <strong>Demo</strong>
        <span>Fictional sample data</span>
      </button>
      {config.liveAvailable ? (
        <button type="button" aria-pressed={!demo} onClick={() => demo && switchMode('live')}>
          <strong>Check real packages</strong>
          <span>Live PyPI and GitHub</span>
        </button>
      ) : (
        <a href={`${REPOSITORY}#self-hosting`} target="_blank" rel="noreferrer">
          <strong>Check real packages</strong>
          <span>Run your own copy</span>
        </a>
      )}
    </div>
  );
}
