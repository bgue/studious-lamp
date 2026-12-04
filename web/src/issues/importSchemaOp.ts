// Implementation of `issues.importSchema`: prints or writes the published issue import format (importSchema.ts).

import type { OpImpl, OpOutcome } from '../ops/types';
import { ISSUE_IMPORT_FORMAT, IMPORT_SCHEMA_FORMATS, importSchemaText } from './importSchema';
import type { ImportSchemaFormat } from './importSchema';

type Params = { format: ImportSchemaFormat; write: boolean };

export const issuesImportSchema: OpImpl<Params> = {
  async execute(ctx, p): Promise<OpOutcome> {
    if (!IMPORT_SCHEMA_FORMATS.includes(p.format)) return { ok: false, error: { code: 'bad_params', message: `format: one of ${IMPORT_SCHEMA_FORMATS.join(', ')}` } };
    const { text, name, mime } = importSchemaText(p.format);
    let written = false;
    if (p.write) {
      try { await ctx.io.write(name, text, mime); written = true; } catch { /* a surface without files (agent): the result holds the text */ }
    }
    return {
      ok: true,
      value: { format: p.format, schema: ISSUE_IMPORT_FORMAT, name, text, bytes: text.length, written },
      summary: `${ISSUE_IMPORT_FORMAT}: ${p.format}${written ? `, wrote ${name}` : ''}`,
      facts: { format: p.format, bytes: text.length, written },
    };
  },
};
