import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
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
import { Brand } from './components/Brand';
import { BatchProgress, type BatchState } from './components/BatchProgress';
import { LoginModal } from './components/LoginModal';
import { OverviewView } from './components/OverviewView';
import { PackageDrawer } from './components/PackageDrawer';
import { PackageSearch } from './components/PackageSearch';
import { ProjectsView } from './components/ProjectsView';
import { ResearchView } from './components/ResearchView';
import { ToastStack } from './components/Toast';
import { UtilityBar } from './components/UtilityBar';
import { config, REPOSITORY, switchMode } from './mode';
import { buildPortfolio, mostNotable } from './portfolio';
import {
  closeReport,
  closeSource,
  goTo,
  LANDING_HASH,
  navigate,
  openReport,
  openSource,
  reportHash,
  showTab,
  viewHash,
  type ReportLink,
  type View,
} from './route';
import { GuidedTour } from './tour/GuidedTour';
import { saveCheck } from './sessionStore';
import { useReport } from './useReport';
import { scoreLabel } from './utils';
import { markTourDone, takeTourRequest, tourSteps } from './tour/tour';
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

/**
 * `active` is false while the landing page is shown; the app stays mounted to keep its state.
 * `link` is a report named in the address.
 */
export default function App({ view, active, link }: { view: View; active: boolean; link?: ReportLink }) {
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

  const { open, update, recent, remember, forget, prime } = useReport(active ? link?.name : undefined);

  const [checkingName, setCheckingName] = useState<string | null>(null);
  const [importFocus, setImportFocus] = useState(false);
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
    ? `${checksLeft} of ${session.quota.check.limit} live checks left today${isOwner ? '' : '. Results are kept only in this tab'}.`
    : '';

  useEffect(() => {
    function onExpired() {
      cancelBatchRef.current = true;
      setIsOwner(false);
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
    await refreshSession();
    pushToast('info', 'Signed out.');
  }

  useEffect(() => {
    void refreshCore();
    void refreshResearch();
  }, [refreshCore, refreshResearch]);

  const portfolioRows = useMemo(() => buildPortfolio(tracked, projects), [tracked, projects]);

  const trackedSet = useMemo(
    () => new Set(tracked.map((item) => item.package_name.toLowerCase())),
    [tracked],
  );

  const recheckPackage = useCallback(
    async (name: string) => {
      setCheckingName(name);
      update(name, { loading: true, error: '' });
      try {
        const live = await getReport(name);
        remember(live);
        if (!isOwner) saveCheck(live);
        update(name, { report: live, missing: false });
        await refreshCore();
        pushToast('success', `Checked ${live.name}: ${live.score} of 100, ${scoreLabel(live.score).toLowerCase()}.`);
      } catch (issue) {
        const msg = issue instanceof Error ? issue.message : 'Live check failed.';
        update(name, { error: msg });
        pushToast('error', `${name}: ${msg}`);
      } finally {
        setCheckingName(null);
        update(name, { loading: false });
        void refreshSession();
      }
    },
    [update, remember, isOwner, refreshCore, pushToast, refreshSession],
  );

  const showReport = useCallback(
    (report: PackageReport) => {
      prime(report);
      openReport(report.name);
    },
    [prime],
  );

  /** Rejects when there is nothing to show, so the search can explain why in place. */
  const handleSearch = useCallback(
    async (name: string, track: boolean) => {
      if (!canCheck) {
        showReport(await getLatestReport(name));
        return;
      }
      try {
        const live = await getReport(name);
        remember(live);
        if (!isOwner) saveCheck(live);
        showReport(live);
        if (track) {
          await addTrackedPackage(live.name).catch((issue: unknown) =>
            pushToast('error', issue instanceof Error ? issue.message : `Could not add ${live.name} to the watchlist.`),
          );
        }
        if (isOwner) void refreshCore();
      } finally {
        void refreshSession();
      }
    },
    [canCheck, isOwner, showReport, remember, refreshCore, refreshSession, pushToast],
  );

  const handleAddOnly = useCallback(
    async (name: string) => {
      await addTrackedPackage(name);
      await refreshCore();
    },
    [refreshCore],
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
          forget(pkg); // the saved check is newer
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
    [forget, refreshCore, pushToast, refreshSession],
  );

  const handleImported = useCallback(
    async (result: ImportManifestResult, checkNow: boolean) => {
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

  useEffect(() => {
    if (active && view === 'research') void refreshResearch();
  }, [active, view, refreshResearch]);

  // ---- Guided tour. Each step sets up the screen it talks about.
  const [tourIndex, setTourIndex] = useState<number | null>(null);
  const notable = useMemo(() => mostNotable(tracked), [tracked]);
  const steps = useMemo(() => tourSteps(notable !== null), [notable]);
  const touring = tourIndex !== null;
  const shellRef = useRef<HTMLDivElement>(null);

  const showStep = useCallback(
    (index: number) => {
      const step = steps[index];
      navigate(step.tab && notable ? reportHash({ name: notable, tab: step.tab }) : viewHash(step.view), { replace: true });
      setTourIndex(index);
    },
    [steps, notable],
  );

  const startTour = useCallback(() => {
    showStep(0);
  }, [showStep]);

  const endTour = useCallback((finished: boolean) => {
    markTourDone(window.localStorage);
    setTourIndex(null);
    if (open) navigate(viewHash(view), { replace: true });
    if (finished) window.scrollTo({ top: 0 });
  }, [open, view]);

  useEffect(() => {
    if (active && status && takeTourRequest(window.sessionStorage)) startTour();
  }, [active, status, startTour]);

  const openImport = useCallback(() => {
    setImportFocus(true);
    goTo('projects');
  }, []);

  // The tour covers the page, so nothing behind it should take focus or clicks.
  useEffect(() => {
    if (shellRef.current) shellRef.current.inert = touring;
    if (!touring && active) document.getElementById('main')?.focus({ preventScroll: true });
  }, [touring, active]);

  // Leaving for the landing page closes anything that floats above the app.
  useEffect(() => {
    if (active) return;
    setShowLogin(false);
    setTourIndex(null);
  }, [active]);

  const navItem = (key: View, label: string, count?: number) => (
    <a
      className="nav-item"
      href={viewHash(key)}
      aria-current={view === key ? 'page' : undefined}
    >
      {label}
      {count !== undefined && <span>{count}</span>}
    </a>
  );

  return (
    <>
      <div className="app-shell" ref={shellRef}>
        <aside className="sidebar">
          <Brand />
          <nav aria-label="Main">
            {navItem('overview', 'Overview', status ? tracked.length : undefined)}
            {navItem('projects', 'Projects', status ? projects.length : undefined)}
            {navItem('research', 'Research & data')}
          </nav>
        </aside>

      <main className="main" id="main" tabIndex={-1}>
        <UtilityBar
          showSignIn={authConfigured || !config.isStatic}
          config={config}
          status={status}
          offline={Boolean(globalError)}
          isOwner={isOwner}
          loading={loading}
          onTour={startTour}
          onRefresh={() => void syncLocalData()}
          onSignIn={() => setShowLogin(true)}
          onSignOut={() => void handleSignOut()}
        />
        {globalError && (
          <div className="alert-banner" role="alert">
            <span>
              <strong>Could not load {config.isStatic ? 'live' : 'local'} data.</strong> {globalError}
            </span>
            <div className="header-actions">
              <button
                className="btn"
                disabled={loading}
                onClick={() => {
                  void refreshCore();
                  void refreshSession();
                }}
              >
                Retry
              </button>
              <button className="btn" onClick={() => switchMode('demo')}>
                View demo
              </button>
            </div>
          </div>
        )}

        {!demoMode && loading && !status && !globalError && (
          <p className="muted small" role="status">
            Connecting to the live server…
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
            ownerless={config.isStatic && !authConfigured}
            sample={demoMode}
            canEdit={isOwner}
            intro={
              <PackageSearch
                sample={demoMode}
                sampleCount={tracked.length}
                canCheck={canCheck}
                canEdit={isOwner}
                sessionKnown={session !== null}
                authConfigured={authConfigured}
                note={checkNote}
                recent={recent}
                onSearch={handleSearch}
                onAddOnly={handleAddOnly}
                onReopen={showReport}
                onSignIn={() => setShowLogin(true)}
              />
            }
            rows={portfolioRows}
            projects={projects}
            loading={loading}
            failed={Boolean(globalError)}
            checkingName={checkingName}
            batchState={batchState}
            initialProjectFilter={projectFilterLink}
            onClearProjectFilter={() => setProjectFilterLink('all')}
            onOpenPackage={(name) => openReport(name)}
            onRecheckPackage={recheckPackage}
            onRemovePackage={handleRemovePackage}
            onCheckBatch={handleCheckBatch}
            onOpenImport={openImport}
          />
        )}

        {view === 'projects' && (
          <ProjectsView
            ownerless={config.isStatic && !authConfigured}
            sample={demoMode}
            canEdit={isOwner}
            projects={projects}
            unassigned={unassigned}
            loading={loading}
            failed={Boolean(globalError)}
            importFocus={importFocus}
            onImportFocused={() => setImportFocus(false)}
            onImported={(result, checkNow) => void handleImported(result, checkNow)}
            onSignIn={() => setShowLogin(true)}
            onOpenPackage={(name) => openReport(name)}
            onFilterInOverview={(projectName) => {
              setProjectFilterLink(projectName);
              goTo('overview');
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
          <p>
            Scores are a transparent heuristic, not a probability of abandonment. Review the linked evidence before
            making a dependency decision.
          </p>
          <nav aria-label="Product links">
            <a href={LANDING_HASH}>About</a>
            <a href={REPOSITORY} target="_blank" rel="noreferrer">
              GitHub
            </a>
          </nav>
        </footer>
      </main>

      {open && link && (
        <PackageDrawer
          key={open.name}
          sample={demoMode}
          guided={touring}
          tab={link.tab}
          onTab={showTab}
          source={demoMode ? link.source : undefined}
          onSource={openSource}
          onCloseSource={closeSource}
          canEdit={isOwner}
          canCheck={canCheck}
          aiAllowance={session?.quota?.ai ?? null}
          aiResetAt={session?.quota?.reset_at}
          name={open.name}
          report={open.report}
          missing={open.missing}
          loading={open.loading}
          error={open.error}
          tracked={trackedSet.has(open.name.toLowerCase())}
          status={status}
          onClose={closeReport}
          onRecheck={recheckPackage}
          onToggleTrack={handleToggleTrack}
          onAnalysisSaved={(name) => {
            pushToast('success', isOwner ? `Saved the investigation of ${name}.` : `Investigated ${name}. Not saved.`);
            void refreshCore();
          }}
          onQuotaUsed={() => void refreshSession()}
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
      {tourIndex !== null && steps[tourIndex] && (
        <GuidedTour steps={steps} index={tourIndex} onMove={showStep} onEnd={endTour} />
      )}
    </>
  );
}
