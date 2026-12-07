// Host side of the revision script extension (docs/design/script-extensions.md A.9): what it registers with the viewer at import time.
// The extension itself is pure (src/anim/script/ext/revision/); here it is given the viewer's stored earlier models (read only), a
// file read for a model that is not stored, and a snapshot of the open model. Nothing is written: no store record, no ledger entry.
import { setRevisionPort } from '../../anim/script/ext/revision/port';
import { getRevision } from '../../ops/featureApis';
import { earlierByName, earlierFromFile, headSnapshotOf } from '../../revision/transient';

setRevisionPort({
  async stored(name) {
    const c = getRevision()?.controller;
    if (!c) return { snap: null, names: [] };
    await c.ready;
    if (!c.store) return { snap: null, names: [] };
    return earlierByName(c.store, name);
  },
  async pick(host) {
    // The name is a file reference: the viewer resolves it with the picker (it needs the click of Run). A refusal or a cancel is "none".
    try {
      const file = await host.io.read({ $file: 'earlier' });
      return await earlierFromFile(file);
    } catch {
      return null;
    }
  },
  async head() {
    const app = getRevision()?.controller.app;
    const loaded = app?.loaded;
    if (!app || !loaded) return null;
    return headSnapshotOf(loaded, app.modelName || 'model');
  },
});
