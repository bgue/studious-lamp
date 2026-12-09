// fourd.*: 4D. The film style of the 4D configuration (configuration section `fourd`, `config.style`), the Gantt panel state and the
// switch that folds the view cube while a film plays. Spelled `fourd` everywhere in this tree.

import { S } from '../define';
import { MINIMISE_GIZMO, ganttField } from '../live';
import type { SettingDef } from '../types';

const st = (path: string, kind: 'boolean' | 'number' | 'integer' | 'enum' | 'json', key: string, def: unknown, label: string, help: string, o: Parameters<typeof S>[6] = {}): SettingDef =>
  S(`fourd.style.${path}`, kind, `c:fourd:config.style.${key}`, def, label, help, o);

export const FOURD_DEFS: SettingDef[] = [
  st('view', 'enum', 'view', 'planned', 'View', 'Planned dates, actual dates or the variance between them.', { values: ['planned', 'actual', 'variance'] }),
  st('unbuilt', 'enum', 'unbuilt', 'hidden', 'Unbuilt elements', 'Whether work not yet started is hidden or a faint ghost.', { values: ['hidden', 'ghost'] }),
  st('window', 'json', 'window', { kind: 'all' }, 'Window', 'The whole job, a lookahead from a date, or a range, as a map.'),
  st('length', 'number', 'length', 120, 'Film length', 'The length of the film. Fixed pace is the other choice.', { min: 1, unit: 's' }),
  st('daysPerSecond', 'json', 'daysPerSecond', null, 'Pace', 'Schedule days per second of film, instead of a fixed length. Null uses the length.'),
  st('pace', 'enum', 'pace', 'warp', 'Pace mode', 'Fixed is linear time. Warp gives busy weeks more screen time.', { values: ['fixed', 'warp'] }),
  st('camera', 'enum', 'camera', 'director', 'Camera', 'The director frames the work, the camera stays fixed, or none.', { values: ['director', 'fixed', 'none'] }),
  st('explode', 'enum', 'explode', 'auto', 'Explode', 'Pulls the floors apart while they are built: auto, floor or off.', { values: ['auto', 'floor', 'off'] }),
  st('zoneCameras', 'json', 'zoneCameras', {}, 'Zone cameras', 'Saved view per storey or zone, as a map of name to view name.'),
  st('finale', 'enum', 'finale', 'none', 'Finale', 'The closing shot: none, dolly or orbit.', { values: ['none', 'dolly', 'orbit'] }),
  st('fadeIn', 'number', 'fadeIn', 0.6, 'Fade in', 'Seconds a built element takes to fade in.', { min: 0, unit: 's' }),
  st('issuesInFilm', 'boolean', 'issuesInFilm', false, 'Issues in film', 'Shows the issue pins and drawings while the film plays.'),
  st('legend', 'enum', 'legend', 'on', 'Legend', 'The color legend of the film.', { values: ['on', 'off'] }),
  st('strip', 'enum', 'strip', 'on', 'Schedule strip', 'The thin schedule band along the bottom.', { values: ['on', 'off'] }),
  st('gantt', 'enum', 'gantt', 'strip', 'Gantt in film', 'No Gantt, the strip, or a compact panel.', { values: ['off', 'strip', 'panel'] }),
  st('inactive.desaturate', 'number', 'desaturateInactive', 0, 'Inactive look', 'How much grayer inactive work is drawn, in percent.', { min: 0, max: 100, unit: '%' }),
  st('temporaryWorks.mode', 'enum', 'temporaryWorks', 'on', 'Temporary works', 'Scaffold and formwork: off, on or alpha.', { values: ['off', 'on', 'alpha'] }),
  st('temporaryWorks.opacity', 'number', 'temporaryWorksOpacity', 40, 'Temporary works opacity', 'How see-through temporary works are in alpha mode, in percent.', { min: 0, max: 100, unit: '%' }),
  st('xrayFocus', 'boolean', 'xrayFocus', true, 'X-ray focus', 'The active elements are the x-ray focus.'),
  st('sectionBox', 'enum', 'sectionBox', 'auto', 'Section box', 'Cuts the model to the work: auto or off.', { values: ['auto', 'off'] }),
  st('labels', 'integer', 'labels', 3, 'Labels', 'The most activity labels at once.', { min: 0 }),
  st('criticalFloatHours', 'json', 'criticalFloatHours', 0, 'Critical float', 'Activities with float at or under this many hours are critical. Null uses the driving path.'),
  st('colors', 'json', 'colours', {}, 'Trade colors', 'Trade colors as a map of trade to #rrggbb.'),
  st('captions', 'boolean', 'captions', true, 'Captions', 'Shows captions in the film.'),
  st('milestoneHold', 'number', 'milestoneHold', 1.5, 'Milestone hold', 'The least time a milestone stays on screen.', { min: 0, unit: 's' }),
  S('fourd.split', 'json', 'c:fourd:config.split', {}, 'Split rules', 'How an element that spans several activities is split, as a map.'),

  S('fourd.gantt.shown', 'boolean', ganttField('shown'), true, 'Gantt shown', 'Shows the Gantt panel.', { scope: 'user', aliases: ['xray.gantt#shown'] }),
  S('fourd.gantt.collapsed', 'boolean', ganttField('collapsed'), false, 'Gantt collapsed', 'Folds the Gantt panel to its header.', { scope: 'user', aliases: ['xray.gantt#collapsed'] }),
  S('fourd.gantt.height', 'integer', ganttField('height'), 250, 'Gantt height', 'The height of the open panel in pixels.', { min: 96, unit: 'px', scope: 'user', aliases: ['xray.gantt#height'] }),
  S('fourd.minimizeGizmo', 'boolean', MINIMISE_GIZMO, true, 'Fold view cube in film', 'Folds the view cube while a film plays.', { scope: 'user', aliases: ['xray.4d.minimiseGizmo', 'fourd.minimiseGizmo'] }),
];
