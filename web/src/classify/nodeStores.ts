// Node implementation of the CacheStore seam: one JSON file (`<model>.xrc-cache.json`, or a file in a --cache directory).
// The caller passes `node:fs` (src has no Node typings and the viewer bundle must never import it). Keys are written sorted, so
// files diff cleanly. Entries hold decisions only; the file never receives API keys, tokens or reviewer names (those have their
// own stores).

import type { CacheStore } from './ports';

/** The part of `node:fs` that the file store uses. */
export interface FileApi {
  existsSync(p: string): boolean;
  readFileSync(p: string, enc: 'utf8'): string;
  writeFileSync(p: string, data: string): void;
  mkdirSync(p: string, o: { recursive: true }): unknown;
  renameSync(a: string, b: string): void;
}

export function createFileCacheStore(path: string, fs: FileApi): CacheStore {
  const m = new Map<string, string>();
  try {
    if (fs.existsSync(path)) for (const [k, v] of Object.entries(JSON.parse(fs.readFileSync(path, 'utf8')) as Record<string, unknown>)) if (typeof v === 'string') m.set(k, v);
  } catch {
    /* a broken file is an empty cache */
  }
  const save = (): void => {
    const slash = Math.max(path.lastIndexOf('/'), path.lastIndexOf('\\'));
    if (slash > 0) fs.mkdirSync(path.slice(0, slash), { recursive: true });
    const out = Object.fromEntries([...m.entries()].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
    const tmp = `${path}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(out, null, 1) + '\n');
    fs.renameSync(tmp, path);
  };
  return {
    getItem: (k) => m.get(k) ?? null,
    setItem: (k, v) => {
      m.set(k, v);
      save();
    },
    removeItem: (k) => {
      if (m.delete(k)) save();
    },
  };
}
