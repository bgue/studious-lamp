// The seam between the file drop of the drawings plugin (which takes every lone .json dropped on the page) and the issues: an updates file
// of a field page (updates.ts) goes to the issues instead. Small on purpose: no import of the issue code.

type Handler = (f: File) => Promise<void>;
let handler: Handler | null = null;

export const setUpdatesHandler = (h: Handler | null): void => { handler = h; };

/** True when the file was an updates file and has been handed to the issues. */
export async function routeUpdatesFile(f: File): Promise<boolean> {
  if (!handler || !/\.json$/i.test(f.name)) return false;
  // the page writes `format` first, so the start of the file tells
  if (!(await f.slice(0, 400).text()).includes('"xray-issue-updates/')) return false;
  await handler(f);
  return true;
}
