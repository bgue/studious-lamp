// Partitions plugin (docs/design/partitions.md): the partitions of the loaded model, computed on first use (the Issues panel, a filter on a
// location column, an operator, this dialog), never on load. Provides the `partitions` service, the palette entry that opens the dialog and
// the runtime the `partition.*` operators and `IssueField.location` use. Wiring only: the work is in src/partition.

import type { AppPlugin, ViewerApp } from '../app';
import { registerAction } from '../input/actions';
import { sourcesOf } from '../ifcsave/source';
import { modelSetIdOf } from '../ledger/recorder';
import { createPartitionRuntime } from '../partition/runtime';
import type { PartitionRuntime } from '../partition/runtime';
import type { PartitionsDialog } from '../partition/ui';
import type { StorageLike } from '../selectionSets';
import type { LoadedModel } from '../model/loader';

function safeStorage(): StorageLike | null {
  try {
    const s = window.localStorage;
    s.getItem('xray.probe');
    return s;
  } catch {
    return null;
  }
}

let current: { close(): void } | null = null;

export const partitionsPlugin: AppPlugin = {
  name: 'partitions',

  install(app: ViewerApp): void {
    const runtimes = new WeakMap<LoadedModel, PartitionRuntime>();
    const listeners = new Set<() => void>();
    let dialog: PartitionsDialog | null = null;

    function runtime(): PartitionRuntime | null {
      const loaded = app.loaded;
      if (!loaded) return null;
      let rt = runtimes.get(loaded);
      if (!rt) {
        const files = (sourcesOf.get(loaded) ?? []).map((s) => ({ sha256: s.sha256 ?? '' }));
        rt = createPartitionRuntime({
          scene: loaded.model,
          modelSetId: modelSetIdOf(files),
          storage: safeStorage(),
          tagKey: () => window.__xrayField?.lastImport?.tagProperties[0]?.property,
        });
        rt.onChange(() => { for (const l of [...listeners]) l(); });
        runtimes.set(loaded, rt);
      }
      return rt;
    }

    const close = (): void => { dialog?.close(); dialog = null; };
    const open = (): void => {
      const rt = runtime();
      if (!rt) { app.showMessage?.('No model loaded'); setTimeout(() => app.showMessage?.(null), 2000); return; }
      dialog?.close();
      void import('../partition/ui').then((m) => { dialog = m.openPartitionsDialog(rt, { onClose: () => { dialog = null; } }); });
    };
    const service = Object.assign({ runtime, open, close }, { onChange: (cb: () => void): (() => void) => { listeners.add(cb); return () => listeners.delete(cb); } });
    app.services.provide('partitions', service);
    current = service;

    registerAction({
      id: 'partitions.open', label: 'Partitions: location schemes...', group: 'Panels', keys: [],
      description: 'Show how the model is divided (storey, unit, deck level, grid bay, chainage), confirm the tag prefix, set the cluster gap and rename cells',
      enabled: () => !!app.loaded,
      run: () => open(),
    });
  },

  onModel(): void {
    // a new model: the dialog of the old one is closed (the runtime of a model lives with it)
    current?.close();
  },
};
