import { runDiscussionAnalysis } from './api.ts';
import { saveInvestigation, sessionInvestigations } from './sessionStore.ts';
import type { DiscussionAnalysis } from './types.ts';

/**
 * Investigations made during this visit. A visitor's results are not saved on the server,
 * so this keeps them, and keeps a run from being started twice, while reports open and close.
 */
const running = new Map<string, Promise<DiscussionAnalysis>>();
const key = (name: string) => name.toLowerCase();

export const visitResults = (name: string) => sessionInvestigations(name);
export const pendingRun = (name: string) => running.get(key(name));

export function investigate(name: string, keep: boolean): Promise<DiscussionAnalysis> {
  let run = running.get(key(name));
  if (!run) {
    run = runDiscussionAnalysis(name)
      .then((result) => {
        if (keep) saveInvestigation(name, result);
        return result;
      })
      .finally(() => running.delete(key(name)));
    running.set(key(name), run);
  }
  return run;
}
