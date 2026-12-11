// view.*: what the 3D view looks like. x-ray and its classification, tiers, display, rendering, sightlines, view modes, imaging, section,
// gizmo, hover card and edges. All live in the params document today (the Parameters tab); the gizmo and the top bar also keep a copy
// in localStorage.

import { DEFAULT_CLASSIFICATION, DEFAULT_OVERRIDES, DEFAULT_SIGHTLINES } from '../../types';
import { S } from '../define';
import type { SettingDef } from '../types';

const tiers = [[...DEFAULT_CLASSIFICATION.focusClasses], ['IfcBeam', 'IfcColumn'], ['IfcSlab', 'IfcWall', 'IfcWallStandardCase', 'IfcFooting']];
const SL = DEFAULT_SIGHTLINES;
const TREAT = ['cut', 'ghost', 'cut + cap'];
const ORIENT = ['camera', 'locked', 'horizontal'];
const APPLY = ['all context', 'occluders only'];
const rgb = (a: number, b: number, c: number): number[] => [a, b, c];

export const VIEW_DEFS: SettingDef[] = [
  // ---- x-ray
  S('view.xray.enabled', 'boolean', 'p:xray', true, 'X-ray', 'Shows what is in the way of the focus as ghosts. Off draws the model as it is.'),
  S('view.xray.pinFloor', 'number', 'p:overrides.userPinFloor', DEFAULT_OVERRIDES.userPinFloor, 'User pin floor', 'The lowest opacity of an element you pinned.', { min: 0, max: 1, step: 0.01, film: false }),
  S('view.xray.categoryFloors', 'json', 'p:overrides.categoryFloors', { ...DEFAULT_OVERRIDES.categoryFloors }, 'Class floors', 'The lowest opacity per IFC class, as a map of class to number.', { film: false }),
  S('view.xray.focusClasses', 'list', 'p:classification.focusClasses', [...DEFAULT_CLASSIFICATION.focusClasses], 'Focus classes', 'The IFC classes that are the focus of the x-ray.', { film: false }),
  S('view.xray.contextClasses', 'list', 'p:classification.ctxClasses', [...DEFAULT_CLASSIFICATION.ctxClasses], 'Context classes', 'The IFC classes that are context around the focus.', { film: false }),
  S('view.xray.storeyBand', 'integer', 'p:classification.storeyBand', DEFAULT_CLASSIFICATION.storeyBand, 'Storey band', 'How many storeys above and below the focus count as near.', { min: 0, max: 5, film: false }),
  S('view.xray.bufferBase', 'number', 'p:classification.bufferBase', DEFAULT_CLASSIFICATION.bufferBase, 'Buffer base', 'The distance around the focus that counts as near.', { min: 0, max: 2, step: 0.01, unit: 'm', film: false }),
  S('view.xray.bufferScale', 'number', 'p:classification.bufferScale', DEFAULT_CLASSIFICATION.bufferScale, 'Buffer scale', 'How much the near distance grows with the size of the focus.', { min: 0, max: 2, step: 0.01, film: false }),
  S('view.xray.bufferLow', 'number', 'p:classification.bufferLo', DEFAULT_CLASSIFICATION.bufferLo, 'Buffer minimum', 'The smallest near distance.', { min: 0, max: 2, step: 0.01, unit: 'm', film: false }),
  S('view.xray.bufferHigh', 'number', 'p:classification.bufferHi', DEFAULT_CLASSIFICATION.bufferHi, 'Buffer maximum', 'The largest near distance.', { min: 0, max: 5, step: 0.01, unit: 'm', film: false }),

  // ---- tiers
  S('view.tiers.farMode', 'enum', 'p:farMode', 'opaque', 'Far mode', 'How elements far from the focus are drawn: opaque or hidden.', { values: ['opaque', 'hidden'] }),
  S('view.tiers.enabled', 'boolean', 'p:tiersMode', false, 'Tiers mode', 'Draws the model in tiers of classes instead of by distance to the focus.'),
  S('view.tiers.groups', 'json', 'p:tiers', tiers, 'Tiers', 'The classes of each tier, most important first, as a list of lists.', { film: false }),

  // ---- display
  S('view.display.edgeAlpha', 'number', 'p:display.edgeAlpha', 0.8, 'Edge opacity', 'How strong the drawn edges are.', { min: 0, max: 1, step: 0.01 }),
  S('view.display.ghostDesaturate', 'number', 'p:display.ghostDesaturate', 0.8, 'Ghost desaturation', 'How much colour a ghost loses. 1 is grey.', { min: 0, max: 1, step: 0.01 }),
  S('view.display.inFront', 'boolean', 'p:display.inFront', true, 'Focus in front', 'Draws the focus over what hides it.'),

  // ---- rendering
  S('view.rendering.orderIndependent', 'boolean', 'p:rendering.orderIndependent', true, 'Order-independent ghosts', 'Blends ghosts without sorting them, so they look the same from every side.'),
  S('view.rendering.depthWeight', 'number', 'p:rendering.depthWeight', 1, 'Depth weight', 'How much nearer ghosts count for. 1 is paper, 0 is flat.', { min: 0, max: 1, step: 0.05 }),

  // ---- sightlines
  S('view.sightlines.samplesPerObject', 'integer', 'p:sightlines.samplesPerObject', SL.samplesPerObject, 'Samples per element', 'Rays cast to each element to see how much of it is hidden.', { min: 1, max: 256 }),
  S('view.sightlines.maxSamples', 'integer', 'p:sightlines.maxSamples', SL.maxSamples, 'Sample budget', 'The most rays cast in one run.', { min: 10, max: 2000, step: 10 }),
  S('view.sightlines.alphaMin', 'number', 'p:sightlines.alphaMin', SL.alphaMin, 'Lowest opacity', 'The opacity of a fully hidden element.', { min: 0, max: 1, step: 0.01 }),
  S('view.sightlines.alphaMax', 'number', 'p:sightlines.alphaMax', SL.alphaMax, 'Highest opacity', 'The opacity of an element in the clear.', { min: 0, max: 1, step: 0.01 }),
  S('view.sightlines.gamma', 'number', 'p:sightlines.gamma', SL.gamma, 'Gamma', 'The curve from how hidden an element is to its opacity.', { min: 0.1, max: 3, step: 0.01 }),
  S('view.sightlines.smoothingRate', 'number', 'p:sightlines.smoothingRate', SL.smoothingRate, 'Smoothing rate', 'How fast opacity follows a change.', { min: 0.01, max: 1, step: 0.01 }),
  S('view.sightlines.occluderScope', 'enum', 'p:sightlines.occluderScope', SL.occluderScope, 'Occluder scope', 'Which elements can hide another: all or only the near ones.', { values: ['all', 'near'] }),
  S('view.sightlines.farWeight', 'number', 'p:sightlines.farWeight', SL.farWeight, 'Far weight', 'How much a far occluder counts against an element.', { min: 0, max: 1, step: 0.01 }),
  S('view.sightlines.layerWeighting', 'enum', 'p:sightlines.layerWeighting', SL.layerWeighting, 'Layer weighting', 'How layers of occluders add up: front, budget or uniform.', { values: ['front', 'budget', 'uniform'] }),
  S('view.sightlines.layerFalloff', 'number', 'p:sightlines.layerFalloff', SL.layerFalloff, 'Layer falloff', 'How fast each further layer counts less.', { min: 0.1, max: 1, step: 0.01 }),
  S('view.sightlines.layerBudget', 'integer', 'p:sightlines.layerBudget', SL.layerBudget, 'Layer budget', 'How many layers of occluders count.', { min: 1, max: 6 }),

  // ---- view modes
  S('view.modes.behind.enabled', 'boolean', 'p:viewModes.behind.enabled', false, 'Behind-only view', 'Draws only what lies behind the cut plane.'),
  S('view.modes.behind.frontTreatment', 'enum', 'p:viewModes.behind.frontTreatment', 'cut', 'Front treatment', 'What happens to what is in front of the plane.', { values: TREAT }),
  S('view.modes.behind.offset', 'number', 'p:viewModes.behind.offset', 0.2, 'Plane offset', 'Moves the cut plane from the focus.', { min: -2, max: 3, step: 0.01, unit: 'm' }),
  S('view.modes.behind.frontAlpha', 'number', 'p:viewModes.behind.frontAlpha', 0.12, 'Front opacity', 'The opacity of the ghosted front.', { min: 0, max: 1, step: 0.01 }),
  S('view.modes.behind.orientation', 'enum', 'p:viewModes.behind.orientation', 'camera', 'Plane orientation', 'Whether the plane follows the camera, stays locked or lies flat.', { values: ORIENT }),
  S('view.modes.behind.applyTo', 'enum', 'p:viewModes.behind.applyTo', 'all context', 'Apply to', 'Cut all context or only the occluders.', { values: APPLY }),
  S('view.modes.behind.keepXrayBehind', 'boolean', 'p:viewModes.behind.keepXrayBehind', false, 'Keep x-ray behind', 'Keeps the x-ray look for what lies behind the plane.'),
  S('view.modes.behind.capColor', 'vec3', 'p:viewModes.behind.capColour', rgb(0.93, 0.78, 0.5), 'Cap color', 'The color of the cut surface, as red, green and blue from 0 to 1.', { min: 0, max: 1 }),
  S('view.modes.peel.enabled', 'boolean', 'p:viewModes.peel.enabled', false, 'Partial peelback', 'Removes what is in front of the focus inside a window around it.'),
  S('view.modes.peel.radius', 'number', 'p:viewModes.peel.radius', 0.4, 'Window radius', 'The radius of the peelback window.', { min: 0.05, max: 3, step: 0.01, unit: 'm' }),
  S('view.modes.peel.slope', 'number', 'p:viewModes.peel.slope', 0.6, 'Window slope', 'How the window widens with depth.', { min: 0, max: 3, step: 0.01 }),
  S('view.modes.peel.feather', 'number', 'p:viewModes.peel.feather', 0.08, 'Window feather', 'The soft edge of the window.', { min: 0, max: 0.5, step: 0.005, unit: 'm' }),
  S('view.modes.peel.rimBand', 'boolean', 'p:viewModes.peel.rimBand', true, 'Rim band', 'Draws a colored band around the window.'),
  S('view.modes.peel.rimColor', 'vec3', 'p:viewModes.peel.rimColour', rgb(1, 0.55, 0.12), 'Rim color', 'The color of the rim band, as red, green and blue from 0 to 1.', { min: 0, max: 1 }),
  S('view.modes.peel.capColor', 'vec3', 'p:viewModes.peel.capColour', rgb(0.93, 0.78, 0.5), 'Cap color', 'The color of the cut surface, as red, green and blue from 0 to 1.', { min: 0, max: 1 }),
  S('view.modes.peel.outside', 'enum', 'p:viewModes.peel.outside', 'x-ray', 'Outside the window', 'How the model looks outside the window.', { values: ['x-ray', 'solid'] }),
  S('view.modes.peel.applyTo', 'enum', 'p:viewModes.peel.applyTo', 'all context', 'Apply to', 'Peel all context or only the occluders.', { values: APPLY }),
  S('view.modes.peel.animate', 'boolean', 'p:viewModes.peel.animate', true, 'Animate', 'Lets the window grow and shrink smoothly.'),
  S('view.modes.peel.depthEps', 'number', 'p:viewModes.peel.depthEps', 0.2, 'Depth tolerance', 'How far behind the surface the window still removes.', { min: 0, step: 0.01, unit: 'm' }),

  // ---- see-through (the top-bar mode that ghosts the outer walls or the shell; docs-features/see-through.md)
  S('view.seeThrough.enabled', 'boolean', 'p:seeThrough.enabled', false, 'See-through', 'Draws the chosen elements as pale ghosts and the rest as it is. The See-through mode turns it on.', { scope: 'user', film: false }),
  S('view.seeThrough.target', 'enum', 'p:seeThrough.target', 'outer-walls', 'See-through target', 'What is ghosted. The outer walls, the whole shell, all walls, or everything but the selection.', { scope: 'user', values: ['outer-walls', 'shell', 'all-walls', 'all-but-selection'], film: true }),
  S('view.seeThrough.opacity', 'number', 'p:seeThrough.opacity', 0.2, 'See-through opacity', 'How opaque a ghosted element stays. 1 is solid.', { scope: 'user', min: 0.05, max: 1, step: 0.01 }),
  S('view.seeThrough.desaturate', 'number', 'p:seeThrough.desaturate', 0.8, 'See-through colour loss', 'How much colour a ghosted element loses. 1 is grey.', { scope: 'user', min: 0, max: 1, step: 0.01 }),
  S('view.seeThrough.includeOpenings', 'boolean', 'p:seeThrough.includeOpenings', true, 'See-through windows and doors', 'Ghosts the windows and doors of a ghosted wall with it.', { scope: 'user', film: true }),

  // ---- imaging
  S('view.imaging.style', 'enum', 'p:imaging.style', 'standard', 'Render style', 'Standard, radiograph or MRI.', { values: ['standard', 'radiograph', 'mri'] }),
  S('view.imaging.palette', 'enum', 'p:imaging.palette', 'classic', 'Palette', 'The color ramp of the radiograph.', { values: ['classic', 'negative', 'fluoro'] }),
  S('view.imaging.exposure', 'number', 'p:imaging.exposure', 1, 'Exposure', 'The brightness of the image.', { min: 0.05, max: 4, step: 0.01 }),
  S('view.imaging.autoExposure', 'boolean', 'p:imaging.autoExposure', true, 'Auto exposure', 'Sets the exposure from the view.'),
  S('view.imaging.contrast', 'number', 'p:imaging.contrast', 1, 'Contrast', 'The contrast of the image.', { min: 0.2, max: 3, step: 0.01 }),
  S('view.imaging.boneGlow', 'number', 'p:imaging.boneGlow', 1, 'Bone glow', 'How bright dense parts glow.', { min: 0, max: 3, step: 0.01 }),
  S('view.imaging.tissueEdges', 'boolean', 'p:imaging.tissueEdges', true, 'Tissue edges', 'Draws the edges of light parts.'),
  S('view.imaging.mri.axis', 'enum', 'p:imaging.mri.axis', 'camera', 'Slice axis', 'The direction the MRI slice faces.', { values: ['camera', 'x', 'y', 'z'] }),
  S('view.imaging.mri.thickness', 'number', 'p:imaging.mri.thickness', 0.3, 'Slice thickness', 'The thickness of the MRI slice.', { min: 0.02, max: 3, step: 0.01, unit: 'm' }),
  S('view.imaging.mri.position', 'number', 'p:imaging.mri.position', 0.5, 'Slice position', 'Where the slice sits in the model, from 0 to 1.', { min: 0, max: 1, step: 0.005 }),
  S('view.imaging.mri.scan', 'boolean', 'p:imaging.mri.scan', false, 'Scan', 'Moves the slice through the model by itself.'),
  S('view.imaging.mri.scanSpeed', 'number', 'p:imaging.mri.scanSpeed', 0.25, 'Scan speed', 'How fast the slice moves.', { min: 0.02, max: 1, step: 0.01 }),

  // ---- section
  S('view.section.box.enabled', 'boolean', 'p:section.box.enabled', false, 'Section box', 'Cuts the model to a box.'),
  S('view.section.box.fit', 'enum', 'p:section.box.fit', 'selection', 'Box fit', 'What a new box is fitted to: the selection or the model.', { values: ['selection', 'model'] }),
  S('view.section.box.margin', 'number', 'p:section.box.margin', 0.5, 'Box margin', 'Space added around what the box is fitted to.', { min: 0, max: 5, step: 0.05, unit: 'm' }),
  S('view.section.plane.enabled', 'boolean', 'p:section.plane.enabled', false, 'Section plane', 'Cuts the model with a plane.'),
  S('view.section.plane.axis', 'enum', 'p:section.plane.axis', 'y', 'Plane axis', 'The axis the plane is normal to.', { values: ['x', 'y', 'z', 'camera', 'custom'] }),
  S('view.section.plane.offset', 'number', 'p:section.plane.offset', 0, 'Plane offset', 'Where the plane sits along its axis.', { min: -50, max: 50, step: 0.01, unit: 'm' }),
  S('view.section.plane.flip', 'boolean', 'p:section.plane.flip', false, 'Flip plane', 'Keeps the other side of the plane.'),
  S('view.section.caps', 'boolean', 'p:section.caps', true, 'Caps', 'Fills the cut surface.'),
  S('view.section.capColor', 'vec3', 'p:section.capColor', rgb(0.93, 0.78, 0.5), 'Cap color', 'The color of the cut surface, as red, green and blue from 0 to 1.', { min: 0, max: 1 }),
  S('view.section.showHandles', 'boolean', 'p:section.showHandles', true, 'Show handles', 'Shows the handles that move the box and the plane.'),

  // ---- gizmo
  S('view.gizmo.visible', 'boolean', 'p:gizmo.visible', true, 'View cube', 'Shows the view cube and the section strip.', { scope: 'user', aliases: ['xray.gizmo#visible'] }),
  S('view.gizmo.collapsed', 'boolean', 'p:gizmo.collapsed', false, 'View cube folded', 'Folds the view cube into its small button.', { scope: 'user', aliases: ['xray.gizmo#collapsed'] }),

  // ---- hover card
  S('view.hover.showOnHover', 'boolean', 'p:hoverInfo.showOnHover', true, 'Show on hover', 'Shows a card for the element under the pointer.'),
  S('view.hover.delayMs', 'integer', 'p:hoverInfo.delayMs', 350, 'Delay', 'How long the pointer rests before the card shows.', { min: 0, max: 2000, step: 10, unit: 'ms' }),
  S('view.hover.maxRows', 'integer', 'p:hoverInfo.maxRows', 6, 'Rows', 'The most property rows on the card.', { min: 0, max: 24 }),
  S('view.hover.showXrayState', 'boolean', 'p:hoverInfo.showXrayState', true, 'Show x-ray state', 'Adds how the x-ray treats the element.'),
  S('view.hover.highlight', 'boolean', 'p:hoverInfo.highlight', true, 'Highlight', 'Highlights the element under the pointer.'),
  S('view.hover.propertyFilter', 'text', 'p:hoverInfo.propertyFilter', 'Attr.ObjectType, *.IsExternal, *.LoadBearing, *.FireRating, *.Reference, Qto*.Length, Qto*.Width, Qto*.Height, Qto*.NetVolume, *Quantities.Length, *Quantities.Width, *Quantities.Height, *Quantities.NetVolume', 'Property filter', 'Which properties the card shows, as comma separated patterns.'),
  S('view.hover.allPropsInSidebar', 'boolean', 'p:hoverInfo.allPropsInSidebar', false, 'All properties in sidebar', 'Lists every property in the sidebar, not only the filtered ones.'),

  // ---- edges (the cinematic edge glow and the occluder edges)
  S('view.edges.glow', 'boolean', 'p:cinematic.edgeGlow', false, 'Edge glow', 'Makes the edges of the focus glow.'),
  S('view.edges.glowStrength', 'number', 'p:cinematic.glowStrength', 0.45, 'Glow strength', 'How strong the glow is.', { min: 0, max: 2, step: 0.01 }),
  S('view.edges.glowPulse', 'boolean', 'p:cinematic.glowPulse', false, 'Glow pulse', 'Lets the glow pulse slowly.'),
  S('view.edges.glowColor', 'colour', 'p:cinematic.glowColor', '#ff7a1a', 'Glow color', 'The color of the glow.'),
  S('view.edges.glowScope', 'enum', 'p:cinematic.glowScope', 'focus', 'Glow scope', 'Which elements glow: the focus, the near ones or all.', { values: ['focus', 'near', 'all'] }),
  S('view.edges.glowAdditive', 'boolean', 'p:cinematic.glowAdditive', true, 'Additive glow', 'Adds the glow to the picture instead of blending it.'),
  S('view.edges.occluders', 'enum', 'p:cinematic.occEdges', 'off', 'Occluder edges', 'How visible the edges of occluding elements are.', { values: ['off', 'faint', 'strong'] }),
  S('view.edges.hiddenOutline', 'enum', 'p:cinematic.hiddenOutline', 'off', 'Hidden outline', 'How the outline of a hidden element is drawn.', { values: ['dashed', 'dim', 'off'] }),
];
