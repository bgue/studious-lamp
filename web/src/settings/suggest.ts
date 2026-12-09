// "Did you mean" for an unknown settings path: the settings of the same group first (compared by the last segment), else the whole tree.

import type { FieldRegistry } from '../registry/field';
import { nearest } from '../registry/nearest';

export function suggestPaths(reg: FieldRegistry, path: string, max = 3): string[] {
  const cut = path.lastIndexOf('.');
  const sibs = cut > 0 ? reg.list(path.slice(0, cut)).map((d) => d.path) : [];
  const last = (x: string): string => x.slice(x.lastIndexOf('.') + 1);
  const inGroup = sibs.length ? nearest(last(path), sibs.map(last), max).map((n) => sibs.find((x) => last(x) === n)!) : [];
  return inGroup.length ? inGroup : reg.suggest(path, max);
}
