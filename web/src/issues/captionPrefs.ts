// The viewer's caption choice (which parts, one property, on or off): one small store that the 3D view, the plan, the Issues list menu and the
// export dialog share. Kept per viewer in this browser (the settings issues.captions.on and issues.captions.words) (a handful of words: never a person, a key or a value). No DOM.

import { browserStore, readStoredFields, writeStoredFields } from '../settings/stored';
import type { Store } from '../settings/stored';
import { captionOff, captionOn, captionWords, parseCaptionSpec } from './issueCaption';
import type { CaptionSpec } from './issueCaption';

export const CAPTION_FIELDS = { on: 'issues.captions.on', words: 'issues.captions.words' } as const;

export interface CaptionPrefs {
  /** Show captions in the 3D view and on the plan. */
  on: boolean;
  spec: CaptionSpec;
}

export const defaultPrefs = (): CaptionPrefs => ({ on: false, spec: { ...captionOff(), number: true, title: true } });

/** Read a stored value of any older shape; bad parts fall back to the defaults. */
export function normalizePrefs(v: unknown): CaptionPrefs {
  const d = defaultPrefs();
  if (!v || typeof v !== 'object') return d;
  const o = v as { on?: unknown; words?: unknown };
  let spec: CaptionSpec | null = null;
  try { spec = Array.isArray(o.words) ? parseCaptionSpec(o.words.filter((w): w is string => typeof w === 'string')) : null; } catch { spec = null; }
  return { on: o.on === true && !!spec, spec: spec ?? d.spec };
}

export function readPrefs(storage: Store | null): CaptionPrefs {
  try {
    const o = storage ? readStoredFields(CAPTION_FIELDS, storage) : {};
    return normalizePrefs(Object.keys(o).length ? o : null);
  } catch { return defaultPrefs(); }
}

export function writePrefs(storage: Store | null, p: CaptionPrefs): void {
  if (storage) writeStoredFields(CAPTION_FIELDS, { on: p.on, words: captionWords(captionOn(p.spec) ? p.spec : null) }, storage);
}

type Listener = () => void;
const listeners = new Set<Listener>();
let current: CaptionPrefs | null = null;

const store = (): Store | null => browserStore();

export function captionPrefs(): CaptionPrefs {
  if (!current) current = readPrefs(store());
  return current;
}

export function setCaptionPrefs(next: CaptionPrefs): void {
  current = { on: next.on && captionOn(next.spec), spec: { ...next.spec } };
  writePrefs(store(), current);
  for (const l of [...listeners]) l();
}

export function onCaptionPrefs(cb: Listener): () => void {
  listeners.add(cb);
  return () => { listeners.delete(cb); };
}

/** The spec to draw with now, or null when captions are off. */
export const activeCaptions = (): CaptionSpec | null => { const p = captionPrefs(); return p.on && captionOn(p.spec) ? p.spec : null; };
