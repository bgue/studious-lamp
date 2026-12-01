// MCP resources: the doc files an agent needs to write scripts and criteria, and a live model summary from the viewer.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Bridge } from './bridge';
import type { McpResource } from './mcp';

/** `docsDir` is web/docs-features. */
export function createResources(bridge: Pick<Bridge, 'call'>, docsDir: string): McpResource[] {
  const doc = (uri: string, name: string, description: string, file: string): McpResource => ({
    uri, name, description, mimeType: 'text/markdown', read: () => readFileSync(join(docsDir, file), 'utf8'),
  });
  return [
    doc('xray://docs/script-grammar', 'xrayanim script grammar', 'The grammar of the animation script language for script_check and script_run.', 'animation-script-grammar.md'),
    doc('xray://docs/script-guide', 'xrayanim script guide', 'How to write scripts: examples and idioms.', 'animation-script-guide.md'),
    doc('xray://docs/query', 'Query criteria', 'The criteria language of the query tool (sets and queries).', 'sets-query.md'),
    {
      uri: 'xray://model/summary',
      name: 'Model summary',
      description: 'The loaded model set (live): models, element counts, storeys and classes. Same as the model_info tool.',
      mimeType: 'application/json',
      async read() {
        const o = await bridge.call('model_info', {});
        if (!o.ok) throw Object.assign(new Error(`${o.error.code}: ${o.error.message}`), { bridgeError: o.error });
        return JSON.stringify(o.result, null, 2);
      },
    },
  ];
}
