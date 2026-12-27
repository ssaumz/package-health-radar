import { useState } from 'react';
import { X } from 'lucide-react';
import { login } from '../api';
import { useDialog } from '../useDialog';

export function LoginModal({
  configured,
  onClose,
  onSignedIn,
}: {
  configured: boolean;
  onClose: () => void;
  onSignedIn: () => void;
}) {
  const dialogRef = useDialog<HTMLElement>(onClose);
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!password) return;
    setSubmitting(true);
    setError('');
    try {
      await login(password);
      onSignedIn();
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Could not sign in.');
      setSubmitting(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <section
        ref={dialogRef}
        tabIndex={-1}
        className="modal"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="login-title"
      >
        <header>
          <div>
            <h2 id="login-title">Owner sign in</h2>
            <p>Anyone can read the dashboard. Checks, imports and investigations need the owner password.</p>
          </div>
          <button type="button" className="btn btn-icon btn-ghost" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </header>

        {configured ? (
          <form onSubmit={(e) => void handleSubmit(e)}>
            <div className="form-field">
              <label htmlFor="owner-password">Password</label>
              <input
                id="owner-password"
                className="text-input"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            {error && (
              <div className="alert-banner" role="alert">
                {error}
              </div>
            )}
            <footer>
              <button type="button" className="btn" onClick={onClose}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Signing in…' : 'Sign in'}
              </button>
            </footer>
          </form>
        ) : (
          <p className="muted small">
            Owner access is not set up on this server. Add <code>OWNER_PASSWORD</code> (at least 12 characters) to its
            environment and restart it.
          </p>
        )}
      </section>
    </div>
  );
}
