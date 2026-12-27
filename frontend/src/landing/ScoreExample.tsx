import { useState } from 'react';
import { ScoreScale } from '../components/ScoreBadge';
import data from '../demo/data.json' with { type: 'json' };
import { reportHash } from '../route';
import { scoreSum } from '../scoring';
import { scoreLabel } from '../utils';

const PACKAGES = ['demo-legacy-sdk', 'demo-flask-plugin', 'demo-cli-kit', 'demo-http-client'] as const;

/** The scored signals, in rule order, with the sample page each one links to. */
const JUDGED = [
  ['Published maintenance status', 'repository'],
  ['Latest release', 'releases'],
  ['Commits in last year', 'commits'],
  ['Stale open pull requests', 'stale-pulls'],
  ['Unanswered stale issues', 'unanswered-issues'],
] as const;

/** Pick a sample package and see which signals added points, as a report shows it. */
export function ScoreExample() {
  const [name, setName] = useState<(typeof PACKAGES)[number]>(PACKAGES[0]);
  const { signals, score } = data.reports[name];
  const sum = scoreSum(signals, score);

  return (
    <div className="example">
      <div className="example-pick" role="group" aria-label="Pick a sample package">
        {PACKAGES.map((item) => (
          <button key={item} type="button" aria-pressed={item === name} onClick={() => setName(item)}>
            {item}
          </button>
        ))}
      </div>
      <ul>
        {JUDGED.map(([label, source]) => {
          const signal = signals.find((item) => item.label === label);
          return (
            <li key={label}>
              <a href={`?mode=demo${reportHash({ name, tab: 'signals', source })}`}>
                {label}
                <span className="sr-only">, open the sample source</span>
              </a>
              <span>{signal?.value}</span>
              <strong className={signal?.points ? 'added' : ''}>{signal?.points ? `+${signal.points}` : '0'}</strong>
            </li>
          );
        })}
      </ul>
      <div className="example-total">
        <div>
          <p>
            {sum && sum.parts.length > 1 ? `${sum.parts.join(' + ')} = ${sum.total}` : `${sum?.total ?? score} points`}
          </p>
          <p className="muted small">{sum && sum.total > 100 ? 'The score stops at 100.' : 'Points are added up, to 100 at most.'}</p>
          <a className="link small" href={`?mode=demo${reportHash({ name, tab: 'signals' })}`}>
            Open the full report
          </a>
        </div>
        <ScoreScale score={score} />
      </div>
      <p className="sr-only" role="status">
        {name}: {score} of 100, {scoreLabel(score)}
      </p>
    </div>
  );
}
