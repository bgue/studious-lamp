// Shared by the headless golden test: the rules-only classification of FZK-Haus as a stable, sorted JSON shape.
// No secrets, no reviewer names, no timestamps.

import { buildInputs, classByRules, classifyInputs, defaultSchema, isBuildingContext, resolveRule, RULE_FINAL } from '../src/classify';
import type { SceneModel } from '../src/types';

export async function rulesOnlyGolden(model: SceneModel): Promise<unknown> {
  const schema = defaultSchema();
  const inputs = buildInputs(model, model.elements.map((e) => e.id));
  const { results, stats } = await classifyInputs(inputs, { schema });
  const byId = new Map(inputs.map((i) => [i.id, i]));
  const elements = results
    .map((r) => {
      const i = byId.get(r.id)!;
      const h = classByRules(i);
      const d = h ? resolveRule(h, schema, isBuildingContext(i)) : null;
      return {
        id: r.id,
        ifcClass: i.ifcClass,
        name: i.name,
        source: r.source,
        discipline: r.discipline.code,
        subDiscipline: r.subDiscipline?.code ?? null,
        masterformat: r.masterformat?.division ?? null,
        confidence: r.discipline.confidence,
        needsReview: r.needsReview,
        rule: d ? `${d.discipline}/${d.subDiscipline ?? ''}/${d.division ?? ''}/${d.confidence >= RULE_FINAL ? 'F' : 'W'}` : '-',
      };
    })
    .sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  return { schema: 'xray-classify-golden/1', model: 'fzk-haus', provider: 'rules', elements, bySource: stats.bySource, calls: stats.calls };
}
