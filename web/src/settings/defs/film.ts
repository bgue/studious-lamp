// film.*: making films and stills. The cinematic effects (the Cinematic folders of the Parameters tab), the record options, the
// fly-through panel and the defaults of a still.

import { S } from '../define';
import { postField } from '../live';
import type { SettingDef } from '../types';

const c = (path: string, kind: 'boolean' | 'number' | 'integer' | 'enum' | 'colour', old: string, def: unknown, label: string, help: string, o: Parameters<typeof S>[6] = {}): SettingDef =>
  S(`film.cinematic.${path}`, kind, `p:cinematic.${old}`, def, label, help, o);
const rec = (field: string): string => `s:xray.record.options#${field}`;

export const FILM_DEFS: SettingDef[] = [
  c('flyTo', 'boolean', 'flyTo', true, 'Fly to selection', 'Flies the camera to what you select.'),
  c('flyMs', 'integer', 'flyMs', 900, 'Fly duration', 'How long the fly-to takes.', { min: 200, max: 3000, step: 50, unit: 'ms' }),
  c('reveal', 'boolean', 'reveal', true, 'Staggered reveal', 'Reveals ghosts one after the other.'),
  c('dressing', 'boolean', 'dressing', true, 'Sky, fog, lights', 'Adds a sky, fog and lights.'),
  c('fogStrength', 'number', 'fogStrength', 0.4, 'Fog strength', 'How thick the fog is.', { min: 0, max: 0.8, step: 0.01 }),
  c('groundShadow', 'boolean', 'groundShadow', false, 'Ground shadow', 'Draws a shadow plane under the model.'),
  c('shadowStrength', 'number', 'shadowStrength', 0.5, 'Shadow strength', 'How dark the ground shadow is.', { min: 0, max: 0.8, step: 0.01 }),
  c('bloom', 'boolean', 'bloom', false, 'Selective bloom', 'Makes the focus glow softly.'),
  c('bloomStrength', 'number', 'bloomStrength', 0.175, 'Bloom strength', 'How strong the bloom is.', { min: 0, max: 1, step: 0.005 }),
  c('bloomRadius', 'number', 'bloomRadius', 0.45, 'Bloom radius', 'How far the bloom spreads.', { min: 0, max: 1, step: 0.01 }),
  c('bloomPulse', 'boolean', 'bloomPulse', false, 'Bloom pulse', 'Lets the bloom pulse slowly.'),
  c('autoOrbit', 'boolean', 'autoOrbit', false, 'Auto-orbit', 'Turns the camera around the target.'),
  c('orbitSpeed', 'number', 'orbitSpeed', 8, 'Orbit speed', 'Degrees per second; negative turns the other way.', { min: -60, max: 60, step: 0.5, unit: 'deg' }),
  c('dollySpeed', 'number', 'dollySpeed', 1.5, 'Dolly speed', 'How fast the camera moves along a run.', { min: 0.1, max: 10, step: 0.1 }),
  c('dollyHeight', 'number', 'dollyHeight', 0.8, 'Dolly height', 'The camera height above the run.', { min: -2, max: 6, step: 0.1, unit: 'm' }),
  c('tourHold', 'number', 'tourHold', 3, 'Tour hold', 'How long the tour stays at each stop.', { min: 0.5, max: 15, step: 0.5, unit: 's' }),
  c('tourLoop', 'boolean', 'tourLoop', false, 'Tour loop', 'Starts the tour again when it ends.'),
  c('sweep.enabled', 'boolean', 'sweep.enabled', true, 'Sweep reveal', 'Reveals the model with a moving band.'),
  c('sweep.mode', 'enum', 'sweep.mode', 'both', 'Sweep mode', 'Stagger, sweep or both.', { values: ['stagger', 'sweep', 'both'] }),
  c('sweep.durationMs', 'integer', 'sweep.durationMs', 1000, 'Sweep duration', 'How long the sweep takes.', { min: 200, max: 3000, step: 50, unit: 'ms' }),
  c('sweep.bandWidth', 'number', 'sweep.bandWidth', 0.15, 'Sweep band width', 'The width of the moving band.', { min: 0.02, max: 0.6, step: 0.01, unit: 'm' }),
  c('grade.enabled', 'boolean', 'grade.enabled', true, 'Depth grading', 'Grades colors by depth.'),
  c('grade.strength', 'number', 'grade.strength', 0.5, 'Grading strength', 'How strong the depth grading is.', { min: 0, max: 1, step: 0.01 }),
  c('sightlines.autoOnSelect', 'boolean', 'sightlines.autoOnSelect', false, 'Rays on selection', 'Shows sight rays when you select.'),
  c('sightlines.style', 'enum', 'sightlines.style', 'lines', 'Ray style', 'Lines, dots or both.', { values: ['lines', 'dots', 'both'] }),
  c('sightlines.which', 'enum', 'sightlines.which', 'all', 'Which rays', 'All, blocked or unblocked rays.', { values: ['all', 'blocked', 'unblocked'] }),
  c('sightlines.colorByHit', 'boolean', 'sightlines.colorByHit', true, 'Color by hit', 'Colors a ray by what it hits.'),
  c('sightlines.max', 'integer', 'sightlines.max', 200, 'Most rays', 'The most rays drawn.', { min: 10, max: 500, step: 10 }),
  c('sightlines.durationS', 'number', 'sightlines.durationS', 1.5, 'Ray fade', 'How long the rays stay.', { min: 0.2, max: 6, step: 0.1, unit: 's' }),
  c('explode.source', 'enum', 'explode.source', 'auto', 'Explode source', 'What is pulled apart: auto, selection, occluders or both.', { values: ['auto', 'selection', 'occluders', 'both'] }),
  c('explode.mode', 'enum', 'explode.mode', 'radial', 'Explode mode', 'Radial, storeys or both.', { values: ['radial', 'storeys', 'radial+storeys'] }),
  c('explode.factor', 'number', 'explode.factor', 1, 'Radial factor', 'How far parts move outward.', { min: 0, max: 3, step: 0.05 }),
  c('explode.storeyGap', 'number', 'explode.storeyGap', 3, 'Storey gap', 'The gap between storeys.', { min: 0, max: 10, step: 0.1, unit: 'm' }),
  c('explode.minPush', 'number', 'explode.minPush', 0.5, 'Least push', 'The least a part moves.', { min: 0, max: 3, step: 0.05, unit: 'm' }),
  c('explode.durationMs', 'integer', 'explode.durationMs', 800, 'Explode duration', 'How long the explode takes.', { min: 100, max: 3000, step: 50, unit: 'ms' }),
  c('fly.segmentS', 'number', 'fly.segmentS', 2.5, 'Segment time', 'The time of each leg of a fly-through.', { min: 0.1, unit: 's' }),

  S('film.cinematic.post.ao', 'boolean', postField('ao'), false, 'Ambient occlusion', 'Darkens creases for depth.', { scope: 'session', film: true, scriptPath: 'post.ao', aliases: ['post.ao'] }),
  S('film.cinematic.post.aoRadius', 'number', postField('aoRadius'), 0.6, 'AO radius', 'The reach of the ambient occlusion.', { scope: 'session', min: 0.05, max: 3, step: 0.05, unit: 'm' }),
  S('film.cinematic.post.aoIntensity', 'number', postField('aoIntensity'), 1, 'AO intensity', 'How dark the ambient occlusion is.', { scope: 'session', min: 0, max: 2, step: 0.05 }),
  S('film.cinematic.post.vignette', 'boolean', postField('vignette'), false, 'Vignette', 'Darkens the corners.', { scope: 'session', film: true, scriptPath: 'post.vignette', aliases: ['post.vignette'] }),
  S('film.cinematic.post.vignetteDarkness', 'number', postField('vignetteDarkness'), 0.7, 'Vignette darkness', 'How dark the corners get.', { scope: 'session', min: 0, max: 1.5, step: 0.05 }),
  S('film.cinematic.post.dof', 'boolean', postField('dof'), false, 'Depth of field', 'Blurs what is out of focus while a fly-through plays.', { scope: 'session' }),
  S('film.cinematic.post.dofAperture', 'number', postField('dofAperture'), 0.5, 'Aperture', 'How strong the depth of field blur is.', { scope: 'session', min: 0, max: 1, step: 0.01 }),
  S('film.cinematic.post.motionBlur', 'number', postField('motionBlur'), 0, 'Motion blur', 'How much of the last frame stays while a fly-through plays.', { scope: 'session', min: 0, max: 0.9, step: 0.01 }),

  S('film.record.size', 'text', rec('size'), '1920x1080', 'Video size', 'A listed size such as 1920x1080, window, or any WxH from 16 to 16384.', { maxLength: 12 }),
  S('film.record.fps', 'integer', rec('fps'), 30, 'Frame rate', 'Frames per second of a recording.', { min: 1, max: 120 }),
  S('film.record.quality', 'enum', rec('quality'), 'medium', 'Quality', 'The video quality: low, medium or high.', { values: ['low', 'medium', 'high'] }),
  S('film.record.format', 'enum', rec('format'), 'auto', 'Format', 'The file format: auto, mp4, webm or png frames.', { values: ['auto', 'mp4', 'webm', 'png'] }),
  S('film.record.hud', 'boolean', rec('hud'), true, 'Include HUD', 'Draws captions, labels and the progress bar into the frames.'),
  S('film.flythrough.panelOpen', 'boolean', { kind: 'storage', key: 'xray.flythrough.ui', codec: { enc: (v) => (v ? 'open' : 'closed'), dec: (r) => (r === null ? undefined : r !== 'closed') }, reload: true }, true, 'Fly-through panel open', 'Keeps the fly-through panel open in the Views tab.', { aliases: ['xray.flythrough.ui'] }),

  S('film.still.width', 'integer', 's:xray.still.options#width', 1920, 'Still width', 'The width of a still in pixels.', { min: 16, max: 16384, unit: 'px' }),
  S('film.still.height', 'integer', 's:xray.still.options#height', 1080, 'Still height', 'The height of a still in pixels.', { min: 16, max: 16384, unit: 'px' }),
  S('film.still.scale', 'number', 's:xray.still.options#scale', 1, 'Still scale', 'A multiple of the size, for a sharper still.', { min: 0.25, max: 4, step: 0.25 }),
  S('film.still.format', 'enum', 's:xray.still.options#format', 'png', 'Still format', 'The file format of a still: png or jpg.', { values: ['png', 'jpg'] }),
  S('film.still.background', 'text', 's:xray.still.options#background', 'scene', 'Still background', 'A color such as #ffffff, or scene to keep the viewer background.', { maxLength: 9 }),
  S('film.still.transparent', 'boolean', 's:xray.still.options#transparent', false, 'Still transparent', 'Leaves the background out of a png still.'),
  S('film.still.hud', 'boolean', 's:xray.still.options#hud', false, 'Still HUD', 'Draws captions and labels into a still.'),
];
