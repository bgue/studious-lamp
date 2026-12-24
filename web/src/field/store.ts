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

function open(id: string): Promise<IDBDatabase | null> {
  return new Promise((res) => {
    try {
      const r = indexedDB.open(`xf-${id}`, 1);
      r.onupgradeneeded = () => { try { r.result.createObjectStore('photos', { keyPath: 'id' }); } catch { /* storage refused */ } };
      r.onsuccess = () => res(r.result);
      r.onerror = () => res(null);
      r.onblocked = () => res(null);
    } catch { res(null); }
  });
}

/** Keep a photo (JPEG bytes). Always kept in memory too, so Send works when the database is refused. */
export async function putPhoto(pageId: string, id: string, bytes: ArrayBuffer): Promise<boolean> {
  mem.set(id, bytes);
  const db = await open(pageId);
  if (!db) return false;
  return new Promise((res) => {
    try {
      const tx = db.transaction('photos', 'readwrite');
      tx.objectStore('photos').put({ id, bytes } as PhotoRec);
      tx.oncomplete = () => { db.close(); res(true); };
      tx.onerror = () => { db.close(); res(false); };
      tx.onabort = () => { db.close(); res(false); };
    } catch { res(false); }
  });
}

export async function getPhoto(pageId: string, id: string): Promise<ArrayBuffer | null> {
  const m = mem.get(id);
  if (m) return m;
  const db = await open(pageId);
  if (!db) return null;
  return new Promise((res) => {
    try {
      const rq = db.transaction('photos', 'readonly').objectStore('photos').get(id);
      rq.onsuccess = () => { db.close(); const r = rq.result as PhotoRec | undefined; if (r) mem.set(id, r.bytes); res(r ? r.bytes : null); };
      rq.onerror = () => { db.close(); res(null); };
    } catch { res(null); }
  });
}

// ---- texts, beside the photos and not in their memory. One after the other, so that the last one written is the last one kept.
let writing: Promise<unknown> = Promise.resolve();
export function putText(pageId: string, id: string, text: string): Promise<boolean> {
  const now = writing.then(async () => { const b = new TextEncoder().encode(text); const ok = await putPhoto(pageId, `text-${id}`, b.buffer as ArrayBuffer); mem.delete(`text-${id}`); return ok; });
  writing = now;
  return now;
}
export async function getText(pageId: string, id: string): Promise<string | null> {
  await writing;
  const b = await getPhoto(pageId, `text-${id}`);
  mem.delete(`text-${id}`);
  return b?.byteLength ? new TextDecoder().decode(b) : null;
}
