// The operators built into the viewer and the CLI bundle: manifests only (data, `poll`, a lazy `load`), so registering them pulls in no
// feature code. Idempotent per registry.

import { NAV_OPS } from '../input/navOps';
import { INPUT_OPS } from '../input/ops';
import { DISPATCH_OPS } from '../dispatch/ops';
import { ISSUE_OPS } from '../issues/ops';
import { ISSUE_EDIT_OPS } from '../issues/issueOps';
import { PHOTO_OPS } from '../photos/photoOps';
import { PARTITION_OPS } from '../partition/ops';
import { DISPLAY_OPS } from '../plugins/displayOps';
import { PLUGIN_OPS } from '../plugins/pluginOps';
import { SHOT_OPS } from '../shots/shotOps';
import { FILM_OPS } from '../anim/filmOps';
import { FOURD_OPS } from '../map4d/fourdOps';
import { GAP_OPS } from './gapOps';
import { MODEL_OPS } from './modelOps';
import { FLYTHROUGH_OPS } from '../views/flythroughOps';
import { CHECK_OPS } from './checkOps';
import { CORE_OPS } from './coreOps';
import { DATA_OPS } from './dataOps';
import { EXPORT_OPS } from './exportOps';
import { EXT_OPS } from './extOps';
import { APP_OPS } from './appOps';
import { MODE_OPS } from './modeOps';
import { REVIEW_OPS } from './reviewOps';
import { SETTINGS_OPS } from './settingsOps';
import { STORE_OPS } from './storeOps';
import { TOOL_OPS } from './toolOps';
import type { OpRegistry } from './types';

export const BUILTIN_OPS = [...CORE_OPS, ...INPUT_OPS, ...PLUGIN_OPS, ...ISSUE_OPS, ...DISPATCH_OPS, ...PHOTO_OPS, ...PARTITION_OPS, ...DATA_OPS, ...DISPLAY_OPS, ...EXPORT_OPS, ...MODE_OPS, ...TOOL_OPS, ...REVIEW_OPS, ...NAV_OPS, ...APP_OPS, ...SHOT_OPS, ...EXT_OPS, ...SETTINGS_OPS, ...ISSUE_EDIT_OPS, ...FLYTHROUGH_OPS, ...FILM_OPS, ...STORE_OPS, ...FOURD_OPS, ...GAP_OPS, ...MODEL_OPS, ...CHECK_OPS];

const done = new WeakSet<OpRegistry>();

export function registerBuiltinOps(reg: OpRegistry): void {
  if (done.has(reg)) return;
  done.add(reg);
  for (const op of BUILTIN_OPS) reg.register(op);
}
