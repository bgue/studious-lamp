// The host side of the extension API (docs/design/script-extensions.md A.9): what the viewer and the CLI page offer to extensions.
// Pure registration tables; the viewer reads them. Each extension has a host file in src/plugins/scriptExt/<ns>.ts that calls these
// at import time.

import type { ColumnDef, ExtData } from './types';
import { registerExtColumns } from '../../../query/table';
import type { SceneModel } from '../../../types';

export type { ExtHost } from './types';
export { registerExtension } from './registry';

export { registerCueRunner, cueRunnerFor } from '../../cueRunners';
export type { CueRunnerEnv, CueRunnerFactory } from '../../cueRunners';

/** Make the columns of an extension appear in the query table of a model: `<ns>.<name>`, and the short name unless `short: false`. */
export function registerColumns(model: SceneModel, ns: string, cols: ColumnDef[], data: ExtData): void {
  registerExtColumns(model, ns, cols, data);
}
