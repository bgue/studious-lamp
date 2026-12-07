// Manifests of the configuration and revision operators. The data ones run on the command line too: `config.save` writes the default
// configuration there, and `revision.compare` and `revision.report` compare the model with an earlier IFC file. The rest need the viewer.
// Data only: the implementations are in `reviewOpsImpl.ts` and `revision/opsImpl.ts`, loaded on the first run.

import { NO_PARAMS } from '../input/ops';
import { getConfigApi, getRevision } from './featureApis';
import type { AnyOp, OpContext, OpSchema } from './types';

const base = { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'mcp'], ledger: 'never', replay: 'note' } as const;
const impl = (k: string) => (): Promise<never> => import('./reviewOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const transient = (k: string) => (): Promise<never> => import('../revision/transient').then((m) => (m as unknown as Record<string, never>)[k]!);
const revision = (k: string) => (): Promise<never> => import('../revision/opsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);

const EARLIER: OpSchema = {
  type: 'object', format: 'file',
  description: 'The earlier model, an IFC file (.ifc or .ifczip). On the command line: --param earlier=path/to/earlier.ifc. In the viewer the picker opens when it is absent.',
};

/** In the viewer a walk must be open for the report; on the command line the two files are the input. */
const walking = (ctx: OpContext): string | null => (ctx.viewer && getRevision()?.controller.walking !== true ? 'Open a revision walk first: compare with an earlier model.' : null);

export const REVIEW_OPS: AnyOp[] = [
  {
    ...base, id: 'config.save', label: 'Configuration: save...', group: 'Settings', effect: 'export', needs: [], load: impl('configSave'), surfaces: ['palette', 'cli', 'mcp', 'script'],
    description: 'Saves the settings as a configuration file, JSON or YAML. In the viewer, without parameters, the save dialog opens; with parameters the file is a download. '
      + 'On the command line it writes the default configuration (no viewer settings are there), as xray-config.xray.yaml or .json under --out.',
    params: {
      type: 'object',
      properties: {
        format: { type: 'string', enum: ['yaml', 'json'], description: 'File format; yaml when absent. In the viewer the dialog opens when no parameter is given.' },
        inline: { type: 'boolean', description: 'As one file: every reference and parent is inlined.' },
        sections: { type: 'array', items: { type: 'string', maxLength: 40 }, maxItems: 20, description: 'Only these sections (identity, classify, review, fourd, cleanup, viewer); all when absent.' },
        name: { type: 'string', maxLength: 120, 'x-private': true, description: 'Name written in the meta block of the file.' },
        description: { type: 'string', maxLength: 500, 'x-private': true, description: 'Description written in the meta block of the file.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, format: { type: 'string' }, sections: { type: 'array' }, bytes: { type: 'integer' } } },
  },
  {
    ...base, id: 'config.load', label: 'Configuration: load...', group: 'Settings', effect: 'destructive', needs: ['viewer'], ledger: 'run', load: impl('configLoad'),
    description: 'Load a configuration file, several files or a folder, and apply it. Without a file the picker opens (several files at once). Replaces the settings the file holds; the undo stack does not bring them back.',
    params: { type: 'object', properties: { file: { type: 'object', format: 'file', description: 'One configuration file (.json, .yaml). The picker opens when absent.' } }, additionalProperties: false },
    result: { type: 'object', properties: { applied: { type: 'array' }, skipped: { type: 'integer' }, issues: { type: 'integer' } } },
  },
  {
    ...base, id: 'config.restore', label: 'Configuration: restore the last loaded', group: 'Settings', effect: 'destructive', needs: ['viewer'], ledger: 'run', load: impl('configRestore'),
    description: 'Load again the configuration last loaded in this browser',
    poll: () => (typeof window !== 'undefined' && !getConfigApi()?.canRestore() ? 'No configuration was loaded in this browser yet.' : null),
    result: { type: 'object', properties: { applied: { type: 'array' }, skipped: { type: 'integer' }, issues: { type: 'integer' } } },
  },
  {
    ...base, id: 'revision.compare', label: 'Revision: compare with an earlier model…', group: 'Tools', effect: 'write', needs: ['model'], ledger: 'run', load: revision('revisionCompare'), surfaces: ['palette', 'cli', 'mcp'],
    description: 'Compares this model with an earlier one. In the viewer, without a file, the banner asks for a stored earlier model or an IFC file and opens the review walk. '
      + 'On the command line it compares by GlobalId with the earlier IFC file and returns the counts and the changed elements: new, deleted, changed (class, type, name, storey, material, properties, systems). '
      + 'The command line does not compare the geometry, so a moved or reshaped element is not seen, and an element whose GlobalId changed counts as deleted and new.',
    params: { type: 'object', properties: { earlier: EARLIER }, additionalProperties: false },
    result: { type: 'object', properties: { base: { type: 'object' }, head: { type: 'object' }, counts: { type: 'object' }, flags: { type: 'object' }, entries: { type: 'array' }, truncated: { type: 'boolean' } } },
  },
  {
    ...base, id: 'revision.diff', label: 'Revision: what changed since an earlier model', group: 'Tools', effect: 'read', needs: ['model'], load: transient('revisionDiff'), surfaces: ['script', 'cli', 'mcp'],
    description: 'Compares this model with an earlier IFC file and returns what changed: new, deleted and changed elements with the kinds of change, in memory only. '
      + 'Nothing is stored: no snapshot, no review session, nothing in the ledger, and the screen stays as it is. In the viewer the geometry is compared too (a moved or reshaped element is seen); '
      + 'on the command line only GlobalIds and attributes are. revision.compare is the one that opens the review walk.',
    params: { type: 'object', properties: { earlier: EARLIER }, additionalProperties: false },
    result: { type: 'object', properties: { base: { type: 'object' }, head: { type: 'object' }, counts: { type: 'object' }, flags: { type: 'object' }, geometryCompared: { type: 'boolean' }, entries: { type: 'array' }, truncated: { type: 'boolean' } } },
  },
  {
    ...base, id: 'revision.report', label: 'Revision: export the report', group: 'Tools', effect: 'export', needs: ['model'], load: revision('revisionReport'), surfaces: ['palette', 'cli', 'mcp', 'script'],
    description: 'Save the revision report (a CSV and a summary) for the open walk. On the command line, with the earlier IFC file, it writes the report of the comparison of revision.compare, with every change undecided.',
    params: { type: 'object', properties: { earlier: { ...EARLIER, description: 'The earlier model, an IFC file. Required on the command line; the viewer reports on its open walk.' } }, additionalProperties: false },
    poll: walking,
    result: { type: 'object', properties: { csv: { type: 'string' }, summary: { type: 'string' }, changes: { type: 'integer' } } },
  },
] as AnyOp[];
