// Read and write configuration text, JSON or YAML. Saving never writes a secret.

import { type SectionRegistry, isPlainObject } from './registry';
import { type GuardOptions, stripSecrets } from './secrets';
import { parseYaml } from './yaml';
import { stringifyYaml } from './yaml';

export type ConfigFormat = 'json' | 'yaml';

/** Pick a format from a file name; otherwise from the first character. */
export function detectFormat(text: string, name?: string): ConfigFormat {
  if (name && /\.json$/i.test(name)) return 'json';
  if (name && /\.ya?ml$/i.test(name)) return 'yaml';
  return /^\s*[{[]/.test(text) ? 'json' : 'yaml';
}

const reject = (v: unknown, path = ''): void => {
  if (Array.isArray(v)) v.forEach((x, i) => reject(x, `${path}[${i}]`));
  else if (isPlainObject(v)) for (const [k, x] of Object.entries(v)) {
    if (k === '__proto__') throw new Error(`key not allowed at ${path || '(root)'}`);
    reject(x, path ? `${path}.${k}` : k);
  }
};

/** Parse JSON or YAML text into plain data. Throws an Error with a plain message. */
export function parseConfigText(text: string, name?: string): unknown {
  const data = detectFormat(text, name) === 'json' ? JSON.parse(text) : parseYaml(text);
  reject(data);
  return data;
}

export interface StringifyOptions extends GuardOptions { format?: ConfigFormat; /** Its sections' secret-guard exemptions are added. */ registry?: SectionRegistry }

/** Text of a configuration, secrets removed. JSON is indented with 2 spaces and ends with a newline. */
export function stringifyConfig(config: unknown, opts: StringifyOptions = {}): string {
  const safe = stripSecrets(config, { allowPaths: [...(opts.registry?.secretAllowPaths() ?? []), ...(opts.allowPaths ?? [])] });
  return opts.format === 'yaml' ? stringifyYaml(safe) : JSON.stringify(safe, null, 2) + '\n';
}
