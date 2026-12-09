// What a film may change. The params document keys that are lists of the user's data or whole tables, not settings to animate:
// the script compiler (plugins/animScript.ts flattenPaths) skips them, and so does the settings registry when it decides `film`.

export const SKIP_KEYS: ReadonlySet<string> = new Set(['schema', 'exportedAt', 'model', 'viewer', 'classStyles', 'materialAliases', 'selectionSets', 'overrides', 'camera', 'keymap', 'views', 'tiers', 'classification']);
