import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  Database,
  ExternalLink,
  FolderKanban,
  Github,
  LayoutGrid,
  Menu,
  Plus,
  RefreshCw,
  ShieldCheck,
  X,
} from 'lucide-react';
import {
  addTrackedPackage,
  deleteProject,
  getDatasetSummary,
  getLatestReport,
  getProjects,
  getReport,
  getResearchSummary,
  getStatus,
  getTracked,
  removeTrackedPackage,
} from './api';
import { ImportModal } from './components/ImportModal';
import { OverviewView, type PortfolioRow } from './components/OverviewView';
import { PackageDrawer } from './components/PackageDrawer';
import { ProjectsView } from './components/ProjectsView';
import { ResearchView } from './components/ResearchView';
import { ToastStack } from './components/Toast';
import type {
  AppStatus,
  DatasetSummary,
  ImportManifestResult,
  PackageReport,
  Project,
  ResearchSummary,
  ToastMessage,
  TrackedPackage,
} from './types';

type View = 'overview' | 'projects' | 'research';

export default function App() {
  const [view, setView] = useState<View>('overview');
  const [menuOpen, setMenuOpen] = useState(false);

  const [tracked, setTracked] = useState<TrackedPackage[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [unassigned, setUnassigned] = useState<TrackedPackage[]>([]);
  const [status, setStatus] = useState<AppStatus | null>(null);
  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [research, setResearch] = useState<ResearchSummary | null>(null);

  const [loading, setLoading] = useState(true);
  const [globalError, setGlobalError] = useState('');
  const [projectFilterLink, setProjectFilterLink] = useState('all');

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerReport, setDrawerReport] = useState<PackageReport | null>(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState('');

  const [checkingName, setCheckingName] = useState<string | null>(null);
  const [showImport, setShowImport] = useState(false);

  const [batchState, setBatchState] = useState<{
    active: boolean;
    done: number;
    total: number;
    current: string;
  } | null>(null);
  const cancelBatchRef = useRef(false);

  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const toastIdRef = useRef(0);

  const pushToast = useCallback((kind: ToastMessage['kind'], text: string) => {
    const id = ++toastIdRef.current;
    setToasts((prev) => [...prev.slice(-3), { id, kind, text }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 3800);
  }, []);

  const refreshCore = useCallback(async () => {
    setLoading(true);
    setGlobalError('');
    try {
      const [trackedRes, projectsRes, statusRes] = await Promise.all([
        getTracked(),
        getProjects(),
        getStatus(),
      ]);
      setTracked(trackedRes.packages);
      setProjects(projectsRes.projects);
      setUnassigned(projectsRes.unassigned_packages);
      setStatus(statusRes);
    } catch (issue) {
      setGlobalError(issue instanceof Error ? issue.message : 'Could not connect to local API.');
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshResearch = useCallback(async () => {
    try {
      const [ds, rs] = await Promise.all([getDatasetSummary(), getResearchSummary()]);
      setDataset(ds);
      setResearch(rs);
    } catch {
      // Non-critical background research stats
    }
  }, []);

  useEffect(() => {
    void refreshCore();
    void refreshResearch();
  }, [refreshCore, refreshResearch]);

  // Build deduplicated portfolio rows with list of project memberships
  const portfolioRows = useMemo<PortfolioRow[]>(() => {
    const projectMap = new Map<string, string[]>();
    for (const project of projects) {
      for (const dep of project.dependencies) {
        const key = dep.package_name.toLowerCase();
        const existing = projectMap.get(key) ?? [];
        if (!existing.includes(project.name)) existing.push(project.name);
        projectMap.set(key, existing);
      }
    }
    return tracked.map((pkg) => ({
      ...pkg,
      projects: projectMap.get(pkg.package_name.toLowerCase()) ?? [],
    }));
  }, [tracked, projects]);

  const trackedSet = useMemo(
    () => new Set(tracked.map((item) => item.package_name.toLowerCase())),
    [tracked],
  );

  const highRiskCount = useMemo(
    () => tracked.filter((item) => (item.score ?? -1) >= 60).length,
    [tracked],
  );

  const openPackage = useCallback(
    async (name: string) => {
      setDrawerOpen(true);
      setDrawerReport(null);
      setDrawerError('');
      setDrawerLoading(true);
      try {
        // Prefer instant local snapshot first; fall back to live check if never checked
        const cached = await getLatestReport(name);
        setDrawerReport(cached);
        setDrawerLoading(false);
      } catch {
        try {
          const live = await getReport(name);
          setDrawerReport(live);
          void refreshCore();
        } catch (issue) {
          setDrawerError(issue instanceof Error ? issue.message : 'Could not load package report.');
        } finally {
          setDrawerLoading(false);
        }
      }
    },
    [refreshCore],
  );

  const recheckPackage = useCallback(
    async (name: string) => {
      setCheckingName(name);
      if (drawerOpen && drawerReport?.name.toLowerCase() === name.toLowerCase()) {
        setDrawerLoading(true);
        setDrawerError('');
      }
      try {
        const live = await getReport(name);
        if (drawerOpen && (!drawerReport || drawerReport.name.toLowerCase() === name.toLowerCase())) {
          setDrawerReport(live);
        }
        await refreshCore();
        pushToast('success', `Checked ${live.name}: ${live.score}/100 (${live.level})`);
      } catch (issue) {
        const msg = issue instanceof Error ? issue.message : 'Live check failed.';
        if (drawerOpen && drawerReport?.name.toLowerCase() === name.toLowerCase()) {
          setDrawerError(msg);
        }
        pushToast('error', `${name}: ${msg}`);
      } finally {
        setCheckingName(null);
        setDrawerLoading(false);
      }
    },
    [drawerOpen, drawerReport, refreshCore, pushToast],
  );

  const handleQuickCheck = useCallback(
    async (name: string, track: boolean) => {
      setDrawerOpen(true);
      setDrawerReport(null);
      setDrawerError('');
      setDrawerLoading(true);
      try {
        const live = await getReport(name);
        setDrawerReport(live);
        if (track) {
          await addTrackedPackage(live.name);
        }
        await refreshCore();
        pushToast(
          'success',
          track
            ? `Checked & tracked ${live.name} (${live.score}/100)`
            : `Checked ${live.name} (${live.score}/100)`,
        );
      } catch (issue) {
        const msg = issue instanceof Error ? issue.message : 'Package lookup failed.';
        setDrawerError(msg);
        pushToast('error', msg);
      } finally {
        setDrawerLoading(false);
      }
    },
    [refreshCore, pushToast],
  );

  const handleToggleTrack = useCallback(
    async (name: string, isTracked: boolean) => {
      try {
        if (isTracked) {
          await removeTrackedPackage(name);
          pushToast('info', `Removed ${name} from watchlist.`);
        } else {
          await addTrackedPackage(name);
          pushToast('success', `Added ${name} to watchlist.`);
        }
        await refreshCore();
      } catch (issue) {
        pushToast('error', issue instanceof Error ? issue.message : 'Could not update watchlist.');
      }
    },
    [refreshCore, pushToast],
  );

  const handleRemovePackage = useCallback(
    async (name: string) => {
      try {
        await removeTrackedPackage(name);
        await refreshCore();
        pushToast('info', `Removed ${name} from watchlist.`);
      } catch (issue) {
        pushToast('error', issue instanceof Error ? issue.message : 'Could not remove package.');
      }
    },
    [refreshCore, pushToast],
  );

  const handleCheckBatch = useCallback(
    async (names: string[], label: string) => {
      if (!names.length) return;
      cancelBatchRef.current = false;
      setBatchState({ active: true, done: 0, total: names.length, current: names[0] });
      let ok = 0;
      let failed = 0;
      for (let i = 0; i < names.length; i++) {
        if (cancelBatchRef.current) break;
        const pkg = names[i];
        setBatchState({ active: true, done: i, total: names.length, current: pkg });
        try {
          await getReport(pkg);
          ok += 1;
        } catch {
          failed += 1;
        }
        setBatchState({ active: true, done: i + 1, total: names.length, current: pkg });
      }
      const wasCancelled = cancelBatchRef.current;
      setBatchState(null);
      await refreshCore();
      pushToast(
        failed ? 'info' : 'success',
        wasCancelled
          ? `Stopped checking ${label}: ${ok} updated.`
          : `Finished checking ${label}: ${ok} updated${failed ? `, ${failed} failed` : ''}.`,
      );
    },
    [refreshCore, pushToast],
  );

  const handleImported = useCallback(
    async (result: ImportManifestResult, checkNow: boolean) => {
      setShowImport(false);
      await refreshCore();
      const extra = result.ignored_entries ? ` (${result.ignored_entries} skipped)` : '';
      pushToast('success', `${result.message}${extra}`);
      if (checkNow && result.added.length > 0) {
        await handleCheckBatch(result.added, result.project_name);
      }
    },
    [refreshCore, handleCheckBatch, pushToast],
  );

  const handleDeleteProject = useCallback(
    async (projectName: string) => {
      try {
        await deleteProject(projectName);
        if (projectFilterLink === projectName) setProjectFilterLink('all');
        await refreshCore();
        pushToast('info', `Deleted project group "${projectName}". Tracked packages remain in watchlist.`);
      } catch (issue) {
        pushToast('error', issue instanceof Error ? issue.message : 'Could not delete project.');
      }
    },
    [projectFilterLink, refreshCore, pushToast],
  );

  function switchView(next: View) {
    setView(next);
    setMenuOpen(false);
    if (next === 'research') void refreshResearch();
  }

  return (
    <div className="app-shell">
      <div className="mobile-topbar">
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 9, fontWeight: 800, fontFamily: 'Plus Jakarta Sans, sans-serif' }}>
          <span className="brand-mark" style={{ width: 28, height: 28, borderRadius: 8 }}>
            <Activity size={16} />
          </span>
          package<span style={{ color: 'var(--mint)' }}>radar</span>
        </span>
        <button className="mobile-menu-btn" onClick={() => setMenuOpen((v) => !v)} aria-label="Toggle navigation">
          {menuOpen ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>

      <div className={`mobile-backdrop ${menuOpen ? 'open' : ''}`} onClick={() => setMenuOpen(false)} />

      <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
        <button className="brand" onClick={() => switchView('overview')}>
          <span className="brand-mark">
            <Activity size={19} />
          </span>
          <span>
            <span className="brand-name">
              package<span>radar</span>
            </span>
            <span className="brand-sub">HEALTH INTELLIGENCE</span>
          </span>
        </button>

        <div className="nav-label">Workspace</div>
        <button
          type="button"
          className={`nav-item ${view === 'overview' ? 'active' : ''}`}
          onClick={() => switchView('overview')}
        >
          <LayoutGrid size={17} />
          Portfolio overview
          {highRiskCount > 0 ? (
            <span className="nav-badge danger">{highRiskCount}</span>
          ) : (
            <span className="nav-badge">{tracked.length}</span>
          )}
        </button>

        <button
          type="button"
          className={`nav-item ${view === 'projects' ? 'active' : ''}`}
          onClick={() => switchView('projects')}
        >
          <FolderKanban size={17} />
          Projects
          <span className="nav-badge">{projects.length}</span>
        </button>

        <button
          type="button"
          className={`nav-item ${view === 'research' ? 'active' : ''}`}
          onClick={() => switchView('research')}
        >
          <Database size={17} />
          Research &amp; data
        </button>

        <button type="button" className="sidebar-cta" onClick={() => { setMenuOpen(false); setShowImport(true); }}>
          <Plus size={15} /> Import manifest
        </button>

        <div className="nav-label" style={{ marginTop: 12 }}>System</div>
        <button
          type="button"
          className="nav-item"
          onClick={() => {
            void refreshCore();
            void refreshResearch();
            pushToast('info', 'Refreshed local snapshots and status.');
          }}
        >
          <RefreshCw size={16} className={loading ? 'spin' : ''} />
          Sync local data
        </button>
        <a className="nav-item" href="/classic">
          <ShieldCheck size={16} />
          Classic view
          <ExternalLink size={12} style={{ marginLeft: 'auto', opacity: 0.6 }} />
        </a>

        <div className="sidebar-status">
          <div className="status-row">
            <span>Local API</span>
            <span className="status-pill">
              <span className={`dot ${status ? 'ok' : 'off'}`} />
              {status ? 'Connected' : 'Offline'}
            </span>
          </div>
          <div className="status-row">
            <span>GitHub token</span>
            <span className="status-pill">
              <span className={`dot ${status?.github_token_configured ? 'ok' : 'warn'}`} />
              {status?.github_token_configured ? 'Ready' : 'Unset'}
            </span>
          </div>
          <div className="status-row">
            <span>AI agent</span>
            <span className="status-pill">
              <span className={`dot ${status?.llm_configured ? 'ok' : 'warn'}`} />
              {status?.llm_configured ? status.llm_provider : 'Not set'}
            </span>
          </div>
          <div className="sidebar-links">
            <span>{status?.snapshot_count ?? 0} snapshots</span>
            <a href="https://github.com/ssaumz/package-health-radar" target="_blank" rel="noreferrer">
              <Github size={13} /> Source
            </a>
          </div>
        </div>
      </aside>

      <main className="main-content">
        {globalError && (
          <div className="alert-banner">
            {globalError}
            <button className="btn btn-sm" style={{ marginLeft: 'auto' }} onClick={() => void refreshCore()}>
              Retry
            </button>
          </div>
        )}

        {view === 'overview' && (
          <OverviewView
            rows={portfolioRows}
            projects={projects}
            loading={loading}
            checkingName={checkingName}
            batchState={batchState}
            initialProjectFilter={projectFilterLink}
            onClearProjectFilter={() => setProjectFilterLink('all')}
            onQuickCheck={handleQuickCheck}
            onOpenPackage={(name) => void openPackage(name)}
            onRecheckPackage={recheckPackage}
            onRemovePackage={handleRemovePackage}
            onCheckBatch={handleCheckBatch}
            onCancelBatch={() => {
              cancelBatchRef.current = true;
            }}
            onOpenImport={() => setShowImport(true)}
          />
        )}

        {view === 'projects' && (
          <ProjectsView
            projects={projects}
            unassigned={unassigned}
            onOpenImport={() => setShowImport(true)}
            onOpenPackage={(name) => void openPackage(name)}
            onFilterInOverview={(projectName) => {
              setProjectFilterLink(projectName);
              setView('overview');
            }}
            onCheckProject={handleCheckBatch}
            onDeleteProject={handleDeleteProject}
            batchActive={Boolean(batchState?.active)}
          />
        )}

        {view === 'research' && (
          <ResearchView dataset={dataset} research={research} loading={loading && !dataset} />
        )}

        <footer className="page-footer">
          <span>Package Health Radar · Evidence-first maintenance monitoring</span>
          <span>
            Heuristic indicator, not a probability of abandonment ·{' '}
            <a href="/classic" style={{ color: 'var(--accent)', textDecoration: 'none' }}>Classic page</a>
          </span>
        </footer>
      </main>

      {drawerOpen && (
        <PackageDrawer
          report={drawerReport}
          loading={drawerLoading}
          error={drawerError}
          tracked={drawerReport ? trackedSet.has(drawerReport.name.toLowerCase()) : false}
          status={status}
          onClose={() => setDrawerOpen(false)}
          onRecheck={recheckPackage}
          onToggleTrack={handleToggleTrack}
          onAnalysisSaved={(name) => {
            pushToast('success', `Saved AI investigation for ${name}.`);
            void refreshCore();
          }}
        />
      )}

      {showImport && (
        <ImportModal
          onClose={() => setShowImport(false)}
          onImported={(result, checkNow) => void handleImported(result, checkNow)}
        />
      )}

      <ToastStack toasts={toasts} />
    </div>
  );
}
