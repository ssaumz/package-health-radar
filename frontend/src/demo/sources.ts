import data from './data.json' with { type: 'json' };

export type SampleSource = {
  title: string;
  summary: string;
  items: { title: string; date: string; note: string }[];
  thread?: { role: string; text: string; quote: string | null };
};

/** Sample links look like ".../sample/<package>#releases" or ".../issues/41". */
export function sourceKey(url: string): string {
  const issue = url.match(/\/issues\/(\d+)$/);
  return issue ? `issue-${issue[1]}` : url.includes('#') ? url.split('#')[1] : 'repository';
}

export function sampleSource(name: string, key: string): SampleSource | null {
  const pages = (data.sources as Record<string, Record<string, SampleSource>>)[name];
  return pages && Object.prototype.hasOwnProperty.call(pages, key) ? pages[key] : null;
}
