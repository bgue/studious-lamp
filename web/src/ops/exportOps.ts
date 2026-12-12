// Manifest of `view.exportBlender`: a look of the viewer as a Python script for Blender. It reads the model (and, in the viewer, the live view), so
// `xray run view.exportBlender` runs it on an IFC file with no viewer. The implementation is in `exportOpsImpl.ts`, loaded on the first run.

import type { AnyOp } from './types';

export const EXPORT_OPS: AnyOp[] = [
  {
    id: 'view.exportBlender', label: 'Export a style to Blender (Python script)', group: 'Export', version: 1, effect: 'export', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'Writes a self-contained Python script that sets up a Blender scene in a style of the viewer: the own colour and opacity of every element, materials, world, camera, render settings, section, edges, glow and the focus in front. '
      + 'Run it in Blender (blender file.blend --python style.py) or paste it in the Text Editor. In the viewer it opens a dialog; on the command line the camera is a 3/4 view of the model.',
    params: {
      type: 'object',
      properties: {
        preset: { type: 'string', maxLength: 120, default: 'current', description: 'Preset id, name or key number, or "current" for the view as it is now.' },
        engine: { type: 'string', enum: ['eevee', 'cycles'], default: 'eevee', description: 'The Blender render engine to set up.' },
        target: { type: 'string', enum: ['bonsai', 'gltf'], default: 'bonsai', description: 'bonsai: the IFC is open in Bonsai (IFC coordinates). gltf: the model was imported from the GLB of tools/ifc2glb.py.' },
        occluders: { type: 'string', enum: ['auto', 'exported', 'recompute'], default: 'auto', description: 'How the elements in the way of the focus are ghosted. auto: the opacities the viewer shows now (current view in the viewer), else Blender works them out. exported: the viewer\'s. recompute: Blender casts rays from the focus to its camera and applies the viewer\'s formula.' },
        camera: { type: 'boolean', default: true, description: 'Put the camera in the script.' },
        section: { type: 'boolean', default: true, description: 'Put the section box, section plane and the peel or behind cuts in the script.' },
        elements: { type: 'string', enum: ['ids', 'classes'], default: 'ids', description: 'ids: lists of GlobalIds (focus, context, hidden, tinted) as well as the classes. classes: by IFC class only.' },
        tints: { type: 'boolean', default: true, description: 'Per-element colours (with elements = ids).' },
        highlight: { type: 'boolean', default: true, description: 'Mix the viewer\'s selection highlight (orange, 35 %) into the selected elements, as the viewer draws them.' },
        groups: { description: 'Settings groups (JSON list or text): each has a name, a match (a rule such as `view.occluded = true`, a list of GlobalIds, a saved set or the selection) and the Blender settings its elements get (colour, opacity, desaturate, emission, roughness, metallic, wireframe, shadows, holdout, visibility, collection, pass index). The first group that matches an element takes it. Text form, one group per line: `Name: view.occluded = true -> opacity 0.2, desaturate 0.8`. Rule names have a namespace: view.focus, view.occluded, view.context, view.normal, view.hidden, view.selected, view.tinted, view.seeThrough, model.exterior, issue.anchored, ifc.class, ifc.storey, ifc.<Pset>.<Prop>, ifc.attr.<Name>; the old bare names (focus, ifcClass ...) are still read. Absent: the groups saved in the project (the built-in Focus, Occluders, Context and Hidden by default; plus See-through while that mode is on). An empty list: none.' },
        groupsFile: { type: 'object', format: 'file', description: 'A .json or text file with the groups, as above (on the command line: a path). Used when groups is not given.' },
        ifc: { type: 'boolean', default: false, description: 'Save the IFC the model was opened from with the script. In the viewer: one .zip with the .py and the .ifc (same base name); on the command line: both files under --out. The script header names the IFC and says to open it in Bonsai first. Needs a model that came from IFC.' },
        ifcContent: { type: 'string', enum: ['asOpened', 'withData', 'cleaned'], default: 'asOpened', description: 'With ifc: asOpened is the file as it was opened; withData is Save IFC (the classification facets, element ids, review state and cleanup marks of the viewer added; viewer only); cleaned is Save cleaned copy (without the elements model cleanup hid; viewer only).' },
        maxIds: { type: 'integer', minimum: 0, maximum: 20000, default: 500, description: 'The longest GlobalId list written; longer lists are cut and the script says so.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, files: { type: 'array' }, bytes: { type: 'integer' }, look: { type: 'string' }, notMapped: { type: 'array' } } },
    load: () => import('./exportOpsImpl').then((m) => m.viewExportBlender),
  },
  {
    id: 'film.picture', label: 'Save a still of the film (picture)', group: 'Export', version: 1, effect: 'export', needs: ['viewer'], undo: 'none',
    surfaces: ['script'], ledger: 'never', replay: 'note',
    description: 'The still of a script: `export picture(name = "pump-room")`. In a recording (the Record button, `xray film`) it is the composed frame at that moment of the film, without the HUD (timer, progress bar, captions) unless hud is true, saved next to the video as <name>.png (or .jpg), at the size of the film or at width and height. '
      + 'In live play the browser downloads a PNG of the view. The name is a file name: letters, digits, spaces, - and _.',
    params: {
      type: 'object',
      properties: {
        name: { type: 'string', maxLength: 80, default: 'picture', description: 'File name without the extension: letters, digits, spaces, - and _.' },
        hud: { type: 'boolean', default: false, description: 'Draw the HUD (timer, progress bar, captions, labels, legend) over the picture in a recording; off by default.' },
        width: { type: 'integer', minimum: 1, maximum: 16384, 'x-unit': 'px', description: 'Width in pixels; the size of the film (the window in live play) when absent.' },
        height: { type: 'integer', minimum: 1, maximum: 16384, 'x-unit': 'px', description: 'Height in pixels; the size of the film (the window in live play) when absent.' },
        scale: { type: 'number', minimum: 0.1, maximum: 8, description: 'Times the size of the film or the window, for a side that is not given.' },
        format: { type: 'string', enum: ['png', 'jpg'], description: 'The file format; png when absent. The same options as still.take.' },
        background: { type: 'string', format: 'colour', description: 'In live play: a colour that replaces the background of the view.' },
        transparent: { type: 'boolean', description: 'In live play: a png with no background behind the model.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, recorded: { type: 'boolean' } } },
    load: () => import('./exportOpsImpl').then((m) => m.filmPicture),
  },
] as AnyOp[];
