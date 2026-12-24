// Where the field marks live on this device: the log in localStorage and again in IndexedDB, the photos in IndexedDB, all keyed by the page id.
// Two copies of the log, because a page opened from a file does not always find localStorage as it left it (measured in src/issues/overheadKeep.ts).
// File storage can vanish (a private window, "clear site data", a file opened from a mail app), so every read and write is in try/catch and the
// page works from memory when storage is not there; the bar says "not sent" until Send, which is the real backup. No position is ever stored.

import { parseStore } from './marks';
import type { Store } from './marks';

const KEY = (id: string): string => `xf-marks:${id}`;

export function loadStore(id: string): Store {
  try { return parseStore(localStorage.getItem(KEY(id))); } catch { return parseStore(null); }
}
/** False when localStorage does not take it; `kept` is called when IndexedDB did. */
export function saveStore(id: string, s: Store, kept?: () => void): boolean {
  const text = JSON.stringify(s);
  void putText(id, 'marks', text).then((ok) => { if (ok) kept?.(); });
  try { localStorage.setItem(KEY(id), text); return true; } catch { return false; }
}
/** The second copy, with what the first one has besides. */
export async function secondStore(id: string): Promise<Store | null> {
  const text = await getText(id, 'marks');
  return text ? parseStore(text) : null;
}

const SEE_KEY = (id: string): string => `xf-see:${id}`;

/** What See through of the 3D view was left at on this page (a string for `parseSee`), or null. */
export function loadSee(id: string): string | null {
  try { return localStorage.getItem(SEE_KEY(id)); } catch { return null; }
}
export function saveSee(id: string, text: string): boolean {
  try { localStorage.setItem(SEE_KEY(id), text); return true; } catch { return false; }
}

/** The sizes of the panes, for every field page in this browser (panes.ts): numbers and flags only. */
export function loadPanes(): string | null {
  try { return localStorage.getItem('xf-panes'); } catch { return null; }
}
export function savePanes(text: string): void {
  try { localStorage.setItem('xf-panes', text); } catch { /* storage off: the sizes last until the page closes */ }
}

interface PhotoRec { id: string; bytes: ArrayBuffer }

const mem = new Map<string, ArrayBuffer>();

// The database of a page stays open, and a write is committed at once: opened for each write, a page that was closed in that moment lost the last mark
// (measured in src/issues/overheadKeep.ts).
interface Conn { db: IDBDatabase | null; ready: Promise<IDBDatabase | null> }
const conns = new Map<string, Conn>();
/** Call `f` with the database: now when it is open, else when it is; null when there is none. */
function withDb(id: string, f: (db: IDBDatabase | null) => void): void {
  let c = conns.get(id);
  if (!c) {
    const made: Conn = { db: null, ready: Promise.resolve(null) };
    const gone = (): void => { made.db = null; conns.delete(id); };
    made.ready = new Promise((res) => {
      try {
        const r = indexedDB.open(`xf-${id}`, 1);
        r.onupgradeneeded = () => { try { r.result.createObjectStore('photos', { keyPath: 'id' }); } catch { /* storage refused */ } };
        r.onsuccess = () => { const db = r.result; made.db = db; db.onclose = gone; db.onversionchange = () => { db.close(); gone(); }; res(db); };
        r.onerror = () => { conns.delete(id); res(null); };
        r.onblocked = () => { conns.delete(id); res(null); };
      } catch { conns.delete(id); res(null); }
    });
    conns.set(id, made);
    c = made;
  }
  if (c.db) f(c.db); else void c.ready.then(f);
}
function putRec(pageId: string, rec: PhotoRec): Promise<boolean> {
  return new Promise((res) => {
    withDb(pageId, (db) => {
      if (!db) { res(false); return; }
      try {
        const tx = db.transaction('photos', 'readwrite');
        tx.oncomplete = () => res(true);
        tx.onerror = () => res(false);
        tx.onabort = () => res(false);
        tx.objectStore('photos').put(rec);
        tx.commit?.();
      } catch { res(false); }
    });
  });
}
function getRec(pageId: string, id: string): Promise<ArrayBuffer | null> {
  return new Promise((res) => {
    withDb(pageId, (db) => {
      if (!db) { res(null); return; }
      try {
        const rq = db.transaction('photos', 'readonly').objectStore('photos').get(id);
        rq.onsuccess = () => res((rq.result as PhotoRec | undefined)?.bytes ?? null);
        rq.onerror = () => res(null);
      } catch { res(null); }
    });
  });
}

/** Keep a photo (JPEG bytes). Always kept in memory too, so Send works when the database is refused. */
export function putPhoto(pageId: string, id: string, bytes: ArrayBuffer): Promise<boolean> {
  mem.set(id, bytes);
  return putRec(pageId, { id, bytes });
}

export async function getPhoto(pageId: string, id: string): Promise<ArrayBuffer | null> {
  const m = mem.get(id);
  if (m) return m;
  const b = await getRec(pageId, id);
  if (b) mem.set(id, b);
  return b;
}

// ---- texts, beside the photos and not in their memory. The database keeps the order in which they are written and read.
export const putText = (pageId: string, id: string, text: string): Promise<boolean> => putRec(pageId, { id: `text-${id}`, bytes: new TextEncoder().encode(text).buffer as ArrayBuffer });
export async function getText(pageId: string, id: string): Promise<string | null> {
  const b = await getRec(pageId, `text-${id}`);
  return b?.byteLength ? new TextDecoder().decode(b) : null;
}
