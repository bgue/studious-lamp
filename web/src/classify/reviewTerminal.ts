// The terminal review (`xray-classify review`): the queue of a review package, one item at a time, the keys, the screen text and the decisions
// they make. Pure: no file access, no terminal, no clock of its own (the caller passes `now`), so it is tested by pressing keys.
// Design: docs/design/classification-offline.md, sections 6, 7.3 and 10.
//
// The decisions are the same `.xrd.json` decisions the viewer's review writes (xrdFile.ts). `toXrd()` builds the file from them after every
// decision, so the caller can save continuously. Privacy: the reviewer is written only when the caller passes it with `includeReviewer`;
// nothing here reads a key or a token.

import { encodeViewShare, viewShareUrl } from '../views/model';
import type { SavedView } from '../views/model';
import { buildXrd, decisionKey } from './xrdFile';
import type { XrdDecision, XrdFile } from './xrdFile';
import type { ElementSignature } from './decisionSig';
import type { XrcFacetValue, XrcPackage } from './xrcPackage';

export type ReviewFilter = 'needs-review' | 'all';
export const REVIEW_FILTERS: readonly ReviewFilter[] = ['needs-review', 'all'];

export interface ReviewItem {
  file: string;
  globalId: string;
  facet: string;
  signature: string;
  value: XrcFacetValue;
}

/** What is known about an element beyond the package (from the IFC, when `--model` is given). */
export interface ElementInfo { name?: string; storey?: string; sig?: ElementSignature }

export interface ReviewOptions {
  filter?: ReviewFilter;
  /** The decisions of an earlier session of the same output file (resume), and its start time and reviewer. */
  resume?: XrdFile | null;
  package: { sha256: string | null };
  tool: string;
  reviewer?: string | null;
  /** The explicit opt-in: without it the reviewer is never written. */
  includeReviewer?: boolean;
  now: () => Date;
  /** The viewer address a link is made on: origin, path and any fixed query. */
  viewer: { origin: string; pathname: string; search?: string };
  /** Name, storey and signature of an element, by `file` and GlobalId (empty without a model). */
  info?: (file: string, globalId: string) => ElementInfo | undefined;
}

export type PressResult =
  | { kind: 'shown' }
  | { kind: 'message'; text: string }
  | { kind: 'needCode' }
  | { kind: 'quit' };

const margin = (v: XrcFacetValue): number => v.confidence - (v.alternatives[0]?.[1] ?? 0);
const cmp = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

/**
 * The items to review: every facet value of the package (`all`) or those it marks as needing review, the least certain first (lowest
 * confidence, then the smallest margin to the first alternative), then by file, GlobalId and facet so the order is the same every time.
 */
export function buildQueue(pkg: XrcPackage, filter: ReviewFilter = 'needs-review'): ReviewItem[] {
  const items: ReviewItem[] = [];
  for (const e of pkg.elements) {
    for (const [facet, value] of Object.entries(e.facets)) {
      if (filter === 'needs-review' && !value.needsReview) continue;
      items.push({ file: e.file, globalId: e.globalId, facet, signature: e.signature, value });
    }
  }
  const rank = (i: ReviewItem): number => (i.value.needsReview ? 0 : 1);
  return items.sort((a, b) =>
    rank(a) - rank(b) || a.value.confidence - b.value.confidence || margin(a.value) - margin(b.value) ||
    cmp(a.file, b.file) || cmp(a.globalId, b.globalId) || cmp(a.facet, b.facet));
}

/** The link of the viewer that opens a model with one element selected: a saved-view share link, built by views/model.ts like the viewer's. */
export function reviewViewerLink(base: { origin: string; pathname: string; search?: string }, file: string, globalId: string): string {
  const epoch = new Date(0).toISOString();
  const view: SavedView = {
    id: 'review', name: 'Review', created: epoch, updated: epoch,
    camera: { position: [0, 0, 0], target: [0, 0, 0], up: [0, 1, 0], fov: 50, ortho: false },
    selection: [globalId], params: {}, sources: [file],
  };
  return viewShareUrl(base, file, encodeViewShare(file, view, null));
}

const pct = (p: number): string => `${Math.round(p * 100)}%`;

export class TerminalReview {
  readonly items: ReviewItem[];
  private decisions: XrdDecision[];
  private readonly started: string;
  private readonly sigCount = new Map<string, number>();
  private readonly known = new Map<string, Set<string>>();
  private readonly history: number[] = [];
  private pos = 0;
  private skipped = new Set<number>();

  constructor(private readonly pkg: XrcPackage, private readonly o: ReviewOptions) {
    this.items = buildQueue(pkg, o.filter ?? 'needs-review');
    this.decisions = [...(o.resume?.decisions ?? [])];
    this.started = o.resume?.session.started ?? o.now().toISOString();
    for (const e of pkg.elements) {
      for (const [facet, v] of Object.entries(e.facets)) {
        const k = `${e.file}\u0001${e.signature}\u0001${facet}\u0001${v.code}`;
        this.sigCount.set(k, (this.sigCount.get(k) ?? 0) + 1);
        (this.known.get(facet) ?? this.known.set(facet, new Set()).get(facet)!).add(v.code);
        for (const [c] of v.alternatives) this.known.get(facet)!.add(c);
      }
    }
    this.pos = this.firstUndecided(0);
  }

  // ---------------------------------------------------------------- state

  get done(): boolean { return this.pos >= this.items.length; }
  get item(): ReviewItem | null { return this.items[this.pos] ?? null; }
  get position(): number { return this.pos; }
  get decisionList(): readonly XrdDecision[] { return this.decisions; }

  private elementDecision(it: ReviewItem): XrdDecision | undefined {
    const k = decisionKey({ scope: 'element', file: it.file, globalId: it.globalId, facet: it.facet });
    let found: XrdDecision | undefined;
    for (const d of this.decisions) if (d.scope === 'element' && decisionKey(d) === k) found = d;
    return found;
  }

  private signatureDecision(it: ReviewItem): XrdDecision | undefined {
    let found: XrdDecision | undefined;
    for (const d of this.decisions) {
      if (d.scope === 'signature' && d.file === it.file && d.signature === it.signature && d.facet === it.facet && d.code === it.value.code) found = d;
    }
    return found;
  }

  /** The decision that covers an item: its own, or an accept-all of its signature with the same choice. */
  decisionOf(it: ReviewItem): XrdDecision | undefined { return this.elementDecision(it) ?? this.signatureDecision(it); }

  private firstUndecided(from: number): number {
    let i = from;
    while (i < this.items.length && this.decisionOf(this.items[i]!)) i++;
    return i;
  }

  counts(): { total: number; decided: number; skipped: number; left: number } {
    const decided = this.items.filter((i) => this.decisionOf(i)).length;
    const skipped = [...this.skipped].filter((i) => !this.decisionOf(this.items[i]!)).length;
    return { total: this.items.length, decided, skipped, left: this.items.length - decided - skipped };
  }

  /** The decisions file as it stands. */
  toXrd(): XrdFile {
    return buildXrd({
      package: { sha256: this.o.package.sha256, models: this.pkg.models.map((m) => ({ file: m.file, sha256: m.sha256 })) },
      started: this.started, tool: this.o.tool,
      ...(this.o.reviewer !== undefined ? { reviewer: this.o.reviewer } : {}),
      ...(this.o.includeReviewer !== undefined ? { includeReviewer: this.o.includeReviewer } : {}),
      decisions: this.decisions,
    });
  }

  // ---------------------------------------------------------------- screen

  link(it: ReviewItem = this.item!): string { return reviewViewerLink(this.o.viewer, it.file, it.globalId); }

  render(): string {
    const it = this.item;
    const c = this.counts();
    if (!it) {
      return [
        '', '========================================',
        `End of the list: ${c.decided} of ${c.total} decided, ${c.skipped} skipped.`,
        'Keys: b back  q save and quit',
      ].join('\n');
    }
    const sig = this.pkg.signatures.find((s) => s.id === it.signature);
    const info = this.o.info?.(it.file, it.globalId);
    const same = this.sigCount.get(`${it.file}\u0001${it.signature}\u0001${it.facet}\u0001${it.value.code}`) ?? 1;
    const v = it.value;
    const lines = [
      '', '========================================',
      `Item ${this.pos + 1} of ${c.total}   (${c.decided} decided, ${c.skipped} skipped)`,
      `Element:    ${info?.name ?? sig?.label ?? '(unnamed)'}   [${it.globalId}]`,
      `File:       ${it.file}`,
      `Class:      ${sig?.class ?? '(unknown)'}`,
      `Storey:     ${info?.storey ?? '(not known without --model)'}`,
      `Signature:  ${it.signature}, ${sig?.elements ?? '?'} elements; ${same} with this ${it.facet} choice`,
      `Facet:      ${it.facet}`,
      `Machine:    ${v.code}  (${pct(v.confidence)}, source ${v.source}${v.needsReview ? ', needs review' : ''}${v.flag ? `, ${v.flag}` : ''})`,
    ];
    if (v.alternatives.length) v.alternatives.slice(0, 3).forEach(([code, p], i) => lines.push(`  ${i + 1}  ${code}  ${pct(p)}`));
    else lines.push('  (no alternatives: a measured or rule value)');
    lines.push(`Rationale:  ${v.rationale ?? '(none)'}`);
    const d = this.decisionOf(it);
    if (d) lines.push(`Decided:    ${describe(d)}`);
    lines.push('Keys: y accept  1-3 alternative  e type a code  u unsure  a accept all like this  s skip  b back  o viewer link  q save and quit');
    return lines.join('\n');
  }

  // ---------------------------------------------------------------- keys

  /** One key. After `needCode` the caller reads a line and passes it to `submitCode`. */
  press(key: string): PressResult {
    const it = this.item;
    const k = key.length === 1 ? key.toLowerCase() : key;
    if (k === 'q') return { kind: 'quit' };
    if (k === 'b') {
      const prev = this.history.pop();
      if (prev === undefined) return { kind: 'message', text: 'This is the first item.' };
      this.pos = prev;
      return { kind: 'shown' };
    }
    if (!it) return { kind: 'message', text: 'No more items. b goes back, q quits.' };
    switch (k) {
      case 'y': return this.decide(it, 'accept', it.value.code, 'element', `accepted ${it.value.code}`);
      case '1': case '2': case '3': {
        const alt = it.value.alternatives[Number(k) - 1];
        if (!alt) return { kind: 'message', text: `There is no alternative ${k}.` };
        return this.decide(it, 'change', alt[0], 'element', `changed to ${alt[0]}`);
      }
      case 'e': return { kind: 'needCode' };
      case 'u': return this.decide(it, 'unsure', null, 'element', 'marked unsure');
      case 'a': {
        const n = this.sigCount.get(`${it.file}\u0001${it.signature}\u0001${it.facet}\u0001${it.value.code}`) ?? 1;
        return this.decide(it, 'accept', it.value.code, 'signature', `accepted ${it.value.code} for all ${n} elements of ${it.signature} with this ${it.facet} choice`);
      }
      case 's':
        this.skipped.add(this.pos);
        this.advance();
        return { kind: 'message', text: 'Skipped.' };
      case 'o': return { kind: 'message', text: `Viewer link: ${this.link(it)}` };
      default: return { kind: 'message', text: `Unknown key "${key}".` };
    }
  }

  /** The code typed after `e`. An empty code cancels. */
  submitCode(raw: string): PressResult {
    const it = this.item;
    if (!it) return { kind: 'message', text: 'No more items.' };
    const code = raw.trim();
    if (!code) return { kind: 'message', text: 'No code typed; nothing changed.' };
    if (/\s/.test(code) || code.length > 64) return { kind: 'message', text: 'A code is one word of at most 64 characters; nothing changed.' };
    const note = this.known.get(it.facet)?.has(code) ? '' : ` (note: ${code} is not a ${it.facet} code seen in the package)`;
    if (code === it.value.code) return this.decide(it, 'accept', code, 'element', `accepted ${code}`);
    return this.decide(it, 'change', code, 'element', `changed to ${code}${note}`);
  }

  private advance(): void {
    this.history.push(this.pos);
    this.pos = this.firstUndecided(this.pos + 1);
    // skipped items stay open for a later session but are not shown again in this walk
    while (this.pos < this.items.length && this.skipped.has(this.pos)) this.pos = this.firstUndecided(this.pos + 1);
  }

  private decide(it: ReviewItem, action: XrdDecision['action'], code: string | null, scope: XrdDecision['scope'], text: string): PressResult {
    const sig = this.o.info?.(it.file, it.globalId)?.sig;
    const d: XrdDecision = {
      at: this.o.now().toISOString(), file: it.file, globalId: it.globalId, facet: it.facet, action, code, fields: {}, scope,
      ...(scope === 'signature' ? { signature: it.signature } : {}),
      note: null,
      ...(sig ? { sig } : {}),
    };
    // a new decision replaces the earlier one of the same item (after b); an element decision stays beside a signature one
    const k = decisionKey(d);
    this.decisions = this.decisions.filter((x) => decisionKey(x) !== k);
    if (scope === 'element') this.skipped.delete(this.pos);
    this.decisions.push(d);
    this.advance();
    return { kind: 'message', text: `${text[0]!.toUpperCase()}${text.slice(1)}.` };
  }
}

function describe(d: XrdDecision): string {
  const scope = d.scope === 'signature' ? ` for all of ${d.signature}` : '';
  if (d.action === 'accept') return `accepted ${d.code}${scope}`;
  if (d.action === 'change') return `changed to ${d.code}${scope}`;
  if (d.action === 'unsure') return 'unsure';
  return 'rejected';
}
