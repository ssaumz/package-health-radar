import { RefreshCw } from 'lucide-react';

export type BatchState = { active: boolean; done: number; total: number; current: string };

export function BatchProgress({ batch, onCancel }: { batch: BatchState; onCancel: () => void }) {
  const percent = batch.total ? (batch.done / batch.total) * 100 : 0;
  return (
    <div className="batch" role="status" aria-live="polite">
      <RefreshCw size={14} className="spin" aria-hidden="true" />
      <span className="batch-text">
        Checking <strong>{batch.current}</strong>
      </span>
      <div className="batch-track">
        <div style={{ transform: `scaleX(${percent / 100})` }} />
      </div>
      <span className="batch-count">
        {batch.done}/{batch.total}
      </span>
      <button type="button" className="btn" onClick={onCancel}>
        Stop
      </button>
    </div>
  );
}
