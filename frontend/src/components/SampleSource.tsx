import { ArrowLeft } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { sampleSource } from '../demo/sources';
import { formatShortDate } from '../utils';

const ROLES: Record<string, string> = {
  OWNER: 'Repository owner',
  MEMBER: 'Repository maintainer',
  COLLABORATOR: 'Repository maintainer',
};

/** Shows the passage an investigation quoted, in its place in the comment. */
function Quoted({ text, quote }: { text: string; quote: string | null }) {
  const at = quote ? text.indexOf(quote) : -1;
  if (!quote || at < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, at)}
      <mark>{quote}</mark>
      {text.slice(at + quote.length)}
    </>
  );
}

/** The invented page behind a sample link. A live report links to the real page instead. */
export function SampleSource({ name, source, onBack }: { name: string; source: string; onBack: () => void }) {
  const page = sampleSource(name, source);
  const backRef = useRef<HTMLButtonElement>(null);
  useEffect(() => backRef.current?.focus(), [source]);

  return (
    <div className="drawer-body sample-source">
      <button ref={backRef} type="button" className="btn" onClick={onBack}>
        <ArrowLeft size={15} aria-hidden="true" /> Back to report
      </button>
      {page ? (
        <>
          <h3>
            {page.title} <span className="tag">Sample source</span>
          </h3>
          <p>{page.summary}</p>
          {page.thread && (
            <blockquote>
              <cite>{ROLES[page.thread.role] ?? 'Commenter without a maintainer role'}</cite>
              <Quoted text={page.thread.text} quote={page.thread.quote} />
            </blockquote>
          )}
          {page.items.length > 0 && (
            <ul>
              {page.items.map((item) => (
                <li key={item.title}>
                  <strong>{item.title}</strong>
                  <span>
                    {item.note} {formatShortDate(item.date)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p>The demo has no sample page for this link.</p>
      )}
      <p className="muted small">Invented for the demo. In a live report, this link opens the real page on GitHub.</p>
    </div>
  );
}
