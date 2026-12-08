// Host side of the fourd script extension (docs/design/script-extensions.md A.9): what it registers with the viewer at import time,
// through src/anim/script/ext/host.ts (registerCueRunner, registerColumns). The extension's own pieces live in src/anim/script/ext/fourd/.
// `gantt expand | collapse | strip | off` is drawn by the HUD from the score (src/anim/fourd/ganttState.ts), so its runner only lets the
// player report the cue (the Script tab follows it).
import { registerCueRunner } from '../../anim/cueRunners';

registerCueRunner('gantt', () => ({ update: () => undefined }));
