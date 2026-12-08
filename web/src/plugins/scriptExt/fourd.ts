// Host side of the fourd script extension (docs/design/script-extensions.md A.9): what it registers with the viewer at import time,
// through src/anim/script/ext/host.ts (registerCueRunner, registerColumns). The extension's own pieces live in src/anim/script/ext/fourd/.
// `gantt expand | collapse | strip | off` is drawn by the HUD from the score (src/anim/fourd/ganttState.ts), so its runner only lets the
// player report the cue (the Script tab follows it).
import { registerCueRunner } from '../../anim/cueRunners';
import { getLiveSchedule } from '../../anim/fourd/liveTask';

registerCueRunner('gantt', () => ({ update: () => undefined }));

// `inactive desaturate N percent` and `temporary works off | on | see-through N percent`: they change the look of the film that runs.
// The running schedule is the live one (src/anim/fourd/liveTask.ts); with none running the statement has nothing to change.
registerCueRunner('inactive', (cue) => ({ update: () => getLiveSchedule()?.setInactive?.(cue.percent) }));
registerCueRunner('tempWorks', (cue) => ({ update: () => getLiveSchedule()?.setTempWorks?.(cue.mode, cue.opacity) }));
