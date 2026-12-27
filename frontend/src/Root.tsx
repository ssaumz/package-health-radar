import { useEffect, useLayoutEffect, useState } from 'react';
import { Analytics } from '@vercel/analytics/react';
import App from './App';
import { LandingPage } from './landing/LandingPage';
import { useRoute, type View } from './route';

const TITLES: Record<View, string> = { overview: 'Overview', projects: 'Projects', research: 'Research & data' };

/**
 * The landing page is separate from the app. Once opened, the app stays mounted while the
 * landing page is shown, so filters and unsaved results are still there on return.
 */
export default function Root() {
  const route = useRoute();
  const inApp = route.page === 'app';
  const [view, setView] = useState<View | null>(inApp ? route.view : null);
  if (inApp && route.view !== view) setView(route.view);

  useLayoutEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [inApp, view]);

  const open = inApp ? route.open : undefined;
  useEffect(() => {
    const place = open ? `${open.name} report` : inApp && view ? TITLES[view] : '';
    document.title = place ? `${place} · Package Health Radar` : 'Package Health Radar';
  }, [inApp, view, open?.name]);

  return (
    <>
      {!inApp && <LandingPage />}
      {view && (
        <div hidden={!inApp}>
          <App view={view} active={inApp} link={open} />
        </div>
      )}
      <Analytics />
    </>
  );
}
