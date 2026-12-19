// Limits of the issue import (design 4.1). Own file so the schema and the parser can both read them.

export const IMPORT_LIMITS = {
  maxBytes: 10 * 1024 * 1024,
  maxRows: 20_000,
  maxColumns: 200,
  /** Characters kept of a description cell. */
  descriptionChars: 2000,
  /** Characters kept of every other cell. */
  cellChars: 200,
  /** Rows built per slice before the async parse yields. */
  slice: 2000,
} as const;

/** Format 2 (docs/design/issue-import-v2.md). */
export const IMPORT_LIMITS_V2 = {
  /** A CSV with typed property and link columns may have this many columns. */
  maxColumns: 1000,
  propsPerIssue: 500,
  linksPerIssue: 50,
  /** Characters of a property value (text). */
  valueChars: 2000,
  nameChars: 80,
  unitChars: 20,
} as const;
