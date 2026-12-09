// classify.*: the classifier. The settings of the Classify drawer (the params section `classify`, and the configuration sections
// `classify` and `review`), the review walk zoom and the switches of the facets and the concrete rules.

import { S } from '../define';
import { CONCRETE_SWITCH, facetSwitch } from '../live';
import type { SettingDef } from '../types';

/** A drawer setting: `p:classify.<name>`, with the place it has in the configuration file as an alias. */
const c = (path: string, kind: 'boolean' | 'number' | 'integer' | 'enum' | 'text' | 'json', name: string, cfg: string | null, def: unknown, label: string, help: string, o: Parameters<typeof S>[6] = {}): SettingDef =>
  S(`classify.${path}`, kind, `p:classify.${name}`, def, label, help, { scope: 'user', ...o, aliases: [...(o.aliases ?? []), ...(cfg ? [`config:${cfg}`] : [])] });

export const CLASSIFY_DEFS: SettingDef[] = [
  c('provider', 'enum', 'provider', 'classify.provider', 'off', 'Provider', 'Which model answers: off, decision, d3, webllm, jev or mock.', { values: ['off', 'decision', 'd3', 'webllm', 'jev', 'mock'] }),
  c('schemaUrl', 'text', 'schemaUrl', null, '', 'Schema address', 'The address of a classification schema file. Empty uses the built-in schema.'),
  c('minConfidence', 'json', 'minConfidence', 'classify.minConfidence', null, 'Review below', 'Results below this confidence need review. Null uses the value of the schema.', { film: false }),
  c('writePset', 'boolean', 'writePset', 'classify.writePset', true, 'Write properties', 'Writes the results as properties under the property set of the schema.'),
  c('rulesMode', 'enum', 'rulesMode', 'classify.rulesMode', 'final', 'Rules', 'Whether the rules answer where certain (final) or are not run (off).', { values: ['final', 'off'] }),
  c('calibration', 'enum', 'calibration', 'classify.calibration.mode', 'auto', 'Calibration', 'How the confidence is scaled: auto, fitted, manual or off.', { values: ['auto', 'fitted', 'manual', 'off'] }),
  c('images.mode', 'enum', 'images', 'classify.images.mode', 'off', 'Pictures', 'Which pictures of the element a provider gets.', { values: ['off', 'isolated', 'context', 'both'] }),
  c('images.style', 'enum', 'imageStyle', 'classify.images.style', 'render', 'Picture style', 'Shaded render or a simple line drawing.', { values: ['render', 'vector'] }),
  c('images.plan', 'boolean', 'imagePlan', 'classify.images.plan', false, 'Plan picture', 'Adds a plan view of the element alone to the isolated picture.'),
  c('images.size', 'integer', 'imageSize', 'classify.images.size', 384, 'Picture size', 'The size of a picture, a multiple of 32.', { min: 256, max: 512, step: 32, unit: 'px' }),
  c('images.margin', 'integer', 'imageMargin', 'classify.images.margin', 25, 'Picture margin', 'The margin of the context box, in percent of the largest side.', { min: 0, max: 200, unit: '%' }),
  c('geometry.text', 'enum', 'geometryText', 'classify.geometry.text', 'off', 'Geometry as text', 'Sends the geometry as SVG text in the state.', { values: ['off', 'svg'] }),
  c('geometry.context', 'boolean', 'geometryContext', 'classify.geometry.context', true, 'Geometry context', 'Adds the elements around the element to the SVG.'),
  c('geometry.vector', 'boolean', 'geometryVector', 'classify.geometry.vector', false, 'Shape descriptor', 'Adds a one-line numeric shape descriptor to the state.'),
  c('review.zoom', 'enum', 'reviewZoom', 'review.zoom', 'surroundings', 'Review zoom', 'How far the review walk frames the element: close, surroundings, room or storey.', { values: ['close', 'surroundings', 'room', 'storey'] }),

  S('classify.facets.trade', 'boolean', facetSwitch('Trade'), true, 'Facet Trade', 'Switches the Trade facet on or off.', { scope: 'user' }),
  S('classify.facets.placement', 'boolean', facetSwitch('Placement'), true, 'Facet Placement', 'Switches the Placement facet on or off.', { scope: 'user' }),
  S('classify.facets.material', 'boolean', facetSwitch('Material'), true, 'Facet Material', 'Switches the Material facet on or off.', { scope: 'user' }),
  S('classify.facets.phase', 'boolean', facetSwitch('Phase'), true, 'Facet Phase', 'Switches the Phase facet on or off.', { scope: 'user' }),
  S('classify.facets.orientation', 'boolean', facetSwitch('Orientation'), true, 'Facet Orientation', 'Switches the Orientation facet on or off.', { scope: 'user' }),
  S('classify.facets.classRepair', 'boolean', facetSwitch('ClassRepair'), true, 'Facet Class repair', 'Switches the Class repair facet on or off.', { scope: 'user' }),
  S('classify.concrete.enabled', 'boolean', CONCRETE_SWITCH, true, 'Concrete rules', 'Switches the concrete rules on or off.', { scope: 'user', aliases: ['xray.classify.concrete.on.v1'] }),
];
