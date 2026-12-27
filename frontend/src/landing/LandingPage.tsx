import { ArrowRight } from 'lucide-react';
import { Brand } from '../components/Brand';
import { OverviewView } from '../components/OverviewView';
import { PackageSearch } from '../components/PackageSearch';
import { ProjectHealth } from '../components/ProjectsView';
import { Delta, Risk } from '../components/ScoreBadge';
import data from '../demo/data.json' with { type: 'json' };
import { config, REPOSITORY, switchMode } from '../mode';
import { buildPortfolio, riskiestFirst } from '../portfolio';
import { goTo, reportHash, viewHash } from '../route';
import { pointsText, SCORE_RULES } from '../scoring';
import { requestTour } from '../tour/tour';
import { formatShortDate } from '../utils';
import './landing.css';
import { ScoreExample } from './ScoreExample';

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

const legacyHistory = data.history['demo-legacy-sdk'];
const legacyFinding = data.investigations['demo-legacy-sdk'][0].findings[0];

const FEATURES = [
  {
    title: 'See which packages need attention',
    detail: 'Packages are ranked by risk, so the few worth your time are at the top.',
    link: ['Open the sample watchlist', viewHash('overview')],
    picture: (
      <ul className="sample-rows">
        {[...rows].sort(riskiestFirst).slice(0, 3).map((row) => (
          <li key={row.package_name}>
            <span className="mono">{row.package_name}</span>
            <Risk score={row.score} />
          </li>
        ))}
      </ul>
    ),
  },
  {
    title: 'Understand why a package got its score',
    detail: 'A report shows the points each signal added, with a link to its source.',
    link: ['Open a sample report', reportHash({ name: 'demo-flask-plugin', tab: 'signals' })],
    picture: (
      <ul className="sample-rows">
        {data.reports['demo-flask-plugin'].signals
          .filter((signal) => signal.points > 0)
          .map((signal) => (
            <li key={signal.label}>
              <span>{signal.label}</span>
              <span>
                {signal.value} <strong className="signal-points">+{signal.points}</strong>
              </span>
            </li>
          ))}
        <li>
          <span className="mono">demo-flask-plugin</span>
          <Risk score={data.reports['demo-flask-plugin'].score} />
        </li>
      </ul>
    ),
  },
  {
    title: 'Track what has changed',
    detail: 'Compare each check with the one before it. A sharp rise raises an alert.',
    link: ['See a sample history', reportHash({ name: 'demo-legacy-sdk', tab: 'history' })],
    picture: (
      <ul className="sample-rows">
        {legacyHistory.slice(-3).map((check, index, shown) => (
          <li key={check.checked_at}>
            <span>{formatShortDate(check.checked_at)}</span>
            <span>
              {index > 0 && <Delta delta={check.score - shown[index - 1].score} />} <strong>{check.score}</strong>
            </span>
          </li>
        ))}
      </ul>
    ),
  },
  {
    title: 'Know which project is exposed',
    detail: 'Import a manifest to see how much risk each codebase carries.',
    link: ['See the sample projects', viewHash('projects')],
    picture: data.projects.map((project) => (
      <div className="sample-project" key={project.name}>
        <span>{project.name.replace('Sample: ', '')}</span>
        <ProjectHealth deps={project.dependencies} />
      </div>
    )),
  },
  {
    title: 'Read what people have said',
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

export function LandingPage() {
  return (
    <div className="landing">
      <header className="landing-bar">
        <Brand />
        <nav aria-label="Product">
          <a href="#features">Features</a>
          <a href="#how-it-works">How it works</a>
        </nav>
      </header>

      <main>
        <section className="hero">
          <h1>Know what’s happening beneath your dependencies.</h1>
          <p>Check how well a Python package is maintained, with the evidence behind every point.</p>
          <div className="hero-actions">
            <button type="button" className="btn btn-primary btn-large" onClick={openDemo}>
              Explore the demo
            </button>
            {config.liveAvailable ? (
              <button type="button" className="btn btn-large btn-outline" onClick={openLive}>
                Check real packages
              </button>
            ) : (
              <a className="btn btn-large" href="#how-it-works">
                How it works
              </a>
            )}
          </div>
          <p className="muted small">
            No sign-up or API key. The demo uses fictional sample packages; real checks read PyPI and GitHub.
          </p>
          <figure>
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
            <figcaption>Sample dashboard preview. This is a picture; the demo is the working app.</figcaption>
          </figure>
        </section>

        <section className="band" aria-labelledby="example-title">
          <div className="split">
            <div>
              <h2 id="example-title">See how a score adds up</h2>
              <p>
                Five fixed rules look at what PyPI and GitHub show in public. Each one can add points, and each links to
                its source.
              </p>
              <p>Pick a sample package to see what raised its score. These packages are fictional.</p>
            </div>
            <ScoreExample />
          </div>
        </section>

        <section id="features" aria-labelledby="features-title">
          <h2 id="features-title">What you can find out</h2>
          <ul className="features">
            {FEATURES.map(({ title, detail, link: [label, hash], picture }) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{detail}</p>
                <Picture className="feature-picture">{picture}</Picture>
                <a href={`?mode=demo${hash}`}>
                  {label} <ArrowRight size={15} aria-hidden="true" />
                </a>
              </li>
            ))}
          </ul>
        </section>

        <section id="how-it-works" aria-labelledby="how-title">
          <h2 id="how-title">How it works</h2>
          <ol className="steps">
            {STEPS.map(([title, detail]) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{detail}</p>
              </li>
            ))}
          </ol>
          <div className="scoring">
            <div>
              <h3>What the score means</h3>
              <p>A higher score means more signs of trouble. It is a guide for people, not a prediction.</p>
              <ul className="score-bands">
                {BANDS.map(([tier, range, label, meaning]) => (
                  <li key={tier} className={tier}>
                    <strong>{range}</strong>
                    <span>
                      <b>{label}</b> {meaning}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h3>What adds to it</h3>
              <p>Points are added up, and the total stops at 100.</p>
              <ul className="score-rules">
                {SCORE_RULES.map(({ sign, points, note }) => (
                  <li key={sign}>
                    <span>{sign}</span>
                    <strong>{pointsText(points)}</strong>
                    <small>{note}</small>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section className="built" aria-labelledby="built-title">
          <div>
            <h2 id="built-title">How it is built</h2>
            <p>
              A FastAPI and SQLite backend collects the signals and applies the rules. The interface is React and
              TypeScript. The AI investigation runs apart from the score, with limited steps and word-for-word checks on
              every quote. Automated tests cover both sides.
            </p>
          </div>
          <a className="btn btn-large" href={REPOSITORY} target="_blank" rel="noreferrer">
            View the source on GitHub
          </a>
        </section>
      </main>

      <footer className="landing-foot">
        <div className="band">
          <h2>Try it with sample data</h2>
          <p>The demo holds {rows.length} fictional packages. The tour takes about a minute.</p>
          <button type="button" className="btn btn-primary btn-large" onClick={openDemo}>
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
