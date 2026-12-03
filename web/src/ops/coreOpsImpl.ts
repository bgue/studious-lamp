import type { OpImpl } from './types';

/** The classes listed in `value`; the rest is counted in `otherClasses`. */
const TOP_CLASSES = 40;

export const modelInfo: OpImpl = {
  execute(ctx) {
    const m = ctx.model!;
    const els = m.scene.elements;
    const counts = new Map<string, number>();
    for (const e of els) counts.set(e.ifcClass, (counts.get(e.ifcClass) ?? 0) + 1);
    const sorted = [...counts].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
    const classes: Record<string, number> = {};
    for (const [c, n] of sorted.slice(0, TOP_CLASSES)) classes[c] = n;
    const storeys = m.scene.storeys.map((s) => ({ name: s.name, elevation: s.elevation }));
    return {
      ok: true,
      value: { modelSetId: m.modelSetId, files: m.files.map((f) => ({ name: f.name, sha256: f.sha256 })), elements: els.length, storeys, classes, otherClasses: Math.max(0, counts.size - TOP_CLASSES) },
      summary: `${els.length} elements, ${counts.size} classes, ${storeys.length} storeys in ${m.files.length} file${m.files.length === 1 ? '' : 's'}`,
      facts: { elements: els.length, classes: counts.size, storeys: storeys.length, files: m.files.length },
    };
  },
};
