import { useEffect, useMemo, useState } from 'react';
import {
  Activity, ArrowDownRight, ArrowRight, ArrowUpRight, Boxes, CircleAlert,
  ExternalLink, Github, RefreshCw, Search, ShieldCheck,
} from 'lucide-react';
import { getProjects, getReport, getTracked } from './api';
import type { PackageReport, Project, TrackedPackage } from './types';

type PackageRow = TrackedPackage & { project?: string };

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : 'Not checked';
}

function scoreClass(score: number | null) {
  if (score === null) return 'score unknown';
  if (score >= 60) return 'score high';
  if (score >= 30) return 'score medium';
  return 'score low';
}

function rowsFrom(projects: Project[], unassigned: TrackedPackage[]) {
  const rows: PackageRow[] = projects.flatMap((project) =>
    project.dependencies.map((dependency) => ({ ...dependency, project: project.name })),
  );
  return [...rows, ...unassigned.map((row) => ({ ...row, project: 'Unassigned' }))];
}

export default function App() {
  const [rows, setRows] = useState<PackageRow[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<PackageReport | null>(null);
  const [loadingName, setLoadingName] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function refresh() {
    setLoading(true);
    setError('');
    try {
      const [tracked, projectData] = await Promise.all([getTracked(), getProjects()]);
      setProjects(projectData.projects);
      // Keep packages that are tracked but have not yet been attached to a project.
      const known = new Set(rowsFrom(projectData.projects, projectData.unassigned_packages).map((row) => row.package_name.toLowerCase()));
      const additions = tracked.packages
        .filter((row) => !known.has(row.package_name.toLowerCase()))
        .map((row) => ({ ...row, project: 'Unassigned' }));
      setRows([...rowsFrom(projectData.projects, projectData.unassigned_packages), ...additions]);
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Could not load dashboard data.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void refresh(); }, []);

  const filtered = useMemo(
    () => rows.filter((row) => `${row.package_name} ${row.project}`.toLowerCase().includes(query.toLowerCase())),
    [rows, query],
  );
  const checked = rows.filter((row) => row.checked_at).length;
  const highRisk = rows.filter((row) => (row.score ?? 0) >= 60).length;
  const average = checked ? Math.round(rows.reduce((sum, row) => sum + (row.score ?? 0), 0) / checked) : 0;

  async function openReport(name: string) {
    setLoadingName(name);
    setError('');
    try { setSelected(await getReport(name)); }
    catch (issue) { setError(issue instanceof Error ? issue.message : 'Could not load package report.'); }
    finally { setLoadingName(''); }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/"><span className="brand-icon"><Activity size={19} /></span><span>package<span className="brand-light">radar</span></span></a>
        <div className="side-label">WORKSPACE</div>
        <a className="side-link active" href="#overview"><Boxes size={17} /> Portfolio overview</a>
        <a className="side-link" href="/#tracked-list"><ShieldCheck size={17} /> Original project view</a>
        <div className="sidebar-bottom">
          <div className="status-dot" /> Local API connected when server is running
          <a href="https://github.com/ssaumz/package-health-radar" target="_blank" rel="noreferrer"><Github size={15} /> Source on GitHub <ExternalLink size={13} /></a>
        </div>
      </aside>

      <main className="main-content" id="overview">
        <header className="page-header">
          <div><p className="crumb">DEPENDENCY INTELLIGENCE <span>/</span> OVERVIEW</p><h1>Portfolio overview</h1><p className="subtitle">See maintenance signals across your projects, then open the evidence.</p></div>
          <button className="refresh-button" onClick={() => void refresh()} disabled={loading}><RefreshCw size={16} className={loading ? 'spin' : ''} /> Refresh data</button>
        </header>

        {error && <div className="error-banner"><CircleAlert size={17} /> {error}</div>}

        <section className="metrics" aria-label="Portfolio summary">
          <article className="metric-card"><div className="metric-top"><span>Tracked dependencies</span><Boxes size={17} /></div><strong>{rows.length}</strong><small>across {projects.length} imported projects</small></article>
          <article className="metric-card"><div className="metric-top"><span>Need review</span><CircleAlert size={17} /></div><strong>{highRisk}</strong><small>heuristic score at or above 60</small></article>
          <article className="metric-card"><div className="metric-top"><span>Average score</span><Activity size={17} /></div><strong>{average}<em>/100</em></strong><small>among {checked} checked dependencies</small></article>
          <article className="metric-card"><div className="metric-top"><span>Coverage</span><ShieldCheck size={17} /></div><strong>{rows.length ? Math.round(checked / rows.length * 100) : 0}<em>%</em></strong><small>dependencies with a saved check</small></article>
        </section>

        <section className="portfolio-panel">
          <div className="panel-header"><div><p className="overline">YOUR DEPENDENCY PORTFOLIO</p><h2>Packages to keep an eye on</h2></div><label className="search"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Filter packages or projects" /></label></div>
          <div className="table-wrap"><table><thead><tr><th>PACKAGE</th><th>PROJECT</th><th>RISK SIGNALS</th><th>LAST CHECKED</th><th></th></tr></thead><tbody>
            {filtered.map((row) => <tr key={`${row.project}-${row.package_name}`} onClick={() => void openReport(row.package_name)} tabIndex={0} onKeyDown={(event) => { if (event.key === 'Enter') void openReport(row.package_name); }}>
              <td><div className="package-cell"><span className={scoreClass(row.score)}>{row.score ?? '—'}</span><strong>{row.package_name}</strong></div></td>
              <td><span className="project-pill">{row.project}</span></td>
              <td>{row.alert ? <span className="risk-label"><ArrowUpRight size={14} /> {row.alert}</span> : row.score === null ? <span className="muted">Waiting for first check</span> : <span className="healthy-label"><ArrowDownRight size={14} /> {row.score >= 30 ? 'Review signals' : 'No strong warning'}</span>}</td>
              <td className="date-cell">{formatDate(row.checked_at)}</td>
              <td><button className="row-action" aria-label={`Open ${row.package_name} report`}>{loadingName === row.package_name ? <RefreshCw size={16} className="spin" /> : <ArrowRight size={17} />}</button></td>
            </tr>)}
            {!filtered.length && <tr><td colSpan={5} className="empty">{loading ? 'Loading your dependency portfolio…' : 'No packages match this filter.'}</td></tr>}
          </tbody></table></div>
          <div className="panel-foot"><span><span className="live-dot" /> Updated from saved local checks</span><span>Scores are heuristic indicators, not probabilities</span></div>
        </section>

        {selected && <div className="modal-backdrop" onClick={() => setSelected(null)}><section className="detail-modal" onClick={(event) => event.stopPropagation()}>
          <button className="modal-close" onClick={() => setSelected(null)}>Close</button>
          <p className="overline">PACKAGE EVIDENCE</p><div className="detail-heading"><div><h2>{selected.name}</h2><p>{selected.summary} · {selected.version || 'version unknown'}</p></div><span className={scoreClass(selected.score)}>{selected.score}<small>/100</small></span></div>
          <p className="score-note">{selected.score_note}</p>
          <div className="signal-list">{selected.signals.map((signal) => <article className="signal-row" key={signal.label}><div><strong>{signal.label}</strong><p>{signal.detail}</p></div><span className={signal.effect === 'raises' ? 'signal-risk' : 'signal-context'}>{signal.value}</span></article>)}</div>
          <div className="source-links">{selected.evidence.map((item) => <a href={item.url} target="_blank" rel="noreferrer" key={item.url}>{item.label}<ExternalLink size={13} /></a>)}</div>
          <p className="detail-date">Checked {new Date(selected.checked_at).toLocaleString()}</p>
        </section></div>}

        <footer className="page-foot">Package Health Radar <span>·</span> Evidence first, human review always</footer>
      </main>
    </div>
  );
}
