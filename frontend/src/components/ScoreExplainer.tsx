import rows from '../scoreRules.json' with { type: 'json' };
import type { PackageReport } from '../types';
import { scoreLabel } from '../utils';

/** What this score means, and the rules behind it. The rows are tested against app/scoring.py. */
export function ScoreExplainer({ report }: { report: PackageReport }) {
  const found =
    report.score >= 60 ? 'Several maintenance-risk signals were detected.'
    : report.score >= 30 ? 'Some maintenance-risk signals were detected.'
    : report.score > 0 ? 'Few maintenance-risk signals were detected.'
    : 'No qualifying risk signal was detected. That does not guarantee the package is healthy or secure.';
  return (
    <>
      <p className="score-meaning">
        <strong>
          {report.score} of 100: {scoreLabel(report.score).toLowerCase()}.
        </strong>{' '}
        {found}
      </p>
      <details className="disclosure">
        <summary>How is this score calculated?</summary>
        <ul className="plain">
          <li>The score runs from 0 to 100. Higher means more maintenance-risk signals; lower means fewer.</li>
          <li>Only signals that meet a rule below add points, and the total stops at 100.</li>
          <li>Other facts are shown for context and do not change the score.</li>
          <li>A score of 0 does not guarantee that a package is healthy or secure.</li>
        </ul>
        <table>
          <thead>
            <tr>
              <th>Signal</th>
              <th>Points</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.signal}>
                <td>{row.signal}</td>
                <td>+{row.points}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Only the highest matching release row and commit row count. “Stale” and “unanswered” mean not updated for 90
          days, and unanswered issues also have no comments. Commits are counted from the latest 100. A project with no
          GitHub release gets no release points.
        </p>
        <p>
          These weights are this project’s own rules. They are not an industry standard or a validated probability of
          abandonment.
        </p>
      </details>
    </>
  );
}
