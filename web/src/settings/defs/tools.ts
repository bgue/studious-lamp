// map.*, measure.*, clearance.*, penetrations.*, markup.*, pointcloud.* and xr.*: the settings of the tools.

import { S } from '../define';
import { defaultGroups } from '../../export/blenderGroups';
import { savedGroups, saveGroups } from '../../export/blenderGroupsStore';
import { MAP_ENABLED, mapField } from '../live';
import type { SettingDef } from '../types';

export const TOOL_DEFS: SettingDef[] = [
  { ...S('map.enabled', 'boolean', MAP_ENABLED, false, 'Map on', 'Shows the map under the model. It is always off at the start, and is switched on in the Map panel.', { scope: 'session' }), transient: true },
  S('map.provider', 'text', mapField('provider'), 'esri', 'Map provider', 'Where the tiles come from, such as esri, or custom.', { scope: 'session', maxLength: 40 }),
  S('map.opacity', 'number', mapField('opacity'), 1, 'Map opacity', 'How opaque the map is.', { min: 0, max: 1, step: 0.01, scope: 'session' }),
  S('map.radius', 'number', mapField('radius'), 150, 'Map radius', 'The radius of the disc of map around the model.', { min: 25, max: 1000, unit: 'm', scope: 'session' }),
  S('map.customAttribution', 'text', mapField('customAttribution'), '', 'Custom attribution', 'The credit shown for a custom provider.', { scope: 'session', maxLength: 200 }),

  S('measure.units', 'enum', 'p:measure.units', 'm', 'Units', 'The unit distances are shown in.', { values: ['m', 'mm'] }),
  S('measure.snap', 'boolean', 'p:measure.snap', true, 'Snap to vertices', 'Snaps a picked point to the nearest vertex.'),
  S('measure.mode', 'enum', 'p:measure.mode', 'point to point', 'Mode', 'Measure between two points or between two elements.', { values: ['point to point', 'element to element'] }),

  S('clearance.tight', 'number', 'p:clearance.tight', 0.05, 'Tight distance', 'Closer than this is tight.', { min: 0.005, max: 0.5, step: 0.005, unit: 'm' }),
  S('clearance.max', 'number', 'p:clearance.max', 0.5, 'Range', 'Context farther than this is not colored.', { min: 0.05, max: 5, step: 0.05, unit: 'm' }),

  S('penetrations.scope', 'enum', 'p:penetrations.scope', 'focus classes', 'Scope', 'Analyse the focus classes or only the focus.', { values: ['focus classes', 'focus only'] }),
  S('penetrations.markers', 'boolean', 'p:penetrations.markers', true, 'Markers', 'Draws a marker at each penetration.'),

  S('markup.page', 'enum', 'p:markup.page', 'A4', 'Page size', 'The page size of the drawings PDF.', { values: ['A4', 'Letter'] }),
  S('markup.pdfResolution', 'json', 'p:markup.pdfResolution', 200, 'PDF resolution', 'The resolution of the drawings PDF in dpi: screen, 150, 200 or 300.'),
  S('markup.weight', 'integer', 'p:markup.weight', 2, 'Line weight', 'The weight of a new line, from 1 to 4.', { min: 1, max: 4 }),
  S('markup.fill', 'boolean', 'p:markup.fill', false, 'Fill shapes', 'Fills new shapes.'),
  S('markup.viewLocked3d', 'enum', 'p:markup.viewLocked3d', 'near view + pin', 'View-locked drawings in 3D', 'Where drawings tied to a view show in 3D.', { values: ['near view + pin', 'pin only', 'hidden'] }),

  S('pointcloud.visible', 'boolean', 'p:pointcloud.visible', true, 'Visible', 'Shows the point cloud.'),
  S('pointcloud.pointSize', 'number', 'p:pointcloud.pointSize', 2, 'Point size', 'The size of a point in pixels.', { min: 1, max: 10, step: 0.5, unit: 'px' }),
  S('pointcloud.sizeAttenuation', 'boolean', 'p:pointcloud.sizeAttenuation', false, 'Size attenuation', 'Makes far points smaller.'),
  S('pointcloud.colorBy', 'enum', 'p:pointcloud.colourBy', 'rgb', 'Color by', 'What colors a point.', { values: ['rgb', 'intensity', 'height', 'classification', 'deviation'] }),
  S('pointcloud.budget', 'integer', 'p:pointcloud.budget', 3000000, 'Point budget', 'The most points drawn.', { min: 1000, max: 50000000 }),
  S('pointcloud.coordinates', 'enum', 'p:pointcloud.coordinates', 'project', 'Coordinates', 'Whether the cloud is in project or viewer coordinates.', { values: ['project', 'viewer'] }),
  S('pointcloud.offset', 'vec3', 'p:pointcloud.offset', [0, 0, 0], 'Offset', 'Moves the cloud by x, y and z.'),
  S('pointcloud.rotationDeg', 'angle', 'p:pointcloud.rotationDeg', 0, 'Rotation', 'Turns the cloud about the vertical axis.', { min: -360, max: 360, unit: 'deg' }),
  S('pointcloud.matrix', 'json', 'p:pointcloud.matrix', [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], 'Registration', 'The alignment, as 16 numbers.'),
  S('pointcloud.keepVertical', 'boolean', 'p:pointcloud.keepVertical', true, 'Keep vertical', 'Keeps the vertical axis when aligning.'),
  S('pointcloud.allowScale', 'boolean', 'p:pointcloud.allowScale', false, 'Allow scale', 'Lets the alignment change the scale.'),
  S('pointcloud.tolerance', 'number', 'p:pointcloud.tolerance', 0.02, 'Tolerance', 'The deviation that still counts as a fit.', { min: 0.0005, max: 5, step: 0.001, unit: 'm' }),
  S('pointcloud.scope', 'enum', 'p:pointcloud.scope', 'all elements', 'Deviation scope', 'Compare with all elements or only the focus.', { values: ['all elements', 'focus only'] }),

  S('xr.scale', 'enum', 'p:xr.scale', '1:1', 'AR scale', 'The scale of the model in AR.', { values: ['1:1', 'tabletop 1:50'] }),
  S('xr.pointerRays', 'boolean', 'p:xr.pointerRays', true, 'Pointer rays', 'Shows the controller rays.'),
  S('xr.fieldView', 'enum', 'p:xr.fieldView', 'ghosted', 'Field look', 'How the model looks in field AR.', { values: ['x-ray', 'ghosted', 'full'] }),
  S('xr.cutRadius', 'number', 'p:xr.cutRadius', 6, 'Cut radius', 'How far around you the model is shown in field AR.', { min: 0.1, max: 200, unit: 'm' }),
  S('xr.storeyCut', 'boolean', 'p:xr.storeyCut', true, 'Storey cut', 'Cuts the model to your storey in field AR.'),

  S('export.blender.groups', 'json', { kind: 'live', get: () => savedGroups(), set: (_app, v) => { const p = saveGroups(v); return p.length ? `${p[0]!.path}: ${p[0]!.message}` : undefined; } }, defaultGroups(), 'Blender export groups', 'The Blender export groups: a list of name, match, settings and enabled. The first group that matches an element takes it.', { scope: 'project', film: false }),
];
