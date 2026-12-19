// Make a Revit-shaped `*.tree.json` (xray-tree/1) from an IFC file, for tests and for trying the source tree without Revit.
// Shape: file > level (the storey) > category (the class) > family (the name before the first ":") > type (the next part) > instance, with
// key = the IFC Tag of the element. Containers have no key. Options drop a share of the instances and add instances that match nothing.
// Needs no web-ifc: a small STEP reader (class, GlobalId, Name, Tag and the storey of every contained element).
//
//   node tools/xray/treegen.mjs model.ifc out.tree.json [--file Clinic.rvt] [--drop 0.1] [--extra 5] [--seed 1] [--no-link] [--props]

import { readFileSync, writeFileSync } from 'node:fs';
import { basename } from 'node:path';

/** Top-level arguments of a STEP entity: strings are decoded of their quotes, references stay `#12`, lists become arrays. */
function parseArgs(s) {
  let i = 0;
  const value = () => {
    while (s[i] === ' ') i++;
    const c = s[i];
    if (c === "'") {
      let out = '';
      i++;
      while (i < s.length) {
        if (s[i] === "'" && s[i + 1] === "'") { out += "'"; i += 2; } else if (s[i] === "'") { i++; break; } else out += s[i++];
      }
      return out;
    }
    if (c === '(') {
      i++;
      const list = [];
      for (;;) {
        while (s[i] === ' ') i++;
        if (s[i] === ')') { i++; break; }
        list.push(value());
        while (s[i] === ' ') i++;
        if (s[i] === ',') i++;
      }
      return list;
    }
    let j = i;
    let depth = 0;
    while (j < s.length && (depth > 0 || (s[j] !== ',' && s[j] !== ')'))) {
      if (s[j] === '(') depth++;
      if (s[j] === ')') depth--;
      j++;
    }
    const t = s.slice(i, j).trim();
    i = j;
    // a typed value `IFCLABEL('x')` keeps its text
    const m = /^[A-Z0-9]+\((.*)\)$/s.exec(t);
    return m ? m[1] : t;
  };
  const out = [];
  while (i < s.length) {
    out.push(value());
    while (s[i] === ' ') i++;
    if (s[i] === ',') i++;
    else break;
  }
  return out;
}

/** The products of an IFC text: [{ globalId, ifcClass, name, tag, storey }] for every element contained in a storey (or building). */
export function readIfcProducts(text) {
  const ents = new Map();
  const re = /#(\d+)\s*=\s*(IFC[A-Z0-9]+)\s*\(([\s\S]*?)\)\s*;/g;
  let m;
  const rels = [];
  const aggs = [];
  while ((m = re.exec(text))) {
    const cls = m[2];
    if (cls === 'IFCRELCONTAINEDINSPATIALSTRUCTURE') rels.push(m[3]);
    else if (cls === 'IFCRELAGGREGATES') aggs.push(m[3]);
    else if (cls === 'IFCBUILDINGSTOREY' || cls === 'IFCBUILDING' || cls === 'IFCSITE') ents.set(Number(m[1]), { cls, args: m[3] });
    else if (/^IFC(WALL|DOOR|WINDOW|SLAB|COLUMN|BEAM|ROOF|STAIR|RAILING|COVERING|FURNISH|MEMBER|PLATE|FLOW|DISTRIBUTION|BUILDINGELEMENT|OPENING|FOOTING|CURTAIN|SPACE|TRANSPORT|ENERGY|FASTENER|PILE|RAMP|CHIMNEY|SANITARY|LIGHT|ELECTRIC|CABLE|AIR|PIPE|DUCT|VALVE|PUMP|TANK|FAN|BOILER|CHILLER|SENSOR|ACTUATOR|CONTROLLER|ALARM|FIRE|PROXY|GEOGRAPHIC|CIVIL|REINFORCING|TENDON|MECHANICAL|DISCRETE)/.test(cls)) {
      ents.set(Number(m[1]), { cls, args: m[3] });
    }
  }
  const out = [];
  for (const r of rels) {
    const a = parseArgs(r);
    const els = a[4];
    const struct = ents.get(Number(String(a[5]).slice(1)));
    if (!Array.isArray(els) || !struct) continue;
    const storey = parseArgs(struct.args)[2] || '';
    for (const ref of els) {
      const e = ents.get(Number(String(ref).slice(1)));
      if (!e) continue;
      const x = parseArgs(e.args);
      out.push({
        expressId: Number(String(ref).slice(1)), globalId: x[0], ifcClass: e.cls, name: typeof x[2] === 'string' && x[2] !== '$' ? x[2] : '',
        tag: typeof x[7] === 'string' && x[7] !== '$' ? x[7] : '', storey: storey === '$' ? '' : storey,
      });
    }
  }
  // the parts of a product (curtain wall plates and members, railing parts, stair flights) are aggregated, not contained: they follow
  // their owner, with `parent` = the owner's GlobalId, as the Revit exporter nests panels and mullions under their wall
  const byExpress = new Map(out.map((p) => [p.expressId, p]));
  const parsedAggs = aggs.map((a) => parseArgs(a)).filter((a) => Array.isArray(a[5]));
  for (let added = true; added;) {
    added = false;
    for (const a of parsedAggs) {
      const owner = byExpress.get(Number(String(a[4]).slice(1)));
      if (!owner) continue;
      for (const ref of a[5]) {
        const id = Number(String(ref).slice(1));
        const e = ents.get(id);
        if (!e || byExpress.has(id) || /^IFC(SITE|BUILDING|BUILDINGSTOREY|SPACE)$/.test(e.cls)) continue;
        const x = parseArgs(e.args);
        const part = {
          expressId: id, globalId: x[0], ifcClass: e.cls, name: typeof x[2] === 'string' && x[2] !== '$' ? x[2] : '',
          tag: typeof x[7] === 'string' && x[7] !== '$' ? x[7] : '', storey: owner.storey, parent: owner.globalId,
        };
        out.push(part);
        byExpress.set(id, part);
        added = true;
      }
    }
  }
  return out;
}

/** mulberry32 */
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const CATEGORY = { IFCWALL: 'Walls', IFCWALLSTANDARDCASE: 'Walls', IFCDOOR: 'Doors', IFCWINDOW: 'Windows', IFCSLAB: 'Floors', IFCCOLUMN: 'Columns', IFCBEAM: 'Structural Framing', IFCROOF: 'Roofs', IFCSTAIR: 'Stairs', IFCRAILING: 'Railings', IFCCOVERING: 'Ceilings', IFCFURNISHINGELEMENT: 'Furniture', IFCMEMBER: 'Structural Framing' };
const categoryOf = (cls) => CATEGORY[cls] ?? cls.replace(/^IFC/, '').toLowerCase().replace(/^./, (c) => c.toUpperCase()) + 's';

/**
 * A tree from products (readIfcProducts). Options: file (root name), ifcFile (kept in the root), dropShare (0..1 of the instances left out),
 * extra (instances added that match no element), seed, link (false: no `link` object, so the viewer has to find the field), props (add a
 * "Mark" and "Fire Rating" property to each instance).
 */
export function makeTree(products, o = {}) {
  const file = o.file ?? 'Model.rvt';
  const rand = rng(o.seed ?? 1);
  const nodes = [{ id: `file:${file}`, name: file, kind: 'file', ...(o.ifcFile ? { ifcFile: o.ifcFile } : {}) }];
  const seen = new Set([nodes[0].id]);
  const add = (node) => {
    if (seen.has(node.id)) return node.id;
    seen.add(node.id);
    nodes.push(node);
    return node.id;
  };
  const kept = [];
  const instOf = new Map(); // GlobalId -> the instance node id of a kept product
  let n = 0;
  for (const p of products) {
    if (!p.tag) continue;
    if ((o.dropShare ?? 0) > 0 && rand() < o.dropShare) continue;
    kept.push(p);
    const owner = p.parent ? instOf.get(p.parent) : undefined;
    if (owner) {
      // a part under its owner's instance (its owner was kept)
      const parts = (p.name || p.ifcClass).split(':');
      const id = add({ id: `inst:${p.tag}`, parent: owner, name: `${parts[0] || p.ifcClass} [${p.tag}]`, kind: 'instance', key: p.tag });
      instOf.set(p.globalId, id);
      n++;
      continue;
    }
    const level = add({ id: `level:${p.storey || 'none'}`, parent: nodes[0].id, name: p.storey || 'No level', kind: 'level' });
    const cat = categoryOf(p.ifcClass);
    const catId = add({ id: `cat:${cat}@${level}`, parent: level, name: cat, kind: 'category' });
    const parts = (p.name || p.ifcClass).split(':');
    const family = parts[0] || 'No family';
    const famId = add({ id: `fam:${family}@${catId}`, parent: catId, name: family, kind: 'family' });
    const type = parts[1] || family;
    const typeId = add({ id: `type:${type}@${famId}`, parent: famId, name: type, kind: 'type' });
    const inst = { id: `inst:${p.tag}`, parent: typeId, name: `${family} [${p.tag}]`, kind: 'instance', key: p.tag };
    if (o.props) inst.props = { Mark: `M-${n}`, 'Fire Rating': n % 3 === 0 ? 'EI 30' : 'EI 60' };
    instOf.set(p.globalId, add(inst));
    n++;
  }
  const extra = o.extra ?? 0;
  if (extra > 0 && nodes.length > 1) {
    const level = add({ id: 'level:upstream-only', parent: nodes[0].id, name: 'Upstream only', kind: 'level' });
    const catId = add({ id: `cat:Generic@${level}`, parent: level, name: 'Generic Models', kind: 'category' });
    for (let i = 0; i < extra; i++) add({ id: `inst:x-${i}`, parent: catId, name: `Not exported [x-${i}]`, kind: 'instance', key: `x-${i}` });
  }
  return {
    tree: { format: 'xray-tree/1', source: { tool: 'treegen', exported: '2026-12-18T00:00:00Z' }, ...(o.link === false ? {} : { link: { field: 'Attr.Tag' } }), nodes },
    kept,
  };
}

/** Make a tree from the text of an IFC file. */
export function makeTreeFromIfc(text, o = {}) {
  return makeTree(readIfcProducts(text), o);
}

if (process.argv[1] && process.argv[1].endsWith('treegen.mjs')) {
  const args = process.argv.slice(2);
  const pos = args.filter((a, i) => !a.startsWith('--') && !(i > 0 && args[i - 1].startsWith('--') && !['--no-link', '--props'].includes(args[i - 1])));
  const opt = (name) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : undefined; };
  if (pos.length < 2) {
    console.error('usage: node tools/xray/treegen.mjs model.ifc out.tree.json [--file Clinic.rvt] [--drop 0.1] [--extra 5] [--seed 1] [--no-link] [--props]');
    process.exit(2);
  }
  const text = readFileSync(pos[0], 'utf8');
  const { tree, kept } = makeTreeFromIfc(text, {
    file: opt('--file') ?? `${basename(pos[0]).replace(/\.ifc$/i, '')}.rvt`, ifcFile: basename(pos[0]),
    dropShare: Number(opt('--drop') ?? 0), extra: Number(opt('--extra') ?? 0), seed: Number(opt('--seed') ?? 1),
    link: !args.includes('--no-link'), props: args.includes('--props'),
  });
  writeFileSync(pos[1], JSON.stringify(tree));
  console.log(`${pos[1]}: ${tree.nodes.length} nodes, ${kept.length} instances`);
}
