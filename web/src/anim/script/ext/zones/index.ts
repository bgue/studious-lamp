// The zones extension (docs/design/script-extensions.md A.10, C.10, D.3): `zone`, `route`, `remove zone` and the relation `inside zone`.
// A zone is a disc, a swing (a sector, with an optional hole) or a route ribbon drawn in the model around elements or a point; the viewer
// draws it from the `zone` cues (src/anim/zones, registered by src/plugins/scriptExt/zones.ts). The geometry is built when the cue starts.
// `inside zone "Name"` is worked out when the script compiles: the zone is looked up by name at that point of the script.

import { makeError } from '../registry';
import type { CompileCtx, DiagnosticTemplate, Elements, Length, Num, ParseCtx, ScriptExtension, Span, Str, Tok } from '../types';
import type { ElementRef, Cue } from '../types';
import { contains, inCorridor } from '../../../zones/shapes';
import type { ZoneFrame, ZoneGeom } from '../../../zones/shapes';
import { currentShift, ifcToViewer } from '../../../zones/frame';
import { zoneColour } from './colour';

// ---------------------------------------------------------------- the tree

interface PointNode extends Span {
  k: 'point';
  x: Num;
  y: Num;
  z?: Num;
}
type AnchorNode = PointNode | (Span & { k: 'elements'; elements: Elements });

interface ZoneNode {
  name: Str;
  shape: { kind: 'radius'; radius: Length } | { kind: 'swing'; radius: Length; from?: Num; to?: Num };
  height?: Length;
  inner?: Length;
  colour?: { v: string } & Span;
  around: AnchorNode;
  fading?: Num;
}
interface RouteNode {
  name: Str;
  width?: Length;
  colour?: { v: string } & Span;
  stops: AnchorNode[];
  fading?: Num;
}
interface RemoveNode {
  what: 'zone' | 'route' | 'zones';
  name?: Str;
  fading?: Num;
}
interface InsideNode {
  name: Str;
}

const MAX_ZONES = 50;
const DEFAULT_HEIGHT = 0.2;
const DEFAULT_COLOUR = '#e53935';

// ---------------------------------------------------------------- messages

export const ZONES_DIAGNOSTICS: Record<string, DiagnosticTemplate> = {
  'zones.unknown': { severity: 'error', message: 'There is no zone called "{name}" at this point of the script.', hint: '{dym} A zone exists from its `zone` line until `remove zone`.' },
  'zones.expected': { severity: 'error', message: 'Expected {what}, found {found}.', hint: '{example}' },
  'zones.bad-size': { severity: 'error', message: 'The {what} of "{name}" must be {rule}.', hint: 'For example: {example}.' },
  'zones.too-many': { severity: 'error', message: 'There are already {max} zones at this point of the script; "{name}" would be one more.', hint: 'Take some away first: remove zone "Name", or remove zones.' },
  'zones.not-measurable': { severity: 'error', message: '`inside zone "{name}"` cannot be worked out: {why}.', hint: 'Anchor the zone on elements of the model, or on a point, so the shape is known when the script is checked.' },
  'zones.no-anchor': { severity: 'warning', message: 'Nothing is at the anchor of "{name}", so the zone is not drawn.', hint: 'Check the elements after `around`: {example}.' },
};

// ---------------------------------------------------------------- the state of one compile

interface ZoneEntry {
  kind: 'zone' | 'route';
  /** What `inside zone` tests against, or the reason it cannot. */
  test: { geom: ZoneGeom; frame: ZoneFrame } | { corridor: Array<[number, number]>; width: number } | { why: string };
}
const states = new WeakMap<object, Map<string, ZoneEntry>>();
/** The zones alive at this point of the script. The facade of a compile is one object per compile, so the map is too. */
const aliveOf = (c: CompileCtx): Map<string, ZoneEntry> => {
  let m = states.get(c);
  if (!m) states.set(c, (m = new Map()));
  return m;
};

// ---------------------------------------------------------------- parsing

const span = (a: Span, b: Span): Span => ({ line: a.line, col: a.col, end: a.line === b.line ? b.end : a.end });
const tokSpan = (t: Tok): Span => ({ line: t.line, col: t.col, end: t.end });
const wordOf = (t: Tok | undefined): string => (t && t.type === 'word' ? t.text.toLowerCase() : '');

function expect(p: ParseCtx, what: string, example: string): never {
  const t = p.cursor.peek();
  throw p.fail('zones.expected', { what, found: t ? `\`${t.text}\`` : 'the end of the line', example }, t ?? p.cursor.last());
}

function parseAnchor(p: ParseCtx, what: string, example: string, full = false): AnchorNode {
  const c = p.cursor;
  const t = c.peek();
  if (!t) expect(p, what, example);
  if (wordOf(t) === 'point') {
    c.next();
    const x = p.expr();
    if (!c.eatPunct(',')) throw p.fail('zones.expected', { what: '`,` and the y of the point', found: c.peek() ? `\`${c.peek()!.text}\`` : 'the end of the line', example: 'point 10, -8, 0 (x, y, and z when it is not 0, in metres of the IFC file)' }, c.peek() ?? c.last());
    const y = p.expr();
    let z: Num | undefined;
    if (c.eatPunct(',')) z = p.expr();
    return { k: 'point', x, y, ...(z ? { z } : {}), ...span(tokSpan(t!), tokSpan(c.last())) };
  }
  const e = full ? p.elements() : p.elementBase();
  return { k: 'elements', elements: e, ...span(e, e) };
}

function parseColour(p: ParseCtx): { v: string } & Span {
  const t = p.cursor.peek();
  if (!t || (t.type !== 'colour' && t.type !== 'word' && t.type !== 'string')) expect(p, 'a colour', 'colour red, or colour #e53935');
  p.cursor.next();
  return { v: t!.text, ...tokSpan(t!) };
}

function parseZone(p: ParseCtx): ZoneNode {
  const c = p.cursor;
  const name = p.str('the zone name');
  let shape: ZoneNode['shape'];
  if (c.eatWord('radius')) shape = { kind: 'radius', radius: p.length() };
  else if (c.eatWord('swing')) {
    const radius = p.length();
    const sw: ZoneNode['shape'] & { kind: 'swing' } = { kind: 'swing', radius };
    if (c.eatWord('from')) {
      sw.from = p.expr();
      if (!c.eatWord('to')) expect(p, '`to` and the last angle', 'swing 18 m from 20 to 200 degrees');
      sw.to = p.expr();
      c.eatWord('degrees', 'degree', 'deg');
    }
    shape = sw;
  } else expect(p, '`radius` or `swing` and a distance', 'zone "Exclusion" radius 3 m around class IfcPump');
  const node: ZoneNode = { name, shape, around: undefined as unknown as AnchorNode };
  const seen = new Set<string>();
  for (;;) {
    const w = wordOf(c.peek());
    if (w !== 'height' && w !== 'inner' && w !== 'colour' && w !== 'color') break;
    const key = w === 'color' ? 'colour' : w;
    if (seen.has(key)) throw p.fail('zones.expected', { what: `\`${w}\` once`, found: `\`${w}\` again`, example: 'give each of height, inner and colour once' }, c.peek());
    seen.add(key);
    c.next();
    if (key === 'height') node.height = p.length();
    else if (key === 'inner') node.inner = p.length();
    else node.colour = parseColour(p);
  }
  if (!c.eatWord('around')) expect(p, '`around` and the elements or a point', 'zone "Exclusion" radius 3 m around class IfcPump');
  node.around = parseAnchor(p, 'the elements or `point x, y` after `around`', 'around class IfcPump, or around point 10, -8, 0', true);
  const o = p.options(['fading']);
  if (o.fading) node.fading = o.fading;
  return node;
}

function parseRoute(p: ParseCtx): RouteNode {
  const c = p.cursor;
  const name = p.str('the route name');
  const node: RouteNode = { name, stops: [] };
  for (;;) {
    const w = wordOf(c.peek());
    if (w === 'width') {
      c.next();
      node.width = p.length();
    } else if (w === 'colour' || w === 'color') {
      c.next();
      node.colour = parseColour(p);
    } else break;
  }
  if (!c.eatWord('through')) expect(p, '`through` and the first stop', 'route "Delivery" width 3 m through point -5, -12 then point 10, -12');
  const example = 'through point -5, -12 then class IfcPump';
  node.stops.push(parseAnchor(p, 'the first stop', example));
  if (wordOf(c.peek()) !== 'then') expect(p, '`then` and a second stop (a route has at least two)', example);
  while (c.eatWord('then')) node.stops.push(parseAnchor(p, 'the next stop after `then`', example));
  const o = p.options(['fading']);
  if (o.fading) node.fading = o.fading;
  return node;
}

function parseRemove(p: ParseCtx): RemoveNode {
  const c = p.cursor;
  const w = wordOf(c.peek());
  if (w !== 'zone' && w !== 'route' && w !== 'zones') expect(p, '`zone`, `route` or `zones`', 'remove zone "Exclusion", or remove zones');
  c.next();
  const node: RemoveNode = { what: w as RemoveNode['what'] };
  if (w !== 'zones') node.name = p.str(`the name of the ${w}`);
  const o = p.options(['fading']);
  if (o.fading) node.fading = o.fading;
  return node;
}

// ---------------------------------------------------------------- compiling

type Box = [number, number, number, number, number, number];

/** Where an anchor stands at compile time, in the viewer frame: its centre in the plan and its floor. Null when it cannot be told. */
function anchorFrame(a: AnchorNode, c: CompileCtx): { x: number; z: number; base: number } | { why: string } | null {
  if (a.k === 'point') {
    const [x, y, z] = [c.num(a.x), c.num(a.y), a.z ? c.num(a.z) : 0];
    const v = ifcToViewer([x, y, z], currentShift());
    return { x: v[0], z: v[2], base: v[1] };
  }
  let ids: string[];
  try {
    ids = c.ids(a.elements, 'measured from');
  } catch {
    // no model is open, or the elements are known only while a schedule plays
    return { why: 'the elements it stands on are not known when the script is checked' };
  }
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  let any = false;
  for (const g of ids) {
    const b: Box | null = c.bounds(g);
    if (!b) continue;
    any = true;
    for (let k = 0; k < 3; k++) {
      lo[k] = Math.min(lo[k]!, b[k]!);
      hi[k] = Math.max(hi[k]!, b[k + 3]!);
    }
  }
  if (!any) return null;
  return { x: (lo[0]! + hi[0]!) / 2, z: (lo[2]! + hi[2]!) / 2, base: lo[1]! };
}

const anchorRef = (a: AnchorNode, c: CompileCtx): ElementRef | { point: [number, number, number] } =>
  a.k === 'point' ? { point: [c.num(a.x), c.num(a.y), a.z ? c.num(a.z) : 0] } : c.ref(a.elements);

function colourOf(node: { colour?: { v: string } & Span }, c: CompileCtx): string {
  if (!node.colour) return DEFAULT_COLOUR;
  const hex = zoneColour(node.colour.v);
  if (hex) return hex;
  throw c.err('zones.expected', node.colour, { what: 'a colour', found: `\`${node.colour.v}\``, example: 'colour red, orange, or #e53935' });
}

function positive(c: CompileCtx, l: Length, what: string, name: string, example: string): number {
  const v = c.metres(l);
  if (!(v > 0)) throw c.err('zones.bad-size', l, { what, name, rule: 'more than 0', example });
  return v;
}

function compileZone(n: ZoneNode, c: CompileCtx, t: number): number {
  const name = c.text(n.name).trim();
  if (name === '') throw c.err('zones.expected', n.name, { what: 'a name for the zone', found: 'empty text', example: 'zone "Exclusion" radius 3 m around class IfcPump' });
  const alive = aliveOf(c);
  if (!alive.has(name) && alive.size >= MAX_ZONES) throw c.err('zones.too-many', n.name, { max: MAX_ZONES, name });
  const dur = c.secs(n.fading, 0, 'The fading time');
  const radius = positive(c, n.shape.radius, 'radius', name, 'radius 3 m');
  // a swing, or a disc with a hole (`inner`), is the `swing` shape of the score; a plain disc is `radius`
  const sw: { kind: 'swing'; radius: number; from?: number; to?: number; inner?: number } = { kind: 'swing', radius };
  const geom: ZoneGeom = { radius };
  if (n.shape.kind === 'swing' && n.shape.from && n.shape.to) {
    sw.from = c.num(n.shape.from);
    sw.to = c.num(n.shape.to);
    geom.from = sw.from;
    geom.to = sw.to;
  }
  if (n.inner) {
    const inner = positive(c, n.inner, 'inner radius', name, 'inner 1 m');
    if (inner >= radius) throw c.err('zones.bad-size', n.inner, { what: 'inner radius', name, rule: `less than its radius (${radius} m)`, example: 'radius 6 m inner 2 m' });
    sw.inner = inner;
    geom.inner = inner;
  }
  const shape = n.shape.kind === 'radius' && sw.inner === undefined ? { kind: 'radius' as const, radius } : sw;
  let height: number | undefined;
  if (n.height) height = positive(c, n.height, 'height', name, 'height 12 m');
  const colour = colourOf(n, c);
  const anchor = anchorRef(n.around, c);
  const where = anchorFrame(n.around, c);
  if (where && !('why' in where)) {
    alive.set(name, { kind: 'zone', test: { geom, frame: { x: where.x, z: where.z, base: where.base, height: height ?? DEFAULT_HEIGHT, bounded: height !== undefined } } });
  } else {
    if (where === null && n.around.k === 'elements') c.warn('zones.no-anchor', n.around, { name, example: 'around class IfcPump' });
    alive.set(name, { kind: 'zone', test: { why: where && 'why' in where ? where.why : 'nothing is at its anchor' } });
  }
  c.emit({ kind: 'zone', at: t, dur, name, shape, anchor, colour, ...(height !== undefined ? { height } : {}) } as Cue, n.name);
  return t + dur;
}

function compileRoute(n: RouteNode, c: CompileCtx, t: number): number {
  const name = c.text(n.name).trim();
  if (name === '') throw c.err('zones.expected', n.name, { what: 'a name for the route', found: 'empty text', example: 'route "Delivery" through point -5, -12 then point 10, -12' });
  const alive = aliveOf(c);
  if (!alive.has(name) && alive.size >= MAX_ZONES) throw c.err('zones.too-many', n.name, { max: MAX_ZONES, name });
  const dur = c.secs(n.fading, 0, 'The fading time');
  const width = n.width ? positive(c, n.width, 'width', name, 'width 3 m') : 1;
  const colour = colourOf(n, c);
  const stops = n.stops.map((s) => anchorRef(s, c));
  const frames = n.stops.map((s) => anchorFrame(s, c));
  const bad = frames.find((f) => f === null || 'why' in f);
  if (bad === undefined) alive.set(name, { kind: 'route', test: { corridor: frames.map((f) => [(f as { x: number }).x, (f as { z: number }).z] as [number, number]), width } });
  else alive.set(name, { kind: 'route', test: { why: bad && 'why' in bad ? bad.why : 'a stop has no element' } });
  c.emit({ kind: 'zone', at: t, dur, name, shape: { kind: 'route', width, stops }, anchor: stops[0] as ElementRef | { point: [number, number, number] }, colour } as Cue, n.name);
  return t + dur;
}

function compileRemove(n: RemoveNode, c: CompileCtx, t: number): number {
  const dur = c.secs(n.fading, 0, 'The fading time');
  const alive = aliveOf(c);
  if (n.what === 'zones') {
    alive.clear();
    c.emit({ kind: 'zoneRemove', at: t, dur, name: null }, c.site());
    return t + dur;
  }
  const name = c.text(n.name!).trim();
  if (!alive.has(name)) throw unknownZone(name, [...alive.keys()], n.name!);
  alive.delete(name);
  c.emit({ kind: 'zoneRemove', at: t, dur, name }, n.name!);
  return t + dur;
}

const editDistance = (a: string, b: string): number => {
  const d: number[][] = Array.from({ length: a.length + 1 }, (_, i) => [i, ...new Array<number>(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0]![j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i]![j] = Math.min(d[i - 1]![j]! + 1, d[i]![j - 1]! + 1, d[i - 1]![j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length]![b.length]!;
};

function unknownZone(name: string, names: string[], at: Span) {
  const near = names
    .map((n) => ({ n, d: editDistance(n.toLowerCase(), name.toLowerCase()) }))
    .filter((x) => x.d <= Math.max(2, Math.floor(name.length / 3)))
    .sort((a, b) => a.d - b.d)
    .map((x) => `"${x.n}"`)
    .slice(0, 3);
  return makeError('zones.unknown', { name }, at, { suggestions: near });
}

function insideZone(n: InsideNode, c: CompileCtx): (gid: string) => boolean {
  const name = c.text(n.name).trim();
  const e = aliveOf(c).get(name);
  if (!e) throw unknownZone(name, [...aliveOf(c).keys()], n.name);
  const t = e.test;
  if ('why' in t) throw c.err('zones.not-measurable', n.name, { name, why: t.why });
  if ('corridor' in t) {
    const { corridor, width } = t;
    return (gid) => {
      const b = c.bounds(gid);
      return b !== null && inCorridor(corridor, width, b);
    };
  }
  const { geom, frame } = t;
  return (gid) => {
    const b = c.bounds(gid);
    return b !== null && contains(geom, frame, b);
  };
}

// ---------------------------------------------------------------- the extension

export const ZONES_EXTENSION: ScriptExtension = {
  ns: 'zones',
  title: 'Zones',
  summary: 'Zones, swings and routes drawn in the model, and the elements inside them.',
  statements: [
    {
      word: 'zone',
      kind: 'zones.zone',
      usage: 'zone "Name" radius N m | swing N m [from A to B degrees] [inner N m] [height N m] [colour c] around <elements> | point x, y[, z] [fading over N]',
      parse: (p) => parseZone(p),
      compile: (node, c, t) => compileZone(node as ZoneNode, c, t),
    },
    {
      word: 'route',
      kind: 'zones.route',
      usage: 'route "Name" [width N m] [colour c] through <stop> then <stop> ... [fading over N]',
      parse: (p) => parseRoute(p),
      compile: (node, c, t) => compileRoute(node as RouteNode, c, t),
    },
    {
      word: 'remove',
      kind: 'zones.remove',
      usage: 'remove zone "Name" | remove route "Name" | remove zones [fading over N]',
      parse: (p) => parseRemove(p),
      compile: (node, c, t) => compileRemove(node as RemoveNode, c, t),
    },
  ],
  relations: [
    {
      words: ['inside', 'zone'],
      parse: (p): InsideNode => ({ name: p.str('the zone name') }),
      resolve: (node, c) => insideZone(node as InsideNode, c),
    },
  ],
  diagnostics: ZONES_DIAGNOSTICS,
  help: [
    {
      id: 'zones.zone',
      group: 'Zones',
      syntax: 'zone "Name" radius N m | swing N m [from A to B degrees] [inner N m] [height N m] [colour c] around <elements> | point x, y[, z] [fading over N]',
      summary: 'Draw a disc (radius) or a swing (a sector of a circle, with an optional hole) in the model, around elements or a point given in the metres of the IFC file. The height defaults to a thin disc of 0.2 m; the colour to red. It stays until `remove zone`. `inside zone "Name"` then picks the elements in it.',
      example: 'zone "Crane" swing 18 m from 20 to 200 degrees height 12 m colour orange around point 10, -8, 0',
    },
    {
      id: 'zones.route',
      group: 'Zones',
      syntax: 'route "Name" [width N m] [colour c] through <stop> then <stop> ... [fading over N]',
      summary: 'Draw a flat ribbon through two or more stops; a stop is elements (their centre) or `point x, y[, z]`. The width defaults to 1 m. `inside zone "Name"` picks the elements within half the width of the route.',
      example: 'route "Delivery" width 3 m through point -5, -12 then point 10, -12',
    },
    {
      id: 'zones.remove',
      group: 'Zones',
      syntax: 'remove zone "Name" | remove route "Name" | remove zones [fading over N]',
      summary: 'Take a zone or a route away, or all of them. After that line `inside zone "Name"` no longer knows the name.',
      example: 'remove zones fading over 1 seconds',
    },
  ],
  examples: [
    {
      name: 'Exclusion zone',
      text: [
        '-- A zone around a pump, then the pipes inside it.',
        'zone "Exclusion" radius 3 m colour red around where name contains "P-101A" fading over 1 seconds',
        'caption "Keep clear of P-101A" "The pipes inside the red disc are yellow." for 2 seconds',
        'tint class IfcPipeSegment inside zone "Exclusion" yellow',
        'wait 2',
        'remove zone "Exclusion" fading over 1 seconds',
      ].join('\n'),
    },
  ],
  grammar: {
    ebnf: '',
    keywords: ['zone', 'route', 'remove', 'zones', 'radius', 'swing', 'inner', 'height', 'width', 'through', 'point', 'inside'],
  },
};
