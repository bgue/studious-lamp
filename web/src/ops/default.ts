// The one registry of the viewer and of the `xray` CLI bundle. Manifests are registered by `registerBuiltinOps` (ops/builtin.ts).

import { createRegistry } from './registry';

export const opRegistry = createRegistry();
