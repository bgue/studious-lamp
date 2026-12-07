// Host side of the film script extension (docs/design/script-extensions.md A.9): `subtitle` and `chapter` are not drawn by the viewer.
// The recorder collects them from the score into the sidecar files (src/anim/record/sidecars.ts), so their runners only let the player
// report the cue (the Script tab follows it). The still is the operator `film.picture` (src/ops/exportOps.ts).
import { registerCueRunner } from '../../anim/cueRunners';

registerCueRunner('subtitle', () => ({ update: () => undefined }));
registerCueRunner('chapter', () => ({ update: () => undefined }));
