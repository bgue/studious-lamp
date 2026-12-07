// Host side of the look script extension (docs/design/script-extensions.md A.9): the cue runners it registers with the viewer at import
// time, through src/anim/cueRunners.ts (the leak rule keeps host files out of the script modules). The extension's own pieces live in src/anim/script/ext/look/; the runner and the legend
// content are in src/anim/look/ (the HUD layer draws the legend from the score, so a recorded film has it).
import { registerCueRunner } from '../../anim/cueRunners';
import { lookRunner } from '../../anim/look/runner';
import type { ViewerLookSink } from '../../anim/fourd/viewerSink';

// ghost, desaturate, highlight, clear look: per-element channels of the 4D look sink (alpha factor, saturation, highlight colour).
registerCueRunner('look', (cue, index, env) => lookRunner(cue, index, { resolve: env.resolve }, env.sink as ViewerLookSink));
// legend: drawn by the HUD layer from the score; the runner only lets the player report the cue.
registerCueRunner('legend', () => ({ update: () => undefined }));
