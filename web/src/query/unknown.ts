// What to say about the columns of a query that no element has. A name in the `source` namespace is special: it needs the source tree
// (docs-features/source-tree.md), and "no element has it" would only mislead while no tree is loaded.

import type { SceneModel } from '../types';
import { hasExtColumns } from './table';

export const SOURCE_PREFIX = 'source.';

/** Is this column name one of the source tree's (`source.key`, `"source.Fire Rating"`)? */
export const isSourceColumn = (name: string): boolean => name.toLowerCase().startsWith(SOURCE_PREFIX);

/** True when the query text reads a `source.*` column (a quick test before anything is compiled). */
export const mentionsSource = (query: string): boolean => /["'`\s(,]source\.|^source\./i.test(query);

export interface UnknownSplit {
  /** Unknown names that are not the source tree's: "No element has ...". */
  other: string[];
  /** One plain sentence about the unknown `source.*` names, or null when there are none. */
  source: string | null;
  /** The unknown names include `source.*` and no tree is loaded. */
  needsTree: boolean;
}

/** Split the unknown columns of a query into the usual ones and the source tree's, with the sentence for the second. */
export function splitUnknown(model: SceneModel | null | undefined, unknown: readonly string[]): UnknownSplit {
  const src = unknown.filter(isSourceColumn);
  const other = unknown.filter((u) => !isSourceColumn(u));
  if (src.length === 0) return { other, source: null, needsTree: false };
  const loaded = !!model && hasExtColumns(model, 'source');
  const names = src.map((u) => `"${u}"`).join(', ');
  const source = loaded
    ? `The source tree has no column ${names}. It reads as empty. Its columns are source.key, source.id, source.name, source.kind, source.path, source.file and source.<property>.`
    : `${names} needs the source tree: drop its .tree.json. Until then it reads as empty.`;
  return { other, source, needsTree: !loaded };
}
