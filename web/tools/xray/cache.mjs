// The directory side of the model cache (`--cache DIR`, env XRAY_CACHE_DIR): one file per entry, written whole to a temp name and renamed, so a
// run that stops half way leaves nothing a later run could read. Directory mode 0700, files 0600. What goes in is made by src/ops/sceneCache.ts.
// The entries hold a model's properties and geometry: keep the directory local, never share it. Nothing is written unless the person asks for a cache.

import { createHash, randomBytes } from 'node:crypto';
import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, statSync, unlinkSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

/** The port for `createHeadlessContext({ cache })`. `bundleFile` is hashed once: a new build of the CLI never reads an entry an older one wrote. */
export function createDirCache(dir, bundleFile) {
  const root = resolve(dir);
  let buildId = null;
  const entry = (key) => join(root, `${key}.xrsc`);
  return {
    get buildId() {
      buildId ??= createHash('sha256').update(readFileSync(bundleFile)).digest('hex');
      return buildId;
    },
    get(key) {
      try {
        const p = entry(key);
        if (!statSync(p).isFile()) return null;
        return readFileSync(p);
      } catch { return null; }
    },
    put(key, bytes) {
      if (!existsSync(root)) mkdirSync(root, { recursive: true, mode: 0o700 });
      const tmp = join(root, `.tmp-${process.pid}-${randomBytes(4).toString('hex')}`);
      try {
        writeFileSync(tmp, bytes, { mode: 0o600 });
        chmodSync(tmp, 0o600);
        renameSync(tmp, entry(key));
      } catch (e) {
        try { unlinkSync(tmp); } catch { /* not there */ }
        throw e;
      }
    },
  };
}
