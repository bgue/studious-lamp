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
