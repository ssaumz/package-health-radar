import '@fontsource-variable/archivo/wdth.css';
import { ArrowRight } from 'lucide-react';
import { Brand } from '../components/Brand';
import { OverviewView } from '../components/OverviewView';
import { PackageSearch } from '../components/PackageSearch';
import data from '../demo/data.json' with { type: 'json' };
import { config, REPOSITORY, switchMode } from '../mode';
import { buildPortfolio, riskiestFirst, summarizeRisk } from '../portfolio';
import { goTo, reportHash, viewHash } from '../route';
import { SCORE_RULES } from '../scoring';
import { requestTour } from '../tour/tour';
import { formatShortDate, scoreLabel, scoreTier } from '../utils';
import './landing.css';
import { Scoreboard } from './Scoreboard';
import { tone } from './tone';

function openDemo() {
  requestTour(window.localStorage, window.sessionStorage);
  if (config.mode === 'demo') goTo('overview');
  else switchMode('demo');
}

function openLive() {
  if (config.mode === 'live') goTo('overview');
  else switchMode('live');
}

const rows = buildPortfolio(data.tracked, data.projects);
const nothing = () => undefined;
const later = async () => undefined;

/** Product UI used as a picture: sample data, no focus, no clicks, hidden from screen readers. */
function Picture({ className, children }: { className: string; children: React.ReactNode }) {
  return (
    <div className={className} aria-hidden="true" {...({ inert: '' } as object)}>
      {children}
    </div>
  );
}

const flaskReport = data.reports['demo-flask-plugin'];
const legacyHistory = data.history['demo-legacy-sdk'];
const legacyFinding = data.investigations['demo-legacy-sdk'][0].findings[0];

/** A number on the color of its result. */
function Tile({ value, fill, children }: { value: string | number; fill: string; children?: React.ReactNode }) {
  return (
    <span className={`tile ${fill}`}>
      <strong>{value}</strong>
      {children}
    </span>
  );
}

const EXPOSURE = [
  ['high', 'to review'],
  ['medium', 'with some signals'],
  ['low', 'with few signals'],
  ['unchecked', 'not checked'],
] as const;

const FEATURES = [
  {
    title: 'Which packages need attention',
    detail: 'Packages are ranked by risk, so the few worth your time are at the top.',
    link: ['Open the sample watchlist', viewHash('overview')],
    picture: (
      <ul className="ranked">
        {[...rows].sort(riskiestFirst).slice(0, 3).map((row) => (
          <li key={row.package_name}>
            <Tile value={row.score ?? 0} fill={scoreTier(row.score)} />
            <span>
              <b>{row.package_name}</b>
              {scoreLabel(row.score)}
            </span>
          </li>
        ))}
      </ul>
    ),
  },
  {
    title: 'Why a package got its score',
    detail: 'A report shows the points each signal added, with a link to its source.',
    link: ['Open a sample report', reportHash({ name: 'demo-flask-plugin', tab: 'signals' })],
    picture: (
      <div className="tiles sum">
        {flaskReport.signals
          .filter((signal) => signal.points > 0)
          .map((signal, index) => (
            <Tile key={signal.label} value={`${index ? '+' : ''}${signal.points}`} fill={tone(signal.points)}>
              {signal.label === 'Latest release' ? `Released ${signal.value}` : `${signal.value} commits in a year`}
            </Tile>
          ))}
        <Tile value={`=${flaskReport.score}`} fill={scoreTier(flaskReport.score)}>
          {scoreLabel(flaskReport.score)}
        </Tile>
      </div>
    ),
  },
  {
    title: 'What has changed',
    detail: 'Compare each check with the one before it. A sharp rise raises an alert.',
    link: ['See a sample history', reportHash({ name: 'demo-legacy-sdk', tab: 'history' })],
    picture: (
      <div className="tiles">
        {legacyHistory.slice(1, 4).map((check) => (
          <Tile key={check.checked_at} value={check.score} fill={scoreTier(check.score)}>
            {formatShortDate(check.checked_at)}
          </Tile>
        ))}
      </div>
    ),
  },
  {
    title: 'Which project is exposed',
    detail: 'Import a manifest to see how much risk each codebase carries.',
    link: ['See the sample projects', viewHash('projects')],
    picture: data.projects.map((project) => {
      const risk = summarizeRisk(project.dependencies);
      return (
        <div className="exposed" key={project.name}>
          <p>
            <b>{project.name.replace('Sample: ', '')}</b> {risk.high} of {risk.total} need{risk.high === 1 ? 's' : ''} review
          </p>
          <div>
            {EXPOSURE.filter(([level]) => risk[level])
              .map(([level]) => (
                <span key={level} className={level} style={{ flex: risk[level] }}>
                  {risk[level]}
                </span>
              ))}
          </div>
          <small>
            {EXPOSURE.filter(([level]) => risk[level])
              .map(([level, words]) => `${risk[level]} ${words}`)
              .join(', ')}
          </small>
        </div>
      );
    }),
  },
  {
    title: 'What people have said',
    detail: 'An optional AI investigation searches public issues. Every quote is matched to its source.',
    link: ['Read a sample investigation', reportHash({ name: 'demo-legacy-sdk', tab: 'investigation' })],
    picture: (
      <blockquote>
        “{legacyFinding.quote}”<cite>Issue: {legacyFinding.source_title}</cite>
      </blockquote>
    ),
  },
];

const STEPS = [
  ['Add your packages', 'Search for a package by name, or import a requirements.txt or pyproject.toml. Nothing gets installed.'],
  ['Collect public signals', 'Each check reads PyPI and GitHub: archive status, releases, commits, pull requests and issues.'],
  ['Apply the rules', 'Fixed, published rules turn those signals into one score from 0 to 100. No AI is involved in the score.'],
  ['Review the evidence', 'Follow the source beside each signal, or run an investigation of public discussions, then decide.'],
];

const BANDS = [
  ['low', '0–29', 'Few signals', 'Nothing much stands out.'],
  ['medium', '30–59', 'Some signals', 'Worth keeping an eye on.'],
  ['high', '60–100', 'Needs review', 'Look at the evidence before relying on it.'],
] as const;

/** Each step a rule can reach, drawn to scale on the same 0 to 100 track. */
function RuleTrack({ points }: { points: readonly number[] }) {
  return (
    <span className="track" aria-label={`Adds ${points.join(' or ')} points`} role="img">
      {points.map((value, index) => (
        <i key={value} className={tone(value)} style={{ width: `${value - (points[index - 1] ?? 0)}%` }}>
          {value}
        </i>
      ))}
    </span>
  );
}

export function LandingPage() {
  return (
    <div className="landing">
      <div className="ld-hero">
        <header className="ld-bar">
          <Brand />
          <nav aria-label="Product">
            <a href="#features">Features</a>
            <a href="#how-it-works">How it works</a>
          </nav>
        </header>
        <div className="ld-lead">
          <h1>Know what’s happening beneath your dependencies.</h1>
          <p>
            Five fixed rules judge how well a Python package is maintained. Every mark links to its source. These
            packages are fictional.
          </p>
          <div className="ld-actions">
            <button type="button" className="ld-btn" onClick={openDemo}>
              Explore the demo
            </button>
            <a className="ld-btn plain" href="#how-it-works">
              How it works
            </a>
          </div>
        </div>
        <Scoreboard onDemo={openDemo} />
      </div>

      <main>
        <section className="ld-how" id="how-it-works" aria-labelledby="how-title">
          <h2 id="how-title">How it works</h2>
          <ol className="ld-steps">
            {STEPS.map(([title, detail]) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{detail}</p>
              </li>
            ))}
          </ol>

          <div className="ld-rules">
            <h3>The five rules</h3>
            <p>Each one can add points, drawn here against the full 100. A higher score means more signs of trouble.</p>
            <ul>
              {SCORE_RULES.map(({ sign, points, note }) => (
                <li key={sign}>
                  <strong>{sign}</strong>
                  <span>{note}</span>
                  <RuleTrack points={points} />
                </li>
              ))}
            </ul>
          </div>
          <div className="ld-scale">
            <h3 className="sr-only">What the score means</h3>
            <ul>
              {BANDS.map(([tier, range, label, meaning]) => (
                <li key={tier} className={tier}>
                  <strong>{range}</strong>
                  <b>{label}</b>
                  <span>{meaning}</span>
                </li>
              ))}
            </ul>
            <p>The points are added up and stop at 100. The score is a guide for people, not a prediction.</p>
          </div>
        </section>

        <section className="ld-climb" aria-labelledby="climb-title">
          <div>
            <h2 id="climb-title">One package, five checks</h2>
            <p>
              Releases and commits slowed first. Then pull requests and issues went unanswered. The fifth check found the
              repository archived.
            </p>
          </div>
          <figure>
            <ol>
              {legacyHistory.map((check) => (
                <li key={check.checked_at} className={scoreTier(check.score)} style={{ '--score': check.score } as React.CSSProperties}>
                  <strong>{check.score}</strong>
                  <span className="sr-only">{scoreLabel(check.score)}</span>
                  <time dateTime={check.checked_at}>{formatShortDate(check.checked_at)}</time>
                </li>
              ))}
            </ol>
            <figcaption>Monthly risk scores of demo-legacy-sdk, a fictional package.</figcaption>
          </figure>
        </section>

        <section className="ld-inside" aria-labelledby="preview-title">
          <header>
            <h2 id="preview-title">A look inside Package Health Radar</h2>
            <p>
              Look up a package, or start with the ones that need review. Every report shows how its score adds up and
              where each signal came from.
            </p>
          </header>
          <figure>
            <figcaption>Sample dashboard preview</figcaption>
            <Picture className="preview-screen">
              <div className="preview-nav">
                <Brand />
                <span>Overview</span>
                <span>Projects</span>
                <span>Research &amp; data</span>
              </div>
              <OverviewView
                sample
                canEdit={false}
                intro={
                  <PackageSearch
                    sample
                    sampleCount={rows.length}
                    canCheck={false}
                    canEdit={false}
                    sessionKnown
                    authConfigured={false}
                    note=""
                    recent={[]}
                    onSearch={later}
                    onAddOnly={later}
                    onReopen={nothing}
                    onSignIn={nothing}
                  />
                }
                rows={rows}
                projects={data.projects}
                loading={false}
                failed={false}
                checkingName={null}
                batchState={null}
                initialProjectFilter="all"
                onClearProjectFilter={nothing}
                onOpenPackage={nothing}
                onRecheckPackage={later}
                onRemovePackage={later}
                onCheckBatch={later}
                onOpenImport={nothing}
              />
            </Picture>
          </figure>
        </section>

        <section className="ld-find" id="features" aria-labelledby="features-title">
          <h2 id="features-title">What you can find out</h2>
          <ul>
            {FEATURES.map(({ title, detail, link: [label, hash], picture }) => (
              <li key={title}>
                <div>
                  <h3>{title}</h3>
                  <p>{detail}</p>
                  <a href={`?mode=demo${hash}`}>
                    {label} <ArrowRight size={17} aria-hidden="true" />
                  </a>
                </div>
                <Picture className="find-picture">{picture}</Picture>
              </li>
            ))}
          </ul>
        </section>

        <section className="ld-built" aria-labelledby="built-title">
          <h2 id="built-title">How it is built</h2>
          <div>
            <p>
              A FastAPI and SQLite backend collects the signals and applies the rules. The interface is React and
              TypeScript. The AI investigation runs apart from the score, with limited steps and word-for-word checks on
              every quote. Automated tests cover both sides.
            </p>
            <a className="ld-btn plain" href={REPOSITORY} target="_blank" rel="noreferrer">
              View the source on GitHub
            </a>
          </div>
        </section>
      </main>

      <footer className="ld-foot">
        <div className="ld-close">
          <h2>Judge a package yourself</h2>
          <p>The demo holds {rows.length} fictional packages. The tour takes about a minute, with no sign-up or API key.</p>
          <button type="button" className="ld-btn" onClick={openDemo}>
            Explore the demo
          </button>
        </div>
        <nav aria-label="Project links">
          <span>Package Health Radar</span>
          {config.liveAvailable && (
            <button type="button" onClick={openLive}>
              Check a real package
            </button>
          )}
          <a href={REPOSITORY} target="_blank" rel="noreferrer">
            GitHub
          </a>
          <a href={`${REPOSITORY}#readme`} target="_blank" rel="noreferrer">
            Documentation
          </a>
          <a href={`${REPOSITORY}/issues`} target="_blank" rel="noreferrer">
            Report an issue
          </a>
        </nav>
      </footer>
    </div>
  );
}
