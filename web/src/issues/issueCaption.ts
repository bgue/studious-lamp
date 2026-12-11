// Captions of issue pins: a short text next to a pin in the 3D view, on the plan, in the exported pages and on the PDF sheets. The pure part:
// what a caption says (number, identifiers, tags, a field the user picked, a cut title), what it may never say (a person, a secret), and where
// the labels go so that they do not cover each other (`layoutCaptions`, with a plain-JavaScript twin `CAPTION_JS` that the exported pages run).
// No DOM, no three.js. Tested in tests/issues-caption.test.ts (the text, the privacy rules, the layout and that the twin gives the same boxes).
//
// A caption is built from parts, in this order, joined by " · ":  #12 · PUMP-01 · leak, urgent · Field.Area=North · Valve XV-1011 handwheel…
//   number   the pin number (#12)
//   id       the external id or serial the list gave the issue, else the tag of the element it is anchored to
//   tags     the labels of the issue (BCF labels)
//   field    one property the user picked, `Set.Prop` (the value, or `Prop value` when asked with `name:`)
//   title    the title cut to `titleMax` characters (24)
//
// Privacy. A caption is exported text, so the rules of the exported pages apply (personField.ts): no secret ever, no e-mail address, no label that
// carries a person (`Assigned=Ana`), no template-private property. A person's name appears only through `field`: the user chose that property
// on purpose. The assignee, the authors and the comment authors are never parts of a caption.

import type { FieldTopic } from './fieldTypes';
import { isPersonKey, isSecretKey, looksLikeEmail } from './personField';

export interface CaptionSpec {
  number: boolean;
  id: boolean;
  tags: boolean;
  title: boolean;
  /** A property `Set.Prop` whose value is part of the caption, or ''. */
  field: string;
  /** The title is cut to this many characters (with an ellipsis). */
  titleMax: number;
}

export const CAPTION_PARTS = ['number', 'id', 'tags', 'title'] as const;
export const TITLE_MAX = 24;
const CAPTION_MAX = 64;

export const captionOff = (): CaptionSpec => ({ number: false, id: false, tags: false, title: false, field: '', titleMax: TITLE_MAX });

/** Does the spec say anything at all? */
export const captionOn = (c: CaptionSpec | null | undefined): c is CaptionSpec => !!c && (c.number || c.id || c.tags || c.title || !!c.field);

/**
 * A spec from a list of words: `number`, `id` (`serial`, `tag`), `tags`, `title`, or any other word as the property to show (`Field.Area`).
 * Undefined, an empty list or `off`: none (null). Throws Error with the sentence to show on a word that cannot be a property.
 */
export function parseCaptionSpec(list: readonly string[] | string | undefined | null): CaptionSpec | null {
  const words = (typeof list === 'string' ? list.split(/[,;]/) : [...(list ?? [])]).map((w) => String(w).trim()).filter(Boolean);
  if (!words.length || words.every((w) => /^(off|none|no)$/i.test(w))) return null;
  const spec = captionOff();
  for (const w of words) {
    const k = w.toLowerCase();
    if (k === 'off' || k === 'none') continue;
    if (k === 'number' || k === 'n' || k === 'pin') spec.number = true;
    else if (k === 'id' || k === 'serial' || k === 'identifier' || k === 'tag') spec.id = true;
    else if (k === 'tags' || k === 'labels') spec.tags = true;
    else if (k === 'title' || k === 'description' || k === 'short') spec.title = true;
    else if (/^[^\s.=]+(\s[^\s.=]+)*\.[^\s=]+$/.test(w) || /^[\w .-]{1,80}$/.test(w)) {
      if (spec.field) throw new Error(`captions: only one property can be part of a caption (got "${spec.field}" and "${w}")`);
      spec.field = w;
    } else throw new Error(`captions: "${w}" is not number, id, tags, title or a property such as Field.Area`);
  }
  return captionOn(spec) ? spec : null;
}

/** The words of a spec, for the operator parameter and the stored choice. */
export function captionWords(spec: CaptionSpec | null): string[] {
  if (!spec) return [];
  const out: string[] = [];
  if (spec.number) out.push('number');
  if (spec.id) out.push('id');
  if (spec.tags) out.push('tags');
  if (spec.title) out.push('title');
  if (spec.field) out.push(spec.field);
  return out;
}

export const cutTitle = (s: string, max: number): string => {
  const t = s.replace(/\s+/g, ' ').trim();
  return t.length > max ? `${t.slice(0, Math.max(1, max - 1)).trimEnd()}…` : t;
};

/** A label that is safe to print: not an e-mail address, not `key=value` of a person or a secret. */
export function tagMayShow(label: string): boolean {
  const l = label.trim();
  if (!l) return false;
  if (looksLikeEmail(l)) return false;
  const eq = l.search(/[=:]/);
  if (eq > 0) {
    const key = l.slice(0, eq);
    if (isPersonKey(key) || isSecretKey(key)) return false;
  }
  return !isSecretKey(l);
}

export interface CaptionEnv {
  /** Is `Set.Prop` private by its template? Such a property is never printed, except a person's property that the user picked on purpose. */
  isPrivate(set: string, prop: string): boolean;
}

/** The value of a property for a caption, or '' when it may not be printed. `Set.Prop`, or a bare name that one set has. */
export function fieldValue(t: FieldTopic, name: string, env: CaptionEnv): string {
  const ps = t.field?.psets;
  if (!ps || !name) return '';
  let set = '';
  let prop = '';
  const dot = name.indexOf('.');
  if (dot > 0 && ps[name.slice(0, dot)]) { set = name.slice(0, dot); prop = name.slice(dot + 1); }
  else {
    const low = name.toLowerCase();
    for (const s in ps) for (const p in ps[s]!) if (p.toLowerCase() === low || `${s}.${p}`.toLowerCase() === low) { set = s; prop = p; }
  }
  if (!set || ps[set]?.[prop] === undefined) return '';
  if (isSecretKey(prop) || isSecretKey(set)) return '';
  // a person's property is printed because the user picked it; any other private property never is
  if (env.isPrivate(set, prop) && !isPersonKey(prop)) return '';
  return String(ps[set]![prop]!).trim();
}

/** The identifier of an issue: its external id (serial) or the tag of the element it is anchored to. Never an e-mail address. */
export function idOf(t: FieldTopic): string {
  const v = (t.field?.externalId ?? t.serverAssignedId ?? t.field?.anchor?.tag ?? '').toString().trim();
  return v && !looksLikeEmail(v) && !isSecretKey(v) ? v : '';
}

/** The caption of one issue, `n` its pin number. Empty when the spec says nothing that this issue has. */
export function captionText(t: FieldTopic, n: number, spec: CaptionSpec | null, env: CaptionEnv): string {
  if (!captionOn(spec)) return '';
  const parts: string[] = [];
  if (spec.number && n > 0) parts.push(`#${n}`);
  if (spec.id) { const id = idOf(t); if (id) parts.push(id); }
  if (spec.tags) { const l = (t.labels ?? []).filter(tagMayShow).slice(0, 3); if (l.length) parts.push(l.join(', ')); }
  if (spec.field) { const v = fieldValue(t, spec.field, env); if (v) parts.push(cutTitle(v, 24)); }
  if (spec.title && t.title) parts.push(cutTitle(t.title, spec.titleMax || TITLE_MAX));
  const s = parts.join(' · ');
  return s.length > CAPTION_MAX ? `${s.slice(0, CAPTION_MAX - 1)}…` : s;
}

/** Does the caption say more than the pin already does? "#12" next to the pin that shows 12 does not; "#12 · PUMP-01" and "PUMP-01" do. */
export function captionBeyondNumber(caption: string, n: number): boolean {
  const rest = caption.split(' · ').filter((x) => x.trim() !== `#${n}`).join('').trim();
  return rest !== '';
}

// ---------------------------------------------------------------- layout

export interface CapItem {
  id: number;
  /** The pin's centre, pixels. */
  x: number;
  y: number;
  /** The label's size, pixels. */
  w: number;
  h: number;
  /** Higher is placed first and survives a crowd. */
  priority: number;
}

export interface CapPlace {
  id: number;
  /** The label's top-left corner, pixels. */
  x: number;
  y: number;
  /** Where it went: right, left, above or below the pin. */
  side: 'r' | 'l' | 't' | 'b';
}

export interface CapResult {
  placed: CapPlace[];
  /** The labels that found no free place: shown on hover only. */
  hidden: number[];
}

export interface CapOptions {
  /** The pin's radius in pixels (the label keeps this far away). */
  pinR: number;
  /** The view in pixels: labels stay inside. */
  width: number;
  height: number;
  /** Every pin of the view, so that a label never covers one (pixels, centres). Default: the items themselves. */
  obstacles?: ReadonlyArray<{ x: number; y: number }>;
  /** The most labels shown (the rest hidden). Default 60. */
  limit?: number;
}

/** The width of a caption of `chars` characters at `font` pixels: an average glyph, plus the padding. The browser and the page use the same estimate. */
export const captionWidth = (chars: number, font = 11): number => Math.ceil(chars * font * 0.56) + 8;
export const captionHeight = (font = 11): number => Math.ceil(font * 1.3) + 4;

/** The priority of a pin: the selected one first, then open issues, then by priority word, then by number. */
export function captionPriority(o: { selected?: boolean; open?: boolean; priority?: string; n: number }): number {
  const rank = /critical|blocker|urgent/i.test(o.priority ?? '') ? 3 : /high|major/i.test(o.priority ?? '') ? 2 : /medium|normal/i.test(o.priority ?? '') ? 1 : 0;
  return (o.selected ? 1e6 : 0) + (o.open ? 1000 : 0) + rank * 100 + Math.max(0, 99 - Math.min(99, o.n));
}

const GAP = 3;

/** Greedy placement, highest priority first: right of the pin, else left, above, below. A label that overlaps another label, a pin or the edge is tried elsewhere, else hidden. */
export function layoutCaptions(items: readonly CapItem[], o: CapOptions): CapResult {
  const order = [...items].sort((a, b) => b.priority - a.priority || a.id - b.id);
  const pins = (o.obstacles ?? items).map((p) => [p.x - o.pinR - 1, p.y - o.pinR - 1, p.x + o.pinR + 1, p.y + o.pinR + 1] as const);
  const boxes: Array<[number, number, number, number]> = [];
  const placed: CapPlace[] = [];
  const hidden: number[] = [];
  const limit = o.limit ?? 60;
  const hit = (b: readonly [number, number, number, number], c: readonly [number, number, number, number]): boolean => b[0] < c[2] && b[2] > c[0] && b[1] < c[3] && b[3] > c[1];
  for (const it of order) {
    if (placed.length >= limit) { hidden.push(it.id); continue; }
    const d = o.pinR + GAP;
    const tries: Array<[CapPlace['side'], number, number]> = [
      ['r', it.x + d, it.y - it.h / 2],
      ['l', it.x - d - it.w, it.y - it.h / 2],
      ['t', it.x - it.w / 2, it.y - d - it.h],
      ['b', it.x - it.w / 2, it.y + d],
    ];
    let done = false;
    for (const [side, x, y] of tries) {
      const b: [number, number, number, number] = [x, y, x + it.w, y + it.h];
      if (b[0] < 0 || b[1] < 0 || b[2] > o.width || b[3] > o.height) continue;
      if (boxes.some((c) => hit(b, c))) continue;
      // the pin of this label is next to the box, not under it; every other pin must stay clear
      if (pins.some((p) => hit(b, p) && !(Math.abs((p[0] + p[2]) / 2 - it.x) < 0.5 && Math.abs((p[1] + p[3]) / 2 - it.y) < 0.5))) continue;
      boxes.push(b);
      placed.push({ id: it.id, x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, side });
      done = true;
      break;
    }
    if (!done) hidden.push(it.id);
  }
  return { placed, hidden };
}

/**
 * The same algorithm as plain JavaScript (ES5), for the pages that have no module system: `XCAP.layout(items, opts)` with the same arguments and
 * result as `layoutCaptions`, and `XCAP.width`, `XCAP.height`. The tests evaluate this text and compare it with the function above.
 */
export const CAPTION_JS = `var XCAP=(function(){
function width(chars,font){font=font||11;return Math.ceil(chars*font*0.56)+8}
function height(font){font=font||11;return Math.ceil(font*1.3)+4}
function layout(items,o){
var order=items.slice().sort(function(a,b){return b.priority-a.priority||a.id-b.id}),obs=o.obstacles||items,r=o.pinR,GAP=3,i,j,
pins=obs.map(function(p){return[p.x-r-1,p.y-r-1,p.x+r+1,p.y+r+1]}),boxes=[],placed=[],hidden=[],limit=o.limit===undefined?60:o.limit;
function hit(b,c){return b[0]<c[2]&&b[2]>c[0]&&b[1]<c[3]&&b[3]>c[1]}
for(i=0;i<order.length;i++){var it=order[i];
if(placed.length>=limit){hidden.push(it.id);continue}
var d=r+GAP,tries=[['r',it.x+d,it.y-it.h/2],['l',it.x-d-it.w,it.y-it.h/2],['t',it.x-it.w/2,it.y-d-it.h],['b',it.x-it.w/2,it.y+d]],done=false;
for(j=0;j<tries.length&&!done;j++){var x=tries[j][1],y=tries[j][2],b=[x,y,x+it.w,y+it.h],k,bad=false;
if(b[0]<0||b[1]<0||b[2]>o.width||b[3]>o.height)continue;
for(k=0;k<boxes.length&&!bad;k++)if(hit(b,boxes[k]))bad=true;
for(k=0;k<pins.length&&!bad;k++){var p=pins[k];if(hit(b,p)&&!(Math.abs((p[0]+p[2])/2-it.x)<0.5&&Math.abs((p[1]+p[3])/2-it.y)<0.5))bad=true}
if(bad)continue;
boxes.push(b);placed.push({id:it.id,x:Math.round(x*10)/10,y:Math.round(y*10)/10,side:tries[j][0]});done=true}
if(!done)hidden.push(it.id)}
return{placed:placed,hidden:hidden}}
return{layout:layout,width:width,height:height}})();`;
