// Adapter: the `identity` section. `identity.resolution` is the cell size of the element id in whole mm (1 to 1000, default 10).
// Reads and writes the existing setting (web/src/identity/settings.ts); its storage keys and behaviour are unchanged.

import { DEFAULT_RESOLUTION_MM, MAX_RESOLUTION_MM, MIN_RESOLUTION_MM, validResolution } from '../../identity/scheme';
import { identityResolution, setIdentityResolution } from '../../identity/settings';
import { type ConfigIssue, type ConfigSection, configRegistry, isPlainObject, unknownKeyIssues } from '../registry';

export interface IdentityConfig { resolution: number }

export const identitySection: ConfigSection<IdentityConfig> = {
  name: 'identity',
  version: 1,
  defaults: () => ({ resolution: DEFAULT_RESOLUTION_MM }),
  validate(value, path): ConfigIssue[] {
    if (!isPlainObject(value)) return [{ severity: 'error', path, message: 'must be a map' }];
    const issues = unknownKeyIssues(value, ['resolution'], path);
    if (!validResolution(value.resolution)) issues.push({ severity: 'error', path: `${path}.resolution`, message: `must be a whole number of millimetres from ${MIN_RESOLUTION_MM} to ${MAX_RESOLUTION_MM}` });
    return issues;
  },
  collect: () => ({ resolution: identityResolution() }),
  apply: (value) => { setIdentityResolution(value.resolution); },
  schema: {
    type: 'object',
    additionalProperties: false,
    properties: { resolution: { type: 'integer', minimum: MIN_RESOLUTION_MM, maximum: MAX_RESOLUTION_MM, default: DEFAULT_RESOLUTION_MM } },
  },
};

configRegistry.register(identitySection);
