// The subtypes of an IFC class (IFC2X3, IFC4 and IFC4X3 together), from the table that tools/gen-ifc-subtypes.mjs writes. Pure.
// `class IfcWall` in a script means IfcWall and its subtypes (IfcWallStandardCase, IfcWallElementedCase); `class IfcBuildingElement`
// means every building element. Names compare without case and come back as IFC spells them.

import { IFC_PRODUCT_PARENTS } from './ifcSubtypes.gen';

let children: Map<string, string[]> | null = null;
let spelled: Map<string, string> | null = null;

function load(): void {
  children = new Map();
  spelled = new Map();
  for (const entry of IFC_PRODUCT_PARENTS.split(',')) {
    const [c, ps] = entry.split('>') as [string, string];
    spelled.set(c.toLowerCase(), c);
    for (const p of ps.split('|')) {
      spelled.set(p.toLowerCase(), p);
      const l = children.get(p.toLowerCase()) ?? [];
      l.push(c);
      children.set(p.toLowerCase(), l);
    }
  }
}

/** Every subtype of the class, nearest first, without the class itself; empty for a class with none or one IFC does not know. */
export function ifcSubtypes(name: string): string[] {
  if (!children) load();
  const out: string[] = [];
  const seen = new Set<string>([name.toLowerCase()]);
  const queue = [name.toLowerCase()];
  while (queue.length) {
    for (const c of children!.get(queue.shift()!) ?? []) {
      if (seen.has(c.toLowerCase())) continue;
      seen.add(c.toLowerCase());
      out.push(c);
      queue.push(c.toLowerCase());
    }
  }
  return out;
}

/** The class with its subtypes, each once, in the order given (for `class IfcWall, IfcSlab`). */
export function withSubtypes(names: readonly string[]): string[] {
  const out: string[] = [];
  const seen = new Set<string>();
  for (const n of names) for (const c of [n, ...ifcSubtypes(n)]) if (!seen.has(c.toLowerCase())) { seen.add(c.toLowerCase()); out.push(c); }
  return out;
}
