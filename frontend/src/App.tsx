import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowUpRight, Database, FolderKanban, LayoutGrid, LogIn, LogOut, Menu, Plus, RefreshCw, X } from 'lucide-react';
import {
  AUTH_EXPIRED_EVENT,
  ApiError,
  addTrackedPackage,
  deleteProject,
  getDatasetSummary,
  getLatestReport,
  getProjects,
  getReport,
  getResearchSummary,
  getSession,
  getStatus,
  getTracked,
  logout,
  removeTrackedPackage,
} from './api';
import { BatchProgress, type BatchState } from './components/BatchProgress';
import { ImportModal } from './components/ImportModal';
import { LoginModal } from './components/LoginModal';
import { OverviewView, type PortfolioRow } from './components/OverviewView';
import { PackageDrawer } from './components/PackageDrawer';
import { ProjectsView } from './components/ProjectsView';
import { ResearchView } from './components/ResearchView';
import { ModeBanner } from './components/ModeBanner';
import { ToastStack } from './components/Toast';
import { config, switchMode } from './mode';
import type {
  AppStatus,
  DatasetSummary,
  ImportManifestResult,
  PackageReport,
  Project,
  ResearchSummary,
  Session,
  ToastMessage,
  TrackedPackage,
} from './types';

type View = 'overview' | 'projects' | 'research';

function Brand({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="brand" onClick={onClick}>
      <svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill="var(--elevated)" />
        <g fill="none" strokeWidth="2.5" strokeLinecap="round">
          <path d="M7 23A16 16 0 0 1 23 7" stroke="var(--blue)" />
          <path d="M13 23a10 10 0 0 1 10-10" stroke="var(--blue-bright)" />
        </g>
        <circle cx="22" cy="22" r="3.5" fill="var(--blue-icy)" />
      </svg>
      Package Health Radar
    </button>
  );
}

export default function App() {
  const [view, setView] = useState<View>('overview');
  const [menuOpen, setMenuOpen] = useState(false);

  const [tracked, setTracked] = useState<TrackedPackage[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [unassigned, setUnassigned] = useState<TrackedPackage[]>([]);
  const [status, setStatus] = useState<AppStatus | null>(null);
  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [research, setResearch] = useState<ResearchSummary | null>(null);

  const [researchLoading, setResearchLoading] = useState(true);
  const [researchError, setResearchError] = useState('');

  const [loading, setLoading] = useState(true);
  const [globalError, setGlobalError] = useState('');
  const [projectFilterLink, setProjectFilterLink] = useState('all');

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerReport, setDrawerReport] = useState<PackageReport | null>(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState('');

  const [checkingName, setCheckingName] = useState<string | null>(null);
  const [showImport, setShowImport] = useState(false);
  const [showLogin, setShowLogin] = useState(false);
  // UI only: the server enforces access on every write.
  const [isOwner, setIsOwner] = useState(false);
  const [authConfigured, setAuthConfigured] = useState(true);
  const isOwnerRef = useRef(false);
  isOwnerRef.current = isOwner;
  const [session, setSession] = useState<Session | null>(null);

  const [batchState, setBatchState] = useState<BatchState | null>(null);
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
      return true;
    } catch (issue) {
      setGlobalError(issue instanceof Error ? issue.message : 'Could not connect to local API.');
      return false;
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshResearch = useCallback(async () => {
    setResearchLoading(true);
    setResearchError('');
    try {
      const [ds, rs] = await Promise.all([getDatasetSummary(), getResearchSummary()]);
      setDataset(ds);
      setResearch(rs);
    } catch (issue) {
      setResearchError(issue instanceof Error ? issue.message : 'Could not load research data.');
    } finally {
      setResearchLoading(false);
    }
  }, []);

  const refreshSession = useCallback(async () => {
    try {
      const next = await getSession();
      setSession(next);
      setIsOwner(next.authenticated);
      setAuthConfigured(next.configured);
    } catch {
      setSession(null);
      setIsOwner(false);
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  // What to offer. The server enforces every limit regardless.
  const checksLeft = session?.quota?.check.remaining ?? 0;
  const canCheck = isOwner || Boolean(session?.demo);
  const checkNote = session?.quota
    ? `${checksLeft} of ${session.quota.check.limit} live checks left today${isOwner ? '' : '. Results are not saved'}.`
    : '';

  useEffect(() => {
    function onExpired() {
      cancelBatchRef.current = true;
      setIsOwner(false);
      setShowImport(false);
      if (isOwnerRef.current) pushToast('info', 'Your session ended. Sign in again to continue.');
      void refreshSession(); // picks up a visitor token
    }
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
  }, [pushToast, refreshSession]);

  async function handleSignOut() {
    cancelBatchRef.current = true;
    try {
      await logout();
    } catch (issue) {
      pushToast('error', issue instanceof Error ? issue.message : 'Could not sign out.');
      return;
    }
    setIsOwner(false);
    setShowImport(false);
    await refreshSession();
    pushToast('info', 'Signed out.');
  }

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
      } catch (cachedIssue) {
        if (!isOwner) {
          const reason = cachedIssue instanceof Error ? cachedIssue.message : 'Could not load package report.';
          setDrawerError(canCheck ? `${reason} Use the check box on the overview to run a live check.` : reason);
          setDrawerLoading(false);
          return;
        }
        try {
          const live = await getReport(name);
          setDrawerReport(live);
          void refreshCore();
        } catch (issue) {
          setDrawerError(issue instanceof Error ? issue.message : 'Could not load package report.');
        } finally {
          setDrawerLoading(false);
          void refreshSession();
        }
      }
    },
    [isOwner, canCheck, refreshCore, refreshSession],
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
        void refreshSession();
      }
    },
    [drawerOpen, drawerReport, refreshCore, pushToast, refreshSession],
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
        void refreshSession();
      }
    },
    [refreshCore, pushToast, refreshSession],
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
      let halted = false;
      for (let i = 0; i < names.length; i++) {
        if (cancelBatchRef.current) break;
        const pkg = names[i];
        setBatchState({ active: true, done: i, total: names.length, current: pkg });
        try {
          await getReport(pkg);
          ok += 1;
        } catch (issue) {
          failed += 1;
          // A spent quota or GitHub budget would refuse every later package too.
          if (issue instanceof ApiError && (issue.status === 429 || issue.code === 'github_rate_limited')) {
            pushToast('error', issue.message);
            halted = true;
            break;
          }
        }
        setBatchState({ active: true, done: i + 1, total: names.length, current: pkg });
      }
      const wasCancelled = cancelBatchRef.current;
      setBatchState(null);
      void refreshSession();
      await refreshCore();
      pushToast(
        failed ? 'info' : 'success',
        wasCancelled || halted
          ? `Stopped checking ${label}: ${ok} updated${halted ? `, ${names.length - ok} not updated` : ''}.`
          : `Finished checking ${label}: ${ok} updated${failed ? `, ${failed} failed` : ''}.`,
      );
    },
    [refreshCore, pushToast, refreshSession],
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

  async function syncLocalData() {
    void refreshResearch();
    if (await refreshCore()) pushToast('info', 'Data refreshed.');
  }

  const demoMode = config.mode === 'demo';
  const apiState = globalError ? 'offline' : status ? 'connected' : 'connecting';

  function switchView(next: View) {
    setView(next);
    setMenuOpen(false);
    if (next === 'research') void refreshResearch();
  }

  const navItem = (key: View, label: string, icon: React.ReactNode, count?: number) => (
    <button
      type="button"
      className="nav-item"
      aria-current={view === key ? 'page' : undefined}
      onClick={() => switchView(key)}
    >
      {icon}
      {label}
      {count !== undefined && <span className="nav-count">{count}</span>}
    </button>
  );

  return (
    <div className="app-shell">
      <div className="mobile-topbar">
        <Brand onClick={() => switchView('overview')} />
        <button
          type="button"
          className="btn btn-icon"
          onClick={() => setMenuOpen((v) => !v)}
          aria-label="Toggle navigation"
          aria-expanded={menuOpen}
        >
          {menuOpen ? <X size={16} /> : <Menu size={16} />}
        </button>
      </div>

      {menuOpen && <div className="mobile-backdrop" onClick={() => setMenuOpen(false)} />}

      <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
        <Brand onClick={() => switchView('overview')} />

        <nav aria-label="Main">
          {navItem('overview', 'Overview', <LayoutGrid size={16} />, status ? tracked.length : undefined)}
          {navItem('projects', 'Projects', <FolderKanban size={16} />, status ? projects.length : undefined)}
          {navItem('research', 'Research & data', <Database size={16} />)}
        </nav>

        <div className="nav-secondary">
          {isOwner && (
            <button
              type="button"
              className="nav-item"
              onClick={() => {
                setMenuOpen(false);
                setShowImport(true);
              }}
            >
              <Plus size={16} /> Import manifest
            </button>
          )}
          {!demoMode && <button type="button" className="nav-item" disabled={loading} onClick={() => void syncLocalData()}>
            <RefreshCw size={16} className={loading ? 'spin' : ''} /> {config.isStatic ? 'Refresh data' : 'Sync local data'}
          </button>}
          {!demoMode && <button
            type="button"
            className="nav-item"
            onClick={() => {
              setMenuOpen(false);
              if (isOwner) void handleSignOut();
              else setShowLogin(true);
            }}
          >
            {isOwner ? <LogOut size={16} /> : <LogIn size={16} />}
            {isOwner ? 'Sign out' : 'Owner sign in'}
          </button>}
        </div>

        <div className="system-status">
          <h2>System</h2>
          {demoMode ? (
            <dl>
              <div>
                <dt>Data</dt>
                <dd className="warn">Sample</dd>
              </div>
              <div>
                <dt>Server</dt>
                <dd className="plain">Not used</dd>
              </div>
            </dl>
          ) : (
          <dl>
            <div>
              <dt>{config.isStatic ? 'Live server' : 'Local API'}</dt>
              <dd className={apiState === 'connected' ? 'ok' : apiState === 'offline' ? 'bad' : ''}>
                {apiState === 'connected' ? 'Connected' : apiState === 'offline' ? 'Offline' : 'Connecting'}
              </dd>
            </div>
            <div>
              <dt>GitHub token</dt>
              <dd className={status ? (status.github_token_configured ? 'ok' : 'warn') : ''}>
                {status ? (status.github_token_configured ? 'Set' : 'Not set') : 'Unknown'}
              </dd>
            </div>
            <div>
              <dt>AI provider</dt>
              <dd className={status ? (status.llm_configured ? 'ok' : 'warn') : ''}>
                {status ? (status.llm_configured ? status.llm_provider : 'Not set') : 'Unknown'}
              </dd>
            </div>
            <div>
              <dt>Snapshots</dt>
              <dd className="plain">{status?.snapshot_count ?? '—'}</dd>
            </div>
          </dl>
          )}
          <div className="system-links">
            {!config.isStatic && !demoMode ? <a href="/classic">Classic view</a> : <span />}
            <a href="https://github.com/ssaumz/package-health-radar" target="_blank" rel="noreferrer">
              Source <ArrowUpRight size={12} aria-hidden="true" />
            </a>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <ModeBanner mode={config.mode} liveAvailable={config.liveAvailable} />
        {globalError && (
          <div className="alert-banner" role="alert">
            <span>
              <strong>Could not load {config.isStatic ? 'live' : 'local'} data.</strong> {globalError}
            </span>
            <div className="header-actions">
              <button
                className="btn btn-sm"
                disabled={loading}
                onClick={() => {
                  void refreshCore();
                  void refreshSession();
                }}
              >
                Retry
              </button>
              <button className="btn btn-sm" onClick={() => switchMode('demo')}>
                View demo
              </button>
            </div>
          </div>
        )}

        {!demoMode && loading && !status && !globalError && (
          <p className="muted small" role="status">
            Connecting to the live server. A sleeping free host takes about a minute to wake.
          </p>
        )}

        {batchState?.active && (
          <BatchProgress
            batch={batchState}
            onCancel={() => {
              cancelBatchRef.current = true;
            }}
          />
        )}

        {view === 'overview' && (
          <OverviewView
            canEdit={isOwner}
            canCheck={canCheck}
            checkNote={checkNote}
            rows={portfolioRows}
            projects={projects}
            loading={loading}
            failed={Boolean(globalError)}
            checkingName={checkingName}
            batchState={batchState}
            initialProjectFilter={projectFilterLink}
            onClearProjectFilter={() => setProjectFilterLink('all')}
            onQuickCheck={handleQuickCheck}
            onOpenPackage={(name) => void openPackage(name)}
            onRecheckPackage={recheckPackage}
            onRemovePackage={handleRemovePackage}
            onCheckBatch={handleCheckBatch}
            onOpenImport={() => setShowImport(true)}
          />
        )}

        {view === 'projects' && (
          <ProjectsView
            canEdit={isOwner}
            projects={projects}
            unassigned={unassigned}
            loading={loading}
            failed={Boolean(globalError)}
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
          <ResearchView
            dataset={dataset}
            research={research}
            sample={demoMode}
            loading={researchLoading}
            error={researchError}
            onRetry={() => void refreshResearch()}
          />
        )}

        <footer className="page-footer">
          Scores are a transparent heuristic, not a probability of abandonment. Review the linked evidence before
          making a dependency decision.
        </footer>
      </main>

      {drawerOpen && (
        <PackageDrawer
          sample={demoMode}
          canEdit={isOwner}
          canCheck={canCheck}
          aiAllowance={session?.quota?.ai ?? null}
          report={drawerReport}
          loading={drawerLoading}
          error={drawerError}
          tracked={drawerReport ? trackedSet.has(drawerReport.name.toLowerCase()) : false}
          status={status}
          onClose={() => setDrawerOpen(false)}
          onRecheck={recheckPackage}
          onToggleTrack={handleToggleTrack}
          onAnalysisSaved={(name) => {
            pushToast('success', isOwner ? `Saved AI investigation for ${name}.` : `Investigated ${name}. Not saved.`);
            void refreshCore();
          }}
          onQuotaUsed={() => void refreshSession()}
        />
      )}

      {showImport && (
        <ImportModal
          onClose={() => setShowImport(false)}
          onImported={(result, checkNow) => void handleImported(result, checkNow)}
        />
      )}

      {showLogin && (
        <LoginModal
          configured={authConfigured}
          onClose={() => setShowLogin(false)}
          onSignedIn={() => {
            setShowLogin(false);
            setIsOwner(true);
            void refreshSession();
            pushToast('success', 'Signed in as owner.');
          }}
        />
      )}

      <ToastStack toasts={toasts} />
    </div>
  );
}
