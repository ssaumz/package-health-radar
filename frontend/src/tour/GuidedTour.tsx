import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { DOCK_WIDTH, placeTour, type Box, type TourStep } from './tour';

/** The element for a step, only if a visitor could actually see it. */
function visibleTarget(name: string): HTMLElement | null {
  for (const element of document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)) {
    const box = element.getBoundingClientRect();
    if (!box.width || !box.height || box.right <= 0 || box.left >= window.innerWidth) continue;
    if (getComputedStyle(element).visibility !== 'hidden') return element;
  }
  return null;
}

function bringIntoView(element: HTMLElement) {
  if (element.closest('.drawer, .sidebar')) return; // fixed to the screen already
  const clearance = window.innerWidth < 900 ? 72 : 24;
  window.scrollTo({ top: Math.max(0, window.scrollY + element.getBoundingClientRect().top - clearance) });
}

export function GuidedTour({
  steps,
  index,
  onMove,
  onEnd,
}: {
  steps: TourStep[];
  index: number;
  onMove: (index: number) => void;
  onEnd: (finished: boolean) => void;
}) {
  const step = steps[index];
  const last = index === steps.length - 1;
  const cardRef = useRef<HTMLDivElement>(null);
  const [target, setTarget] = useState<Box | null>(null);
  const [ready, setReady] = useState(false);
  const [card, setCard] = useState({ width: 340, height: 200 });
  const [viewport, setViewport] = useState({ width: window.innerWidth, height: window.innerHeight });

  // Follow the target while the step is open: views mount, the report slides in, the page scrolls.
  useEffect(() => {
    let frame = 0;
    let scrolled = false;
    const opened = performance.now();
    const follow = () => {
      const element = visibleTarget(step.target);
      if (element && !scrolled) {
        bringIntoView(element);
        scrolled = true;
      }
      const box = element?.getBoundingClientRect();
      const next = box ? { top: box.top, left: box.left, width: box.width, height: box.height } : null;
      setTarget((now) => (JSON.stringify(now) === JSON.stringify(next) ? now : next));
      setViewport((now) =>
        now.width === window.innerWidth && now.height === window.innerHeight
          ? now
          : { width: window.innerWidth, height: window.innerHeight },
      );
      if (element || performance.now() - opened > 700) setReady(true);
      frame = requestAnimationFrame(follow);
    };
    frame = requestAnimationFrame(follow);
    return () => cancelAnimationFrame(frame);
  }, [step.target, step.id]);

  useLayoutEffect(() => {
    const box = cardRef.current?.getBoundingClientRect();
    if (box) setCard({ width: box.width, height: box.height });
  }, [step.id, viewport.width]);

  useEffect(() => {
    cardRef.current?.focus({ preventScroll: true });
  }, [step.id]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') onEnd(false);
      if (event.key === 'ArrowRight' && !last) onMove(index + 1);
      if (event.key === 'ArrowLeft' && index > 0) onMove(index - 1);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [index, last, onEnd, onMove]);

  const { hole, card: position } = placeTour(target, card, viewport);
  const placed = typeof position === 'object';

  return (
    <div className={`tour ${ready ? 'ready' : ''}`}>
      {hole ? (
        <div className="tour-hole" style={{ transform: `translate(${hole.left}px, ${hole.top}px)`, width: hole.width, height: hole.height }} />
      ) : (
        <div className="tour-dim" />
      )}
      <div
        ref={cardRef}
        className={`tour-card ${placed ? '' : position}`}
        style={placed ? { top: position.top, left: position.left } : undefined}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tour-title"
        aria-describedby="tour-body"
        tabIndex={-1}
        data-docked={viewport.width < DOCK_WIDTH || undefined}
      >
        <p className="tour-progress">
          {index + 1} of {steps.length}
        </p>
        <h2 id="tour-title">{step.title}</h2>
        <p id="tour-body">{step.body}</p>
        <footer>
          {!last && (
            <button type="button" className="link-quiet" onClick={() => onEnd(false)}>
              Skip tour
            </button>
          )}
          <span className="push" />
          {index > 0 && (
            <button type="button" className="btn" onClick={() => onMove(index - 1)}>
              Back
            </button>
          )}
          <button type="button" className="btn btn-primary" onClick={() => (last ? onEnd(true) : onMove(index + 1))}>
            {last ? 'Start exploring' : 'Next'}
          </button>
        </footer>
      </div>
    </div>
  );
}
