// Implementation of `issues.importSchema`: prints or writes the published issue import format (importSchema.ts, version 2: importSchema2.ts).

import type { OpImpl, OpOutcome } from '../ops/types';
import { ISSUE_IMPORT_FORMAT, IMPORT_SCHEMA_FORMATS, importSchemaText } from './importSchema';
import type { ImportSchemaFormat } from './importSchema';
import { ISSUE_IMPORT_FORMAT_2, importSchemaText2 } from './importSchema2';

type Params = { format: ImportSchemaFormat; write: boolean; version?: number };

export const issuesImportSchema: OpImpl<Params> = {
  async execute(ctx, p): Promise<OpOutcome> {
    if (!IMPORT_SCHEMA_FORMATS.includes(p.format)) return { ok: false, error: { code: 'bad_params', message: `format: one of ${IMPORT_SCHEMA_FORMATS.join(', ')}` } };
    const version = p.version ?? 1;
    if (version !== 1 && version !== 2) return { ok: false, error: { code: 'bad_params', message: 'version: 1 or 2' } };
    const { text, name, mime } = version === 2 ? importSchemaText2(p.format) : importSchemaText(p.format);
    const schema = version === 2 ? ISSUE_IMPORT_FORMAT_2 : ISSUE_IMPORT_FORMAT;
    let written = false;
    if (p.write) {
      try { await ctx.io.write(name, text, mime); written = true; } catch { /* a surface without files (agent): the result holds the text */ }
    }
    return {
      ok: true,
      value: { format: p.format, schema, name, text, bytes: text.length, written },
      summary: `${schema}: ${p.format}${written ? `, wrote ${name}` : ''}`,
      facts: { format: p.format, bytes: text.length, written },
    };
  },
};
