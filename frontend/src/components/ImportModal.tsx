import { useRef, useState } from 'react';
import { CheckCircle2, FileCode2, Upload, X } from 'lucide-react';
import { importManifest } from '../api';
import type { ImportManifestResult } from '../types';

export function ImportModal({
  onClose,
  onImported,
}: {
  onClose: () => void;
  onImported: (result: ImportManifestResult, checkNow: boolean) => void;
}) {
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
      <section className="modal-card" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-labelledby="import-title">
        <div className="modal-head">
          <div>
            <h2 id="import-title">Import project dependencies</h2>
            <p>Group packages from <code>requirements.txt</code> or <code>pyproject.toml</code> without installing anything.</p>
          </div>
          <button className="btn btn-icon" onClick={onClose} aria-label="Close modal">
            <X size={16} />
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)}>
          <div className="form-field">
            <label htmlFor="import-project-name">Project name</label>
            <input
              id="import-project-name"
              className="text-input"
              placeholder="e.g. Billing API, Internal CLI"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              maxLength={100}
              required
            />
          </div>

          <div className="form-field">
            <label>Manifest file (.txt or .toml)</label>
            <div
              className={`dropzone ${dragging ? 'dragging' : ''}`}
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
              <input
                ref={fileRef}
                type="file"
                accept=".txt,.toml"
                hidden
                onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
              />
              {file ? (
                <>
                  <FileCode2 size={24} color="var(--accent)" style={{ margin: '0 auto' }} />
                  <strong>{file.name}</strong>
                  <span>{(file.size / 1024).toFixed(1)} KB · Click to replace</span>
                </>
              ) : (
                <>
                  <Upload size={24} color="var(--muted)" style={{ margin: '0 auto' }} />
                  <strong>Drop manifest here or click to browse</strong>
                  <span>Supports PEP 621, Poetry, dependency-groups, and requirements.txt</span>
                </>
              )}
            </div>
          </div>

          <label className="quick-check-toggle" style={{ marginBottom: 16 }}>
            <input type="checkbox" checked={checkNow} onChange={(e) => setCheckNow(e.target.checked)} />
            Check newly added packages live right after importing
          </label>

          {error && <div className="alert-banner">{error}</div>}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" className="btn" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? (
                'Importing…'
              ) : (
                <>
                  <CheckCircle2 size={15} /> Import dependencies
                </>
              )}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
