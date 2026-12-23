// keys.* and ui.*: the keyboard and the layout of the page.

import { S } from '../define';
import { DOCK_COLLAPSED, DOCK_TAB, LEFT_SIDEBAR_COLLAPSED, POINTER_MODE, SHOW_ALL_TOOLS_BACKEND, TOOLBAR_HIDDEN, navField } from '../live';
import { DEFAULT_EYE_HEIGHT } from '../../input/walk';
import type { SettingDef } from '../types';

export const UI_DEFS: SettingDef[] = [
  S('keys.bindings', 'json', 'p:keymap', {}, 'Key bindings', 'Your key changes, as a map of action id to a list of key names.', { scope: 'user', aliases: ['xray.keymap', 'config:viewer.keymap'] }),
  S('keys.navigation.enabled', 'boolean', navField('enabled'), true, 'Keyboard navigation', 'Lets the keys move the camera.', { scope: 'user', aliases: ['xray.keynav#enabled'] }),
  S('keys.navigation.style', 'enum', navField('style'), 'bim', 'Navigation style', 'bim moves like a BIM app. game lets w a s d fly always.', { values: ['bim', 'game'], scope: 'user', aliases: ['xray.keynav#style'] }),
  S('keys.navigation.orbitSpeed', 'number', navField('orbitSpeed'), 90, 'Orbit speed', 'Degrees per second of an orbit key.', { min: 1, scope: 'user', unit: 'deg', aliases: ['xray.keynav#orbitSpeed'] }),
  S('keys.navigation.panSpeed', 'number', navField('panSpeed'), 1, 'Pan speed', 'How fast a pan key moves.', { min: 0.01, scope: 'user', aliases: ['xray.keynav#panSpeed'] }),
  S('keys.navigation.moveSpeed', 'number', navField('moveSpeed'), 1, 'Move speed', 'How fast a fly key moves.', { min: 0.01, scope: 'user', aliases: ['xray.keynav#moveSpeed'] }),
  S('keys.navigation.invertVertical', 'boolean', navField('invertVertical'), false, 'Invert vertical', 'Reverses the vertical look direction.', { scope: 'user', aliases: ['xray.keynav#invertVertical'] }),
  S('keys.navigation.smoothMoves', 'boolean', navField('smoothMoves'), true, 'Smooth moves', 'Eases the start and end of a camera move.', { scope: 'user', aliases: ['xray.keynav#smoothMoves'] }),
  S('keys.navigation.eyeHeight', 'number', navField('eyeHeight'), DEFAULT_EYE_HEIGHT, 'Eye height', 'The height of the eye above the floor in Walk mode.', { min: 0.2, max: 5, unit: 'm', scope: 'user', aliases: ['xray.keynav#eyeHeight'] }),
  S('keys.navigation.walkCollision', 'boolean', navField('walkCollision'), false, 'Walk collision', 'Stops short of walls in Walk mode.', { scope: 'user', aliases: ['xray.keynav#walkCollision'] }),

  S('ui.sidebar.collapsed', 'boolean', LEFT_SIDEBAR_COLLAPSED, false, 'Left sidebar folded', 'Folds the left sidebar.', { scope: 'user', aliases: ['xray.sidebar#collapsed'] }),
  S('ui.sidebar.tab', 'text', 's', 'model', 'Left sidebar tab', 'The tab the left sidebar opens on.', { aliases: [], maxLength: 40 }),
  S('ui.sidebar.width', 'integer', 's', 0, 'Left sidebar width', 'The width you dragged the left sidebar to. 0 is its own width.', { min: 0, max: 720, unit: 'px' }),
  S('ui.dock.collapsed', 'boolean', DOCK_COLLAPSED, false, 'Right sidebar folded', 'Folds the right sidebar.', { scope: 'user', aliases: ['xray.dock#collapsed'] }),
  S('ui.dock.tab', 'text', DOCK_TAB, 'properties', 'Right sidebar tab', 'The tab the right sidebar opens on.', { scope: 'user', maxLength: 40, aliases: ['xray.dock#tab'] }),
  S('ui.dock.width', 'integer', 's', 0, 'Right sidebar width', 'The width you dragged the right sidebar to, for every tab. 0 is the own width of each tab.', { min: 0, max: 720, unit: 'px' }),
  S('ui.topBar.visible', 'boolean', 'p:topBar.visible', true, 'Top bar', 'Shows the mode bar at the top.', { scope: 'user', aliases: ['xray.topbar#visible'] }),
  S('ui.toolbar.hidden', 'boolean', TOOLBAR_HIDDEN, false, 'Tool strip hidden', 'Hides the tool strip.', { scope: 'user', aliases: ['xray.toolbar#hidden'] }),
  S('ui.showAllTools', 'boolean', SHOW_ALL_TOOLS_BACKEND, false, 'Show all tools', 'Shows every tool in the tool strip, every right sidebar tab, the whole section strip and the technical status line. Off keeps the short main path.', { scope: 'user' }),
  S('ui.pointerMode', 'enum', POINTER_MODE, 'hand', 'Pointer mode', 'What a left drag does: hand orbits, arrow draws a selection box.', { values: ['hand', 'arrow'], scope: 'user', aliases: ['xray.pointerMode'] }),
  S('ui.whatsNew.seen', 'integer', 's', 0, 'Release seen', 'The newest release whose notes you have seen.', { min: 0, aliases: ['xray.whatsnew'] }),
  S('scripts.task.maxSeconds', 'integer', { kind: 'storage' }, 600, 'Task time limit', 'The seconds a task script may run before it stops.', { min: 1, max: 86400, unit: 's', aliases: ['xray.scripts.task.maxSeconds'] }),
  S('scripts.task.maxSteps', 'integer', { kind: 'storage' }, 100000, 'Task statement limit', 'The statements a task script may run before it stops. Each pass of a loop counts. One loop may run as many passes.', { min: 1000, max: 10000000, aliases: ['xray.scripts.task.maxSteps'] }),
  S('ui.help.enabled', 'boolean', 's', true, 'Help tips', 'Shows help text when you point at a control.', { aliases: ['xray.help'] }),
  S('ui.properties.listOpen', 'boolean', 's', true, 'Property list open', 'Keeps the property list of the properties panel open.', { aliases: ['xray.propsListOpen'] }),
  S('ui.views.grid', 'boolean', 's', false, 'Views as grid', 'Shows saved views as a grid of pictures.'),
  S('ui.views.dwellMs', 'integer', 's', 4000, 'View dwell', 'How long a view stays when you play the views.', { min: 500, unit: 'ms' }),
];
