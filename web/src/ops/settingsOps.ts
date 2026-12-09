// Manifests of the settings operators: read, list, describe, set, reset, export and import, by the canonical paths of src/settings. They need the
// viewer (the values live in it). Data only: the implementations are in `settingsOpsImpl.ts`, loaded on the first run. The read ones can be
// used in a script (`run settings.get(path = "view.xray.alphaMax")`); a write cannot carry `script` yet.

import type { AnyOp, OpSchema } from './types';

const base = { version: 1, undo: 'none', needs: ['viewer'], group: 'Settings', ledger: 'never', replay: 'note' } as const;
const impl = (k: string) => (): Promise<never> => import('./settingsOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const PATH: OpSchema = { type: 'string', maxLength: 120, description: 'The setting path, such as view.sightlines.alphaMax. An old name of it works too.' };
const PERSIST: OpSchema = { type: 'boolean', default: true, description: 'Keep the value in this browser where the setting is stored there. Off: only for this session where that is possible.' };

export const SETTINGS_OPS: AnyOp[] = [
  {
    ...base, id: 'settings.get', label: 'Settings: read one', effect: 'read', surfaces: ['palette', 'cli', 'mcp', 'script'], load: impl('settingsGet'),
    description: 'The current value of one setting, by its canonical path (or an old name of it).',
    params: { type: 'object', properties: { path: PATH }, required: ['path'], additionalProperties: false },
    result: { type: 'object', properties: { path: { type: 'string' }, value: {} } },
  },
  {
    ...base, id: 'settings.list', label: 'Settings: list', effect: 'read', surfaces: ['palette', 'cli', 'mcp', 'script'], load: impl('settingsList'),
    description: 'The settings under a path prefix (all when absent) with their current value, default and type.',
    params: { type: 'object', properties: { prefix: { type: 'string', maxLength: 120, description: 'A group such as view.sightlines. All settings when absent.' }, changed: { type: 'boolean', default: false, description: 'Only the settings that differ from their default.' } }, additionalProperties: false },
    result: { type: 'object', properties: { count: { type: 'integer' }, settings: { type: 'array' } } },
  },
  {
    ...base, id: 'settings.describe', label: 'Settings: describe one', effect: 'read', surfaces: ['palette', 'cli', 'mcp', 'script'], load: impl('settingsDescribe'),
    description: 'What a setting is: its type and range, default, help, scope, old names and current value.',
    params: { type: 'object', properties: { path: PATH }, required: ['path'], additionalProperties: false },
    result: { type: 'object', properties: { path: { type: 'string' }, type: { type: 'string' }, default: {}, current: {}, help: { type: 'string' }, scope: { type: 'string' }, film: { type: 'boolean' }, aliases: { type: 'array' } } },
  },
  {
    ...base, id: 'settings.set', label: 'Settings: set one', effect: 'write', surfaces: ['palette', 'cli', 'mcp'], load: impl('settingsSet'),
    description: 'Changes one setting. The viewer updates as if you had used the control. A wrong path says which paths are close.',
    params: { type: 'object', properties: { path: PATH, value: { description: 'The new value: a number, yes or no, text, a list or a map, as the setting asks.' }, persist: PERSIST }, required: ['path', 'value'], additionalProperties: false },
    result: { type: 'object', properties: { path: { type: 'string' }, value: {}, note: { type: 'string' } } },
  },
  {
    ...base, id: 'settings.reset', label: 'Settings: reset to default', effect: 'write', surfaces: ['palette', 'cli', 'mcp'], load: impl('settingsReset'),
    description: 'Puts one setting, or every setting under a prefix, back to its default.',
    params: { type: 'object', properties: { path: { ...PATH, description: 'A setting path, or a group such as view.sightlines.' }, persist: PERSIST }, required: ['path'], additionalProperties: false },
    result: { type: 'object', properties: { reset: { type: 'array' }, errors: { type: 'array' } } },
  },
  {
    ...base, id: 'settings.export', label: 'Settings: export a file', effect: 'export', surfaces: ['palette', 'cli', 'mcp'], load: impl('settingsExport'),
    description: 'Writes xray-settings.json: the settings that differ from their defaults, by canonical path. It holds no key, token or secret.',
    params: { type: 'object', properties: { prefix: { type: 'string', maxLength: 120, description: 'Only the settings under this group. All when absent.' } }, additionalProperties: false },
    result: { type: 'object', properties: { file: { type: 'string' }, count: { type: 'integer' }, settings: { type: 'object' } } },
  },
  {
    ...base, id: 'settings.import', label: 'Settings: import a file', effect: 'write', surfaces: ['palette', 'cli', 'mcp'], load: impl('settingsImport'),
    description: 'Applies an xray-settings/1 document: a file, or the document itself. Each setting that cannot be applied is listed; the rest apply.',
    params: {
      type: 'object',
      properties: {
        file: { type: 'object', format: 'file', description: 'An xray-settings.json file.' },
        document: { type: 'object', description: 'The document itself: { schema: "xray-settings/1", settings: { path: value } }.' },
        persist: PERSIST,
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { applied: { type: 'array' }, errors: { type: 'array' } } },
  },
] as unknown as AnyOp[];
