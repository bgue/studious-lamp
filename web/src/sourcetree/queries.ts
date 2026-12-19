// The criteria queries of the source tree: "Save as search set" of a node (docs-features/source-tree.md).

import { literal } from '../query';

/** `\`, `%` and `_` of a path are escaped, so a LIKE pattern matches the text exactly. */
export const likeEscape = (s: string): string => s.replace(/[\\%_]/g, (c) => `\\${c}`);

/**
 * The query of a node and everything below it: the node's own path, or the path and `/` as a prefix. The query reads `source.path`, so it needs
 * the tree loaded; it is the user's own text and is stored like any other query.
 */
export function pathQuery(path: string): string {
  return `(source.path = ${literal(path)} OR source.path LIKE ${literal(`${likeEscape(path)}/%`)})`;
}
