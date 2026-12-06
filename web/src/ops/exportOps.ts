// Manifest of `view.exportBlender`: a look of the viewer as a Python script for Blender. It reads the model (and, in the viewer, the live view), so
// `xray run view.exportBlender` runs it on an IFC file with no viewer. The implementation is in `exportOpsImpl.ts`, loaded on the first run.

import type { AnyOp } from './types';

export const EXPORT_OPS: AnyOp[] = [
  {
    id: 'view.exportBlender', label: 'Export a style to Blender (Python script)', group: 'Export', version: 1, effect: 'export', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'Writes a self-contained Python script that sets up a Blender scene in a style of the viewer: materials, world, camera, render settings, section, edges and glow. '
      + 'Run it in Blender (blender file.blend --python style.py) or paste it in the Text Editor. In the viewer it opens a dialog; on the command line the camera is a 3/4 view of the model.',
    params: {
      type: 'object',
      properties: {
        preset: { type: 'string', maxLength: 120, default: 'current', description: 'Preset id, name or key number, or "current" for the view as it is now.' },
        engine: { type: 'string', enum: ['eevee', 'cycles'], default: 'eevee', description: 'The Blender render engine to set up.' },
        target: { type: 'string', enum: ['bonsai', 'gltf'], default: 'bonsai', description: 'bonsai: the IFC is open in Bonsai (IFC coordinates). gltf: the model was imported from the GLB of tools/ifc2glb.py.' },
        camera: { type: 'boolean', default: true, description: 'Put the camera in the script.' },
        section: { type: 'boolean', default: true, description: 'Put the section box, section plane and the peel or behind cuts in the script.' },
        elements: { type: 'string', enum: ['ids', 'classes'], default: 'ids', description: 'ids: lists of GlobalIds (focus, context, hidden, tinted) as well as the classes. classes: by IFC class only.' },
        tints: { type: 'boolean', default: true, description: 'Per-element colours (with elements = ids).' },
        maxIds: { type: 'integer', minimum: 0, maximum: 20000, default: 500, description: 'The longest GlobalId list written; longer lists are cut and the script says so.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, bytes: { type: 'integer' }, look: { type: 'string' }, notMapped: { type: 'array' } } },
    load: () => import('./exportOpsImpl').then((m) => m.viewExportBlender),
  },
] as AnyOp[];
