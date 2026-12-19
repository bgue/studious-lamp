// Shared by the source tree tests: a SceneModel made from the products of an IFC file (class, name, GlobalId, Tag, storey) and the Revit-shaped
// tree the generator (tools/xray/treegen.mjs) makes from them. No web-ifc: the elements carry `Attr.Tag` in their record, as the viewer's reader writes it.
import { readFileSync } from 'node:fs';
import { makeTreeFromIfc, readIfcProducts } from '../tools/xray/treegen.mjs';
import type { Product, TreeGenOptions } from '../tools/xray/treegen.mjs';
import { readTreeJson } from '../src/sourcetree/read';
import type { SourceTree } from '../src/sourcetree/types';
import type { ElementRecord, SceneModel } from '../src/types';
import { modelIfc } from './ifcsave-helpers';

export function modelOfProducts(products: readonly Product[], file = 'model.ifc'): SceneModel {
  const storeys: string[] = [];
  const elements: ElementRecord[] = products.map((p, id) => {
    let s = storeys.indexOf(p.storey);
    if (s < 0) s = storeys.push(p.storey) - 1;
    return {
      id, globalId: p.globalId, ifcClass: p.ifcClass.replace(/^IFC/, 'Ifc').replace(/^Ifc([A-Z])([A-Z]*)$/, (_m, a: string, b: string) => `Ifc${a}${b.toLowerCase()}`),
      ...(p.name ? { name: p.name } : {}), storey: s, color: [1, 1, 1, 1], bounds: [0, 0, 0, 1, 1, 1], file,
      ...(p.tag ? { props: { 'Attr.Tag': p.tag } } : {}),
    } as ElementRecord;
  });
  return {
    schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0],
    storeys: storeys.map((name, id) => ({ id, name, elevation: id })), elements,
    relations: { voids: [], fills: [], hosts: [], parts: [], ports: [], systems: [] },
    byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  } as SceneModel;
}

export const fzkText = (): string => readFileSync(modelIfc('AC20-FZK-Haus.ifc'), 'utf8');
export const fzkProducts = (): Product[] => readIfcProducts(fzkText());

export function treeOf(json: unknown, file = 'x.tree.json'): SourceTree {
  const r = readTreeJson(json, file);
  if (!r.ok) throw new Error(r.error);
  return r.tree;
}

/** The model and the tree of the FZK-Haus. */
export function fzk(o: TreeGenOptions = {}): { model: SceneModel; tree: SourceTree; products: Product[]; json: ReturnType<typeof makeTreeFromIfc>['tree'] } {
  const text = fzkText();
  const products = readIfcProducts(text);
  const model = modelOfProducts(products, 'AC20-FZK-Haus.ifc');
  const made = makeTreeFromIfc(text, { file: 'FZK.rvt', ifcFile: 'AC20-FZK-Haus.ifc', ...o });
  return { model, tree: treeOf(made.tree, 'fzk.tree.json'), products, json: made.tree };
}
