// Host side of the zones script extension (docs/design/script-extensions.md A.9): the cue runners of `zone` and `zoneRemove`, and the
// reader of the origin shift that `inside zone` needs when a zone stands on a point. The extension's own pieces live in
// src/anim/script/ext/zones/; the overlay in src/anim/zones/.
import { registerCueRunner } from '../../anim/cueRunners';
import { setShiftReader } from '../../anim/zones/frame';
import { zoneRemoveRunner, zoneRunner } from '../../anim/zones/runner';

registerCueRunner('zone', zoneRunner);
registerCueRunner('zoneRemove', zoneRemoveRunner);
if (typeof window !== 'undefined') setShiftReader(() => window.__xray?.app.loaded?.model.originShift ?? null);
