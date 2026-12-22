// The published format of the issue import, `xray-issue-import/2`: a superset of version 1 (importSchema.ts) with typed `properties`,
// `links`, `source.recordUrl` and `source.complete`, and the anchors `upstreamId` and `space`. One table of fields from which the JSON
// Schema, the CSV template and the reference text are made. Pure: no DOM. `public/schemas/xray-issue-import-2.schema.json` and the field
// table of docs-features/issue-import.md (the part between the `fields2` markers) are generated from here
// (`UPDATE_ISSUE_IMPORT=1 npx vitest run tests/issue-import-schema-v2.test.ts`). Version 1 stays as it was.

import { ISSUE_FIELDS } from './importSchema';
import type { ImportFieldDoc } from './importSchema';
import { IMPORT_LIMITS, IMPORT_LIMITS_V2 } from './importLimits';
import { LINK_LIMITS, SECRET_PARAMS } from './importLinks';
import { SOURCE_LIMITS } from './importSources';

export const ISSUE_IMPORT_FORMAT_2 = 'xray-issue-import/2';
export const ISSUE_IMPORT_SCHEMA_ID_2 = 'urn:xray:schema:issue-import:2';
export const ISSUE_IMPORT_SCHEMA_FILE_2 = 'xray-issue-import-2.schema.json';

export const PROP_TYPES = ['text', 'number', 'boolean', 'date', 'url', 'person'] as const;
const str = { type: 'string' };

const PROPERTIES_SCHEMA = {
  type: 'array',
  maxItems: IMPORT_LIMITS_V2.propsPerIssue,
  items: {
    type: 'object',
    required: ['name', 'value'],
    properties: {
      name: { type: 'string', minLength: 1, maxLength: IMPORT_LIMITS_V2.nameChars, description: `The property name, up to ${IMPORT_LIMITS_V2.nameChars} characters (a dot or a quote in it becomes a space).` },
      set: { type: 'string', minLength: 1, maxLength: IMPORT_LIMITS_V2.nameChars, description: 'The set it belongs to. Default: source.name, so the properties of different systems never mix.' },
      value: { type: ['string', 'number', 'boolean', 'null'], maxLength: IMPORT_LIMITS_V2.valueChars, description: `Text (up to ${IMPORT_LIMITS_V2.valueChars.toLocaleString('en-US')} characters), a number or yes/no. null or "": the property is left out.` },
      type: { enum: [...PROP_TYPES], description: 'text, number, boolean, date (ISO 8601), url (shown as a link) or person. Default: from the JSON type of the value.' },
      unit: { type: 'string', maxLength: IMPORT_LIMITS_V2.unitChars, description: 'Shown after a number (1,200 EUR). Not converted.' },
      private: { type: 'boolean', description: 'true: kept in the viewer, never in the console, the ledger, labels or an exported file unless the user opts in.' },
    },
    additionalProperties: false,
  },
};

const LINKS_SCHEMA = {
  type: 'array',
  maxItems: IMPORT_LIMITS_V2.linksPerIssue,
  items: {
    type: 'object',
    properties: {
      url: { type: 'string', minLength: 1, maxLength: LINK_LIMITS.urlChars, description: `https:, http: or mailto:, up to ${LINK_LIMITS.urlChars.toLocaleString('en-US')} characters. No user name or password, no secret in the query (${SECRET_PARAMS.join(', ')}).` },
      issue: {
        type: 'object',
        required: ['source', 'externalId'],
        properties: { source: { type: 'string', minLength: 1 }, externalId: { type: ['string', 'integer'], minLength: 1 } },
        additionalProperties: false,
        description: 'Instead of url: another issue by its dedupe key. It may come from another file or a later import.',
      },
      label: { type: 'string', maxLength: LINK_LIMITS.labelChars, description: `Up to ${LINK_LIMITS.labelChars} characters. Default: the host and the last part of the path, or the target's title.` },
      kind: { type: 'string', maxLength: LINK_LIMITS.kindChars, description: 'record (the issue in its own system), document, photo, related or any other word. Default related for an issue link, else other.' },
    },
    additionalProperties: false,
  },
};

/** The fields of an issue in format 2: those of version 1 (every meaning kept), then the new ones. */
export const ISSUE_FIELDS_V2: readonly ImportFieldDoc[] = [
  ...ISSUE_FIELDS,
  { key: 'upstreamId', type: 'text or integer', schema: { type: ['string', 'integer'], minLength: 1 }, summary: 'The upstream id of the element (a Revit element id): matched to `source.key` of the source tree. Needs the tree loaded; without it the issue is unplaced and the reason says so. Anchor order: globalId, upstreamId, tag, space, x/y/z, lat/lon.', synonyms: [] },
  { key: 'space', type: 'text', schema: str, summary: 'A room: the IfcSpace whose name, number or long name is this text. The pin goes at the centre of the room, 1 m above its floor.', synonyms: [] },
  { key: 'source', type: 'text', schema: { type: 'string', minLength: 1, maxLength: SOURCE_LIMITS.nameChars }, summary: `The source of this issue: a \`name\` declared in \`source\` or \`sources\` (any letter case). It is the first half of the dedupe key, the default set of the properties and the owner of the record link. Default: \`source.name\`, or the only entry of \`sources\`. In CSV: a \`source\` column of a file with typed or link headers; an empty cell takes the source of the dialog or of the \`source\` parameter.`, synonyms: [] },
  { key: 'estimate', type: 'number or text', schema: { type: ['number', 'string'] }, summary: 'The work estimate of the issue: minutes (45) or an ISO 8601 duration ("PT45M"). Kept as the property Issue.Estimate; dispatch sheets with a walking order add it up. In CSV: a column issue.estimate.', synonyms: [] },
  { key: 'properties', type: 'list of objects', schema: PROPERTIES_SCHEMA, summary: `Typed properties: { "name", "value", "set", "type", "unit", "private" }. Up to ${IMPORT_LIMITS_V2.propsPerIssue} per issue. In CSV one column per property: Set.Name [number EUR, private].`, synonyms: [] },
  { key: 'links', type: 'list of objects', schema: LINKS_SCHEMA, summary: `Hyperlinks: { "url" or "issue", "label", "kind" }. Only https, http and mailto. Up to ${IMPORT_LIMITS_V2.linksPerIssue} per issue. In CSV: link, link.<Label> [kind], issue.<Label> (source:externalId).`, synonyms: [] },
];

export const CSV_TEMPLATE_COLUMNS_V2 = ['externalId', 'title', 'type', 'status', 'priority', 'description', 'due', 'level', 'tag', 'globalId', 'upstreamId', 'space', 'x', 'y', 'z', 'assignee', 'labels',
  'rfi.Question', 'rfi.Cost impact [number EUR]', 'rfi.Answered [date]', 'rfi.Raised by [person]', 'rfi.Internal note [private]', 'link.Drawing A-201 [document]', 'issue.Raised punch item'] as const;
const CSV_TEMPLATE_ROW_V2 = ['RFI-0042', 'Door D-12 fire rating', 'RFI', 'Open', 'High', 'Is EI 30 enough?', '2027-01-15', 'Level 01', '', '1qc5HjZvrCsga38tqxQ3VC', '', '', '', '', '', 'A. Person', 'door',
  'Is EI 30 enough for D-12?', '1200', '2027-01-10', 'A. Person', 'Ask the client first', 'https://docs.example.com/drawings/A-201.pdf', 'punch:P-0012'];
const csvCell = (s: string): string => (/[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
export const csvTemplate2 = (): string => `${CSV_TEMPLATE_COLUMNS_V2.map(csvCell).join(',')}\n${CSV_TEMPLATE_ROW_V2.map(csvCell).join(',')}\n`;

const EXAMPLE_ISSUES = [
  {
    externalId: 'RFI-0042', title: 'Door D-12 fire rating', type: 'RFI', status: 'Open', globalId: '1qc5HjZvrCsga38tqxQ3VC',
    properties: [
      { set: 'RFI', name: 'Question', value: 'Is EI 30 enough for D-12?' },
      { set: 'RFI', name: 'Cost impact', value: 1200, unit: 'EUR' },
      { set: 'RFI', name: 'Answered', value: '2027-01-10', type: 'date' },
      { set: 'RFI', name: 'Internal note', value: 'Ask the client first', private: true },
      { name: 'Spec section', value: '08 71 00' },
    ],
    links: [
      { url: 'https://docs.example.com/drawings/A-201.pdf', label: 'A-201', kind: 'document' },
      { issue: { source: 'punch', externalId: 'P-0012' }, label: 'Raised punch item', kind: 'related' },
    ],
  },
];

/** The JSON Schema (draft 2020-12) of format `xray-issue-import/2`. Deterministic. */
export function buildSchema2(): Record<string, unknown> {
  const issueProps: Record<string, unknown> = {};
  for (const f of ISSUE_FIELDS_V2) issueProps[f.key] = { ...f.schema, description: f.summary };
  const example = {
    $schema: ISSUE_IMPORT_SCHEMA_ID_2,
    format: ISSUE_IMPORT_FORMAT_2,
    source: { name: 'rfi', system: 'RFI log', exported: '2026-12-19T08:00:00Z', recordUrl: 'https://rfi.example.com/items/{externalId}', complete: true },
    issues: EXAMPLE_ISSUES,
  };
  return {
    $schema: 'https://json-schema.org/draft/2020-12/schema',
    $id: ISSUE_IMPORT_SCHEMA_ID_2,
    title: 'X-ray issue import, version 2',
    description: `A list of issues (punch, RFI, inspection, work order) with typed properties and hyperlinks for the Import issues dialog and the issues.import operator. A superset of version 1: every field of version 1 keeps its meaning. The document is an object with "format": "${ISSUE_IMPORT_FORMAT_2}" and a source name (\`source\`, or \`sources\` for several systems in one list). At most ${IMPORT_LIMITS.maxRows.toLocaleString('en-US')} issues and ${IMPORT_LIMITS.maxBytes / 1024 / 1024} MB. An issue with a key this schema does not name keeps its value as a property of the set "Field". Links are checked beyond this schema: only https, http and mailto, no user name or password, no secret in the query; check a file with issues.validateImport.`,
    $ref: '#/$defs/document',
    examples: [example],
    $defs: {
      document: {
        type: 'object',
        required: ['format', 'issues'],
        anyOf: [{ required: ['source'] }, { required: ['sources'] }],
        properties: {
          $schema: { type: 'string', description: 'The id of this schema; informative.' },
          format: { const: ISSUE_IMPORT_FORMAT_2, description: 'Declares the format. A document with this key is checked against this schema before it is imported.' },
          source: {
            type: 'object',
            required: ['name'],
            properties: {
              name: { type: 'string', minLength: 1, description: 'The source of the issues of the file that name none: the first half of the dedupe key, and the default set of properties.' },
              system: { type: 'string', description: 'The system that wrote the file; informative, shown in the import report.' },
              exported: { type: 'string', description: 'When the file was written, ISO 8601; informative.' },
              recordUrl: { type: 'string', maxLength: LINK_LIMITS.urlChars, description: 'A link template. Each issue gets a record link made from it, unless it has one. {externalId} and {<field>} of any core field are replaced, URL-encoded.' },
              complete: { type: 'boolean', description: 'true: the file lists every issue of the source. Issues of this source imported before and missing from the file are flagged not-in-source. Default false.' },
            },
            additionalProperties: true,
            description: 'Where the list comes from.',
          },
          sources: {
            type: 'array',
            maxItems: SOURCE_LIMITS.maxSources,
            items: {
              type: 'object',
              required: ['name'],
              properties: {
                name: { type: 'string', minLength: 1, maxLength: SOURCE_LIMITS.nameChars, description: `The name of this source, up to ${SOURCE_LIMITS.nameChars} characters, unique in the file (letter case does not count). An issue names it in its \`source\`.` },
                system: { type: 'string', description: 'The system this source is; informative, shown in the import report.' },
                exported: { type: 'string', description: 'When this source was exported, ISO 8601; informative.' },
                recordUrl: { type: 'string', maxLength: LINK_LIMITS.urlChars, description: 'The link template of the issues of this source (as source.recordUrl).' },
                complete: { type: 'boolean', description: 'true: the file lists every issue of this source. The issues of this source imported before and missing from the file are flagged not-in-source; other sources are not touched.' },
              },
              additionalProperties: true,
            },
            description: `Several sources in one file (RFI, punch, work order, inspection mixed). Up to ${SOURCE_LIMITS.maxSources}. Each issue names its source in \`source\`. Needed when the file has no \`source\`; with both, \`source\` is the default of an issue that names none. A file with several sources and no \`source\` needs a \`source\` on every issue.`,
          },
          frame: { enum: ['ifc', 'viewer'], description: 'Frame of x, y, z: IFC project coordinates (default) or the viewer frame.' },
          units: { enum: ['m', 'mm', 'ft'], description: 'Unit of x, y, z and elevation (default m).' },
          issues: { $ref: '#/$defs/issues' },
        },
        additionalProperties: true,
      },
      issues: { type: 'array', maxItems: IMPORT_LIMITS.maxRows, items: { $ref: '#/$defs/issue' }, description: 'The issues.' },
      issue: { type: 'object', required: ['title'], properties: issueProps, additionalProperties: true },
    },
  };
}

export function fieldTable2(): string {
  const rows = ISSUE_FIELDS_V2.map((f) => `| \`${f.key}\` | ${f.type} | ${f.summary} | ${f.synonyms.length ? f.synonyms.map((s) => `\`${s}\``).join(' ') : 'none'} |`);
  return ['| Field | Type | Meaning | Other header words accepted |', '| --- | --- | --- | --- |', ...rows].join('\n');
}

export function referenceMarkdown2(): string {
  return [
    `# Issue import format ${ISSUE_IMPORT_FORMAT_2}`,
    '',
    `A list of issues as JSON (an object with \`"format": "${ISSUE_IMPORT_FORMAT_2}"\` and \`source.name\`) or as CSV (header in row 1, \`,\` or \`;\`, UTF-8). Up to ${IMPORT_LIMITS.maxRows.toLocaleString('en-US')} rows and ${IMPORT_LIMITS.maxBytes / 1024 / 1024} MB. A superset of ${'xray-issue-import/1'}: a version 1 file is read as before.`,
    '',
    fieldTable2(),
    '',
    'Source: `name` (required; dedupe key and default set), `system`, `exported`, `recordUrl` (link template, `{externalId}`, `{source}`), `complete` (the file lists every issue of the source).',
    'Several sources in one file: `sources` lists them, each issue names its `source`; an issue that names none takes `source.name`. Each source has its own dedupe key, default set, record link and `complete`.',
    'CSV headers: `Set.Name` (text), `Set.Name [number EUR, date, yes/no, url, person, private]` (typed; words combine), `link`, `link.<Label> [kind]`, `issue.<Label>` (cell `source:externalId`).',
    'Links: https, http and mailto only; no user name or password; no query parameter named like a secret (token, access_token, key, apikey, sig, signature, password, auth, code). At most 50 per issue.',
    'Placing: GlobalId, upstreamId, tag, space, x, y, z, then lat and lon, else the issue stays unplaced.',
    'Check a file without a model: `xray run issues.validateImport --param file=rfi.json`.',
    '',
  ].join('\n');
}

export type ImportSchemaFormat2 = 'json-schema' | 'csv-template' | 'markdown';

/** The three texts of format 2 (`issues.importSchema --param version=2`). */
export function importSchemaText2(format: ImportSchemaFormat2): { text: string; name: string; mime: string } {
  if (format === 'csv-template') return { text: csvTemplate2(), name: 'xray-issue-import-template-2.csv', mime: 'text/csv;charset=utf-8' };
  if (format === 'markdown') return { text: referenceMarkdown2(), name: 'xray-issue-import-2.md', mime: 'text/markdown;charset=utf-8' };
  return { text: `${JSON.stringify(buildSchema2(), null, 2)}\n`, name: ISSUE_IMPORT_SCHEMA_FILE_2, mime: 'application/schema+json' };
}
