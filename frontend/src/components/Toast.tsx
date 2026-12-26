import { CheckCircle2, CircleAlert, Info } from 'lucide-react';
import type { ToastMessage } from '../types';

export function ToastStack({ toasts }: { toasts: ToastMessage[] }) {
  if (!toasts.length) return null;
  return (
    <div className="toast-stack" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div key={toast.id} className={`toast ${toast.kind}`}>
          {toast.kind === 'error' ? <CircleAlert size={15} /> : toast.kind === 'success' ? <CheckCircle2 size={15} /> : <Info size={15} />}
          <span>{toast.text}</span>
        </div>
      ))}
    </div>
  );
}
