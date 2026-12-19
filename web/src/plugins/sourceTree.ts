// The source tree (docs-features/source-tree.md): the upstream model's own tree, read from a `*.tree.json` file and linked to the elements.
// This plugin links the held trees whenever a model is on screen; the file is read by the file loader, the panel is the Source tree mode of the
// Model tab (ui/sourceTreePanel.ts), the `source.*` query columns come from sourcetree/columns.ts.

import type { AppPlugin } from '../app';
import { refreshPropsViews } from '../ui/propsView';
import { clearTrees, onSourceTree, setSourceModel, sourceState, wireSourceTree } from '../sourcetree/host';

declare global {
  interface Window {
    /** Smokes and tools: the state of the source tree of the open model. */
    __xraySourceTree?: {
      state(): { status: string; trees: number; lines: string[]; problems: string[]; nodes: number };
      clear(): void;
    };
  }
}

export const sourceTreePlugin: AppPlugin = {
  name: 'sourceTree',
  install(app) {
    wireSourceTree();
    window.__xraySourceTree = {
      state: () => {
        const s = sourceState();
        return { status: s.status, trees: s.trees, lines: s.lines, problems: s.problems, nodes: s.index ? s.index.trees.reduce((a, t) => a + t.tree.count, 0) : 0 };
      },
      clear: () => clearTrees(app.loaded?.model ?? null),
    };
    onSourceTree(() => {
      refreshPropsViews();
      window.dispatchEvent(new CustomEvent('xray-source-tree'));
    });
  },
  onModel(app) {
    if (app.loaded) setSourceModel(app.loaded.model, app.modelName);
  },
};
