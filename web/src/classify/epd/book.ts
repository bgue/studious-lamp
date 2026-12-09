// The EPD book of one model: the library, the links and their storage (per model name, in the viewer's own storage). Pure but for the
// Storage it is given. Changes notify the listeners, so the panel and the properties follow.

import { emptyEpdState, exportEpdCsv, exportEpdJson, makeEntry, parseEpdText, pruneLinks, removeEntry, resolveEpd, upsertEntry } from './model';
import type { EpdEntry, EpdImport, EpdResolved, EpdState } from './model';

export const EPD_STORAGE_PREFIX = 'xray.classify.epd.v1.';

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> | null | undefined;

export class EpdBook {
  state: EpdState = emptyEpdState();
  private key = '';
  private readonly listeners = new Set<() => void>();
  constructor(private readonly storage: Store = null) {}

  onChange(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  /** Switch to a model: its stored book is read (a broken entry is an empty book). */
  load(modelName: string): void {
    this.key = `${EPD_STORAGE_PREFIX}${modelName}`;
    this.state = emptyEpdState();
    try {
      const t = this.storage?.getItem(this.key);
      if (t) this.state = pruneLinks(parseEpdText(t).state);
    } catch { /* a broken entry is an empty book */ }
  }

  hasData(): boolean {
    const s = this.state;
    return s.entries.length > 0 || Object.keys(s.materials).length > 0 || s.sets.length > 0 || Object.keys(s.elements).length > 0;
  }

  /** Replace the whole state (the read-back from a file, an import). */
  set(next: EpdState, quiet = false): void {
    this.state = pruneLinks(next);
    this.save();
    if (!quiet) this.emit();
  }

  private save(): void {
    try {
      if (this.storage && this.key) {
        if (this.hasData()) this.storage.setItem(this.key, exportEpdJson(this.state)); else this.storage.removeItem(this.key);
      }
    } catch { /* quota or private mode */ }
  }
  private emit(): void { for (const l of [...this.listeners]) l(); }

  // ---- library
  entries(): readonly EpdEntry[] { return this.state.entries; }
  get(id: string): EpdEntry | undefined { return this.state.entries.find((e) => e.id === id); }
  /** Add an entry, or replace the one with the same id (`replaceId`: the entry being edited, which may change its id). Throws an Error with plain sentences. */
  upsert(p: Partial<Record<keyof EpdEntry, unknown>>, replaceId?: string): EpdEntry {
    const e = makeEntry(p);
    let st = this.state;
    if (replaceId !== undefined && replaceId !== e.id) {
      if (st.entries.some((x) => x.id === e.id)) throw new Error(`There is already an EPD with the id "${e.id}".`);
      const re = (v: string): string => (v === replaceId ? e.id : v);
      st = { entries: st.entries.filter((x) => x.id !== replaceId), materials: Object.fromEntries(Object.entries(st.materials).map(([k, v]) => [k, re(v)])), sets: st.sets.map((x) => ({ ...x, epdId: re(x.epdId) })), elements: Object.fromEntries(Object.entries(st.elements).map(([k, v]) => [k, re(v)])) };
    }
    this.set(upsertEntry(st, e));
    return e;
  }
  remove(id: string): boolean {
    if (!this.get(id)) return false;
    this.set(removeEntry(this.state, id));
    return true;
  }

  // ---- links
  private need(id: string): void { if (!this.get(id)) throw new Error(`There is no EPD with the id "${id}" in the library.`); }
  /** Link a Material facet code (`CONCRETE`) to an EPD, or clear it with `null`. */
  linkMaterial(code: string, epdId: string | null): void {
    const c = code.trim();
    if (!c) throw new Error('A material code is needed.');
    const materials = { ...this.state.materials };
    if (epdId === null) delete materials[c]; else { this.need(epdId); materials[c] = epdId; }
    this.set({ ...this.state, materials });
  }
  /** Link a set of elements (by GlobalId) under a name. The same name replaces the set; `null` removes it. */
  linkSet(name: string, epdId: string | null, members: readonly string[] = []): void {
    const n = name.trim();
    if (!n) throw new Error('A set needs a name.');
    const sets = this.state.sets.filter((s) => s.name !== n);
    if (epdId !== null) { this.need(epdId); sets.push({ name: n, epdId, members: [...new Set(members)] }); }
    this.set({ ...this.state, sets });
  }
  /** Link some elements one by one (the per-element override), or clear with `null`. */
  linkElements(gids: readonly string[], epdId: string | null): void {
    const elements = { ...this.state.elements };
    if (epdId !== null) this.need(epdId);
    for (const g of gids) { if (epdId === null) delete elements[g]; else elements[g] = epdId; }
    this.set({ ...this.state, elements });
  }

  resolve(gid: string, materialCode?: string): EpdResolved | null { return resolveEpd(this.state, gid, materialCode); }

  // ---- exchange
  exportJson(): string { return exportEpdJson(this.state); }
  exportCsv(): string { return exportEpdCsv(this.state); }
  /** Read a JSON or CSV text into the library (same ids are replaced). */
  import(text: string): EpdImport {
    const r = parseEpdText(text, this.state);
    if (r.count > 0) this.set(r.state);
    return r;
  }
}
