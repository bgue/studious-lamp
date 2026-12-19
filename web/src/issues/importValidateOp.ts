// Implementation of `issues.validateImport`: checks an import file without a model and without importing (the converter's test).
// Prints each problem with its JSON pointer, or its row and column for a CSV; fails when the file would be refused or an issue would be left out.
// The problems are the importer's own fixed phrases: no value of the file is printed.

import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import { ImportLimitError, formatOfName, parseIssueListAsync } from './importParse';
import { planProps } from './importProps';
import { linkOfRaw } from './importLinks';
import type { ImportError } from './fieldTypes';

type Params = { file: { $file: string }; keepPeople?: boolean };

export interface ValidateLine { row: number; where: string; problem: string }
const MAX_LINES = 60;
const noYield = (): Promise<void> => Promise.resolve();

/** The lines of the report, one per problem: `row 4, /issues/2/links/0/url: the link has a secret...`. */
export const lineOf = (l: ValidateLine): string => `row ${l.row}${l.where ? `, ${l.where}` : ''}: ${l.problem}`;

export const issuesValidateImport: OpImpl<Params> = {
  async execute(ctx: OpContext, p): Promise<OpOutcome> {
    let file: { name: string; bytes: Uint8Array };
    try { file = await ctx.io.read(p.file); } catch (e) {
      return { ok: false, error: { code: 'bad_params', message: `Could not read the file: ${e instanceof Error ? e.message : 'error'}` } };
    }
    let parsed;
    try { parsed = await parseIssueListAsync(formatOfName(file.name), new TextDecoder('utf-8').decode(file.bytes), undefined, noYield); } catch (e) {
      const message = e instanceof ImportLimitError ? e.message : 'The file could not be read as a CSV or JSON issue list.';
      return { ok: false, error: { code: 'bad_params', message: `${file.name} would be refused: ${message}` } };
    }
    const lines: ValidateLine[] = parsed.errors.map((e: ImportError) => ({ row: e.row, where: e.column ?? '', problem: e.problem }));
    // what only the planner reads: the typed cells and the link cells of a CSV (a JSON document was checked against the schema already)
    if (parsed.format === 'csv') {
      const source = 'source';
      for (const r of parsed.rows) {
        if (r.props?.length) {
          const pp = planProps(r.props, source, p.keepPeople === true, [], r.row);
          for (const e of pp.errors) lines.push({ row: e.row, where: e.column ? `column ${e.column}` : '', problem: e.problem });
        }
        for (const l of r.links ?? []) {
          const c = linkOfRaw(l);
          if ('problem' in c) lines.push({ row: r.row, where: `column ${l.at}`, problem: c.problem });
        }
      }
    }
    lines.sort((a, b) => a.row - b.row);
    const v = parsed.meta?.validation;
    const version = parsed.meta?.version ?? 1;
    const checked = parsed.meta?.declared ? `${parsed.meta.format}, ${v?.issues ?? parsed.rows.length} issues` : `${parsed.format === 'csv' ? 'CSV' : 'JSON without a declared format (not checked against a schema)'}, ${parsed.rows.length} rows`;
    if (!lines.length) {
      return { ok: true, value: { format: parsed.meta?.format ?? parsed.format, version, rows: parsed.rows.length, problems: [] }, summary: `${file.name}: ${checked}, no problems`, facts: { rows: parsed.rows.length, problems: 0 } };
    }
    const shown = lines.slice(0, MAX_LINES).map((l) => `  ${lineOf(l)}`);
    if (lines.length > MAX_LINES) shown.push(`  and ${lines.length - MAX_LINES} more`);
    const left = v ? ` ${v.invalid} issues would be left out.` : '';
    return { ok: false, error: { code: 'bad_params', message: `${file.name}: ${checked}, ${lines.length} problems.${left}\n${shown.join('\n')}` } };
  },
};
