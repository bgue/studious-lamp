// Manifests of `model.open`, `model.add` and `model.remove`: change which files the open model is made of. Code in `modelOpsImpl.ts`, loaded on the first run.
// In the viewer the file is fetched from a URL, or from a path relative to the page (the same origin), and goes through the loader of the Open file
// button and the drop (src/plugins/fileLoader.ts). A file of another origin is read only when the person confirms. Over MCP a URL only: an agent
// never reads a local path. On the command line and in a headless task the file is a path, read through the same file port as every other operator.

import type { AnyOp, OpSchema } from './types';
import { params } from './opKit';

const load = (k: string) => (): Promise<never> => import('./modelOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base: Pick<AnyOp, 'version' | 'group' | 'effect' | 'undo' | 'ledger' | 'replay' | 'surfaces'> = { version: 1, group: 'Model', effect: 'write', undo: 'none', ledger: 'never', replay: 'note', surfaces: ['palette', 'cli', 'mcp'] };

const PATH: OpSchema = { type: 'string', maxLength: 1000, description: 'The file: a path relative to the page in the viewer, a file path on the command line. Not over MCP: give a url.' };
const URL_PARAM: OpSchema = { type: 'string', maxLength: 2000, description: 'The address of the file, http or https. A file of another site is read only after the person confirms.' };
const RESULT: OpSchema = { type: 'object', properties: { files: { type: 'array', items: { type: 'string' } }, elements: { type: 'integer' }, name: { type: 'string' } } };

export const MODEL_OPS: AnyOp[] = [
  {
    ...base, id: 'model.open', label: 'Model: open a file', needs: [], load: load('modelOpen'),
    description: 'Opens an IFC (.ifc, .ifczip) or glb file as the model, in place of the open one. Give a path or a url, not both.',
    params: params({ path: PATH, url: URL_PARAM }),
    result: RESULT,
  },
  {
    ...base, id: 'model.add', label: 'Model: add a file', needs: ['model'], load: load('modelAdd'),
    description: 'Adds an IFC file to the open model, so that the files are one model. Selection, hides, views and sets stay.',
    params: params({ path: PATH, url: URL_PARAM }),
    result: RESULT,
  },
  {
    ...base, id: 'model.remove', label: 'Model: remove a file', needs: ['model'], load: load('modelRemove'),
    description: 'Takes one file out of the open model. The last file cannot be removed: open another model instead.',
    params: params({ name: { type: 'string', maxLength: 300, description: 'The file name as the Models list shows it.' } }, ['name']),
    result: RESULT,
  },
];
