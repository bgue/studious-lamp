// The part of the page script (UI_JS of src/issues/overheadGpsPage.ts) that the field runtime may use: `window.XO`.
// Privacy: the device position is not part of it. The runtime gets, for an issue, a distance and a bearing, in memory, and nothing else.

import type { Reason, UpdateStatus } from '../issues/updateWords';

export interface XoPin {
  n: number;
  /** The topic GUID (BCF). */
  g?: string;
  /** The status text at export. */
  s?: string;
  x: number;
  y: number;
  /** 1 when the issue is open. */
  o: number;
  p: number;
  lv?: string;
  /** The storey the pin's height falls in, for an issue with no level of its own. */
  ls?: string;
  t: string;
  c: string;
  cap?: string;
}

export interface XoApi {
  pins: XoPin[];
  /** The page: its id, when it was exported (ISO), its title, and whether marks and Send are on. */
  page: { id: string; ex: string; title: string; marks: boolean };
  sel(): number | null;
  select(n: number): void;
  /** Clear the selection (back to the list). */
  clear(): void;
  /** Distance (m) and bearing (degrees) from the device to the issue, or null without a fix. */
  info(n: number): { d: number; b: number } | null;
  /** Accuracy (m) and whether the fix is far outside the plan, or null without a fix. */
  fix(): { acc: number; far: boolean } | null;
  locating(): boolean;
  following(): boolean;
  headingUp(): boolean;
  hasCompass(): boolean;
  /** Pan the plan so that the issue is inside the band between `top` and `bot` pixels of the map that nothing covers. */
  reveal(n: number, top: number, bot: number): void;
  /** Called after every change of the selection or of the position. */
  on(f: () => void): void;
  refit(): void;
}

/** The marks as the sender of a page reads them (src/respond/page.ts, only in a page that has one). */
export interface FieldMarks {
  list(): Array<{ guid: string; status: UpdateStatus | null; reason?: Reason; note: string; at: string; photos: Array<{ id: string; taken: string }> }>;
  photo(id: string): Promise<ArrayBuffer | null>;
  on(f: () => void): void;
  /** The number of events now, and "these went out". */
  mark(): number;
  sent(n: number): void;
  /** The sheet that shares or saves the marks as a file. */
  file(): void;
  /** What the Send button opens instead of that sheet. */
  send?: () => void;
}

declare global {
  interface Window {
    XF_MARKS?: FieldMarks;
    XO?: XoApi;
  }
}
