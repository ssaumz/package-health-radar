import { useRef, useState } from 'react';
import { FileCode2, Upload, X } from 'lucide-react';
import { importManifest } from '../api';
import type { ImportManifestResult } from '../types';
import { useDialog } from '../useDialog';

export function ImportModal({
  onClose,
  onImported,
}: {
  onClose: () => void;
  onImported: (result: ImportManifestResult, checkNow: boolean) => void;
}) {
  const dialogRef = useDialog<HTMLElement>(onClose);
  const fileRef = useRef<HTMLInputElement>(null);
  const [projectName, setProjectName] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [checkNow, setCheckNow] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  function pickFile(selected: File | null) {
    if (!selected) return;
    setFile(selected);
    setError('');
    if (!projectName.trim()) {
      const base = selected.name.replace(/\.(txt|toml)$/i, '').replace(/[-_]+/g, ' ').trim();
      if (base && base.toLowerCase() !== 'requirements' && base.toLowerCase() !== 'pyproject') {
        setProjectName(base);
      }
    }
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!file) {
      setError('Choose a requirements.txt or pyproject.toml file.');
      return;
    }
    if (!projectName.trim()) {
      setError('Enter a name for this project group.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const content = await file.text();
      const result = await importManifest({
        filename: file.name,
        project_name: projectName.trim(),
        content,
      });
      onImported(result, checkNow);
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Could not import this manifest.');
    } finally {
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
        aria-labelledby="import-title"
      >
        <header>
          <div>
            <h2 id="import-title">Import project dependencies</h2>
            <p>Adds the packages in a manifest to your watchlist. Nothing gets installed.</p>
          </div>
          <button type="button" className="btn btn-icon btn-ghost" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </header>

        <form onSubmit={(e) => void handleSubmit(e)}>
          <div className="form-field">
            <span id="manifest-label">Manifest file</span>
            <button
              type="button"
              className={`dropzone ${dragging ? 'dragging' : ''}`}
              aria-describedby="manifest-label"
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                pickFile(e.dataTransfer.files?.[0] ?? null);
              }}
            >
              {file ? <FileCode2 size={20} aria-hidden="true" /> : <Upload size={20} aria-hidden="true" />}
              <strong className={file ? 'mono' : ''}>{file ? file.name : 'Drop a file here or browse'}</strong>
              <span>
                {file
                  ? `${(file.size / 1024).toFixed(1)} KB. Click to replace.`
                  : 'requirements.txt or pyproject.toml (PEP 621, Poetry, dependency-groups)'}
              </span>
            </button>
            <input
              ref={fileRef}
              type="file"
              accept=".txt,.toml"
              hidden
              onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
            />
          </div>

          <div className="form-field">
            <label htmlFor="import-project-name">Project name</label>
            <input
              id="import-project-name"
              className="text-input"
              placeholder="e.g. Billing API"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              maxLength={100}
              required
            />
          </div>

          <label className="checkbox">
            <input type="checkbox" checked={checkNow} onChange={(e) => setCheckNow(e.target.checked)} />
            Check newly added packages right after importing
          </label>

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
              {submitting ? 'Importing…' : 'Import dependencies'}
            </button>
          </footer>
        </form>
      </section>
    </div>
  );
}
