import { useEffect, useRef, useState } from 'react';
import data from '../demo/data.json' with { type: 'json' };
import { reportHash } from '../route';
import { SCORE_RULES } from '../scoring';
import { scoreLabel, scoreTier } from '../utils';
import { tone } from './tone';

const PACKAGES = ['demo-legacy-sdk', 'demo-flask-plugin', 'demo-cli-kit', 'demo-http-client'] as const;
const FLIP_MS = 130;

const many = (count: number, one: string, more: string) => `${count} ${count === 1 ? one : more}`;

/** The five scored signals, in rule order, and what each says about a package. */
const JUDGED: { label: string; source: string; from: string; say: (value: string | number, points: number) => string }[] = [
  { label: 'Published maintenance status', source: 'repository', from: 'Repository', say: (_, points) => (points ? 'Repository archived' : 'Not archived') },
  { label: 'Latest release', source: 'releases', from: 'Releases', say: (value) => `Last release ${value}` },
  {
    label: 'Commits in last year',
    source: 'commits',
    from: 'Commits',
    say: (value) => (Number(value) >= 100 ? '100 or more commits in a year' : `${many(Number(value), 'commit', 'commits')} in a year`),
  },
  {
    label: 'Stale open pull requests',
    source: 'stale-pulls',
    from: 'Pull requests',
    say: (value) => `${many(parseInt(String(value), 10), 'pull request', 'pull requests')} left waiting`,
  },
  {
    label: 'Unanswered stale issues',
    source: 'unanswered-issues',
    from: 'Issues',
    say: (value) => `${many(parseInt(String(value), 10), 'issue', 'issues')} left unanswered`,
  },
];

function marksOf(name: (typeof PACKAGES)[number]) {
  const { signals } = data.reports[name];
  return JUDGED.map((rule, index) => {
    const signal = signals.find((item) => item.label === rule.label);
    const points = signal?.points ?? 0;
    return { ...rule, points, most: Math.max(...SCORE_RULES[index].points), text: rule.say(signal?.value ?? 0, points) };
  });
}

/** Pick a sample package: its five marks flip in order and the total counts up. */
export function Scoreboard({ onDemo }: { onDemo: () => void }) {
  const [name, setName] = useState<(typeof PACKAGES)[number]>(PACKAGES[0]);
  const [shown, setShown] = useState(JUDGED.length);
  const [changed, setChanged] = useState(false);
  const [pinned, setPinned] = useState(false);
  const boardRef = useRef<HTMLDivElement>(null);

  const marks = marksOf(name);
  const settled = shown >= marks.length;
  const sum = marks.slice(0, shown).reduce((total, mark) => total + mark.points, 0);
  const score = Math.min(100, sum);
  const tier = scoreTier(score);

  function choose(next: (typeof PACKAGES)[number]) {
    if (next === name) return;
    setName(next);
    setChanged(true);
    setShown(window.matchMedia('(prefers-reduced-motion: reduce)').matches ? JUDGED.length : 0);
  }

  useEffect(() => {
    if (settled) return;
    const timer = window.setTimeout(() => setShown((count) => count + 1), FLIP_MS);
    return () => window.clearTimeout(timer);
  }, [shown, settled]);

  // Once the board has scrolled away, its result stays on screen.
  useEffect(() => {
    const board = boardRef.current;
    if (!board) return;
    const watcher = new IntersectionObserver(([entry]) =>
      setPinned(!entry.isIntersecting && entry.boundingClientRect.bottom <= 0),
    );
    watcher.observe(board);
    return () => watcher.disconnect();
  }, []);

  const verdict = sum > 100 ? `${sum} points. The score stops at 100.` : `${sum} of a possible 100.`;

  return (
    <>
      <div className="board" ref={boardRef}>
        <div className="board-pick" role="group" aria-label="Pick a sample package">
          <span>Pick a sample package</span>
          {PACKAGES.map((item) => (
            <button key={item} type="button" aria-pressed={item === name} onClick={() => choose(item)}>
              {item}
            </button>
          ))}
        </div>
        <ol className="board-marks" aria-label={`Marks for ${name}, a fictional package`}>
          {marks.map((mark, index) => (
            <li key={mark.label} className={`${tone(mark.points)} ${index < shown ? '' : 'down'}`}>
              <a href={`?mode=demo${reportHash({ name, tab: 'signals', source: mark.source })}`}>
                <span className="mark-text">{mark.text}</span>
                <strong>{mark.points}</strong>
                <span className="mark-most">
                  of {mark.most} points
                  <u>
                    {mark.from}
                    <span className="sr-only">, sample source</span>
                  </u>
                </span>
              </a>
            </li>
          ))}
        </ol>
        <a className={`board-total ${tier}`} href={`?mode=demo${reportHash({ name, tab: 'signals' })}`}>
          <span className="total-label">{scoreLabel(score)}</span>
          <strong>{score}</strong>
          <span className="total-note">
            {verdict} <u>Open the report</u>
          </span>
        </a>
        <p className="sr-only" role="status">
          {changed && settled ? `${name} scores ${score} of 100: ${scoreLabel(score)}.` : ''}
        </p>
      </div>

      <div className={`pinned ${pinned ? 'on' : ''}`} aria-hidden={!pinned} {...(pinned ? {} : ({ inert: '' } as object))}>
        <span className={`pinned-total ${tier}`}>{score}</span>
        <span className="pinned-name">
          {name} <b>{scoreLabel(score)}</b>
        </span>
        <span className="pinned-sum">{marks.filter((mark) => mark.points).map((mark) => mark.points).join(' + ') || 'No points added'}</span>
        <button type="button" className="ld-btn" aria-label="Explore the demo" onClick={onDemo}>
          Explore<span className="pinned-long">&nbsp;the demo</span>
        </button>
      </div>
    </>
  );
}
