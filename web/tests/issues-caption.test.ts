// Captions next to pins: the text (number, identifier, tags, a chosen property, the title cut at 24 characters), the privacy rules (never a person
// unless a person property is picked on purpose, never a secret, an e-mail address or a private property), the layout (no overlaps, the lowest
// priority hidden when it is crowded) and that the plain-JavaScript twin that the exported pages run gives the same boxes.
import { describe, expect, it } from 'vitest';
import { CAPTION_JS, captionBeyondNumber, captionHeight, captionOn, captionPriority, captionText, captionWidth, captionWords, cutTitle, fieldValue, idOf, layoutCaptions, parseCaptionSpec, tagMayShow } from '../src/issues/issueCaption';
import type { CapItem } from '../src/issues/issueCaption';
import { readPrefs, normalizePrefs } from '../src/issues/captionPrefs';
import { topic } from './field-helpers-a';

const env = { isPrivate: (s: string, p: string) => s === 'Field' && p === 'Cost' };
const t = (over = {}, psets: Record<string, Record<string, string | number>> = {}) => topic({ title: 'Valve XV-1011 handwheel is seized and leaks', labels: ['wet', 'urgent'], ...over }, { psets } as never);

describe('the words of a spec', () => {
  it('parses number, id (serial, tag), tags, title and one property', () => {
    const s = parseCaptionSpec(['number', 'serial', 'labels', 'description', 'Field.Area'])!;
    expect(s).toMatchObject({ number: true, id: true, tags: true, title: true, field: 'Field.Area' });
    expect(captionWords(s)).toEqual(['number', 'id', 'tags', 'title', 'Field.Area']);
  });
  it('off, none and an empty list are no caption', () => {
    expect(parseCaptionSpec(['off'])).toBeNull();
    expect(parseCaptionSpec([])).toBeNull();
    expect(parseCaptionSpec(undefined)).toBeNull();
    expect(captionOn(null)).toBe(false);
  });
  it('a comma list works and two properties are refused', () => {
    expect(parseCaptionSpec('number, title')).toMatchObject({ number: true, title: true });
    expect(() => parseCaptionSpec(['Field.Area', 'Field.Crew'])).toThrow(/only one property/);
  });
});

describe('the text', () => {
  it('joins the parts with a dot: number, id, tags, property, title', () => {
    const topicA = t({ field: undefined }, { Field: { Area: 'North' } });
    (topicA as { field?: unknown }).field = { psets: { Field: { Area: 'North' } }, externalId: 'PUMP-01' };
    const c = captionText(topicA, 12, parseCaptionSpec(['number', 'id', 'tags', 'Field.Area', 'title']), env);
    expect(c).toBe('#12 · PUMP-01 · wet, urgent · North · Valve XV-1011 handwheel…');
  });
  it('cuts the title at 24 characters with an ellipsis and keeps short ones whole', () => {
    expect(cutTitle('Valve XV-1011 handwheel is seized', 24)).toHaveLength(24);
    expect(cutTitle('Valve XV-1011 handwheel is seized', 24).endsWith('…')).toBe(true);
    expect(cutTitle('Short', 24)).toBe('Short');
  });
  it('is empty when the spec says nothing this issue has', () => {
    expect(captionText(topic({ labels: [] }), 1, parseCaptionSpec(['tags']), env)).toBe('');
    expect(captionText(topic(), 1, null, env)).toBe('');
  });
  it('the identifier is the external id, else the tag of the element it is anchored to', () => {
    const a = topic({}, { externalId: 'RFI-7' } as never);
    expect(idOf(a)).toBe('RFI-7');
    const b = topic({}, { anchor: { tag: 'P-101' } } as never);
    expect(idOf(b)).toBe('P-101');
    expect(idOf(topic())).toBe('');
  });
});

describe('privacy', () => {
  it('never prints the assignee, the authors or the comment authors', () => {
    const a = topic({ assignedTo: 'ana@example.com', creationAuthor: 'Ana Garcia', title: 'Leak' });
    const c = captionText(a, 3, parseCaptionSpec(['number', 'id', 'tags', 'title']), env);
    expect(c).toBe('#3 · Leak');
  });
  it('drops labels that carry a person, a secret or an e-mail address', () => {
    expect(tagMayShow('wet')).toBe(true);
    expect(tagMayShow('assignee=Ana')).toBe(false);
    expect(tagMayShow('owner: Bo')).toBe(false);
    expect(tagMayShow('token=abc123')).toBe(false);
    expect(tagMayShow('ana@example.com')).toBe(false);
    expect(tagMayShow('  ')).toBe(false);
    const a = topic({ labels: ['wet', 'assignee=Ana', 'ana@example.com'] });
    expect(captionText(a, 1, parseCaptionSpec(['tags']), env)).toBe('wet');
  });
  it('a private property is never printed, a secret never, a person property only when picked', () => {
    const a = topic({}, { psets: { Field: { Cost: 1200, Area: 'North', Owner: 'Ana', api_key: 'xyz' } } } as never);
    expect(fieldValue(a, 'Field.Cost', env)).toBe('');
    expect(fieldValue(a, 'Field.Area', env)).toBe('North');
    expect(fieldValue(a, 'Field.api_key', env)).toBe('');
    expect(fieldValue(a, 'Field.Owner', env)).toBe('Ana');
    expect(captionText(a, 1, parseCaptionSpec(['number', 'title']), env)).not.toContain('Ana');
    expect(captionText(a, 1, parseCaptionSpec(['Field.Owner']), env)).toBe('Ana');
  });
  it('an e-mail address as an identifier is not printed', () => {
    expect(idOf(topic({}, { externalId: 'ana@example.com' } as never))).toBe('');
  });
});

describe('the layout', () => {
  const items = (pts: Array<[number, number]>, chars = 14): CapItem[] => pts.map(([x, y], i) => ({ id: i + 1, x, y, w: captionWidth(chars), h: captionHeight(), priority: 100 - i }));
  const hit = (a: [number, number, number, number], b: [number, number, number, number]): boolean => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
  const boxOf = (it: CapItem, p: { x: number; y: number }): [number, number, number, number] => [p.x, p.y, p.x + it.w, p.y + it.h];

  it('puts each label beside its pin, to the right when there is room', () => {
    const its = items([[100, 100]]);
    const r = layoutCaptions(its, { pinR: 11, width: 400, height: 300 });
    expect(r.hidden).toEqual([]);
    expect(r.placed[0]).toMatchObject({ id: 1, side: 'r' });
    expect(r.placed[0]!.x).toBeGreaterThan(100);
  });
  it('no two labels overlap and no label covers a pin', () => {
    const pts: Array<[number, number]> = [];
    for (let i = 0; i < 12; i++) pts.push([60 + (i % 4) * 70, 60 + Math.floor(i / 4) * 40]);
    const its = items(pts);
    const r = layoutCaptions(its, { pinR: 11, width: 420, height: 260 });
    const boxes = r.placed.map((p) => boxOf(its.find((i) => i.id === p.id)!, p));
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) expect(hit(boxes[i]!, boxes[j]!)).toBe(false);
    for (const [i, b] of boxes.entries()) for (const it of its) if (it.id !== r.placed[i]!.id) expect(hit(b, [it.x - 11, it.y - 11, it.x + 11, it.y + 11])).toBe(false);
    expect(r.placed.length + r.hidden.length).toBe(12);
  });
  it('hides the lower priority first when it is crowded, and keeps the selected one', () => {
    const its = items([[100, 100], [104, 102], [108, 104], [112, 100]]);
    its[3]!.priority = captionPriority({ selected: true, n: 4 });
    const r = layoutCaptions(its, { pinR: 11, width: 300, height: 200 });
    expect(r.placed.some((p) => p.id === 4)).toBe(true);
    expect(r.hidden.length).toBeGreaterThan(0);
    expect(r.hidden).not.toContain(4);
  });
  it('stays inside the view and honours the limit', () => {
    const its = items([[5, 5], [200, 100], [300, 100]]);
    const r = layoutCaptions(its, { pinR: 11, width: 400, height: 200, limit: 2 });
    expect(r.placed).toHaveLength(2);
    expect(r.hidden).toHaveLength(1);
    for (const p of r.placed) { const it = its.find((i) => i.id === p.id)!; expect(p.x).toBeGreaterThanOrEqual(0); expect(p.y).toBeGreaterThanOrEqual(0); expect(p.x + it.w).toBeLessThanOrEqual(400); }
  });
  it('priority: selected, then open, then urgent, then the lower number', () => {
    expect(captionPriority({ selected: true, n: 50 })).toBeGreaterThan(captionPriority({ open: true, priority: 'Critical', n: 1 }));
    expect(captionPriority({ open: true, n: 9 })).toBeGreaterThan(captionPriority({ open: false, priority: 'Critical', n: 1 }));
    expect(captionPriority({ open: true, priority: 'Critical', n: 9 })).toBeGreaterThan(captionPriority({ open: true, priority: 'Low', n: 1 }));
  });
  it('the ES5 twin that the exported pages run gives the same boxes', () => {
    const XCAP = new Function(`${CAPTION_JS}; return XCAP;`)() as { layout: typeof layoutCaptions; width: typeof captionWidth; height: typeof captionHeight };
    expect(XCAP.width(20)).toBe(captionWidth(20));
    expect(XCAP.height()).toBe(captionHeight());
    for (let seed = 1; seed <= 20; seed++) {
      let s = seed;
      const rnd = (): number => { s = (s * 16807) % 2147483647; return s / 2147483647; };
      const its: CapItem[] = Array.from({ length: 5 + (seed % 20) }, (_, i) => ({ id: i + 1, x: rnd() * 500, y: rnd() * 300, w: captionWidth(6 + Math.floor(rnd() * 20)), h: captionHeight(), priority: Math.floor(rnd() * 5) }));
      const o = { pinR: 11, width: 500, height: 300, ...(seed % 3 === 0 ? { limit: 7 } : {}) };
      expect(JSON.parse(JSON.stringify(XCAP.layout(its, o)))).toEqual(layoutCaptions(its, o));
    }
  });
});

describe('the remembered words', () => {
  it('normalizes what is stored and keeps only plain words', () => {
    const n = normalizePrefs({ on: true, words: ['number', 'title', 'Field.Area'] });
    expect(n.on).toBe(true);
    expect(captionWords(n.spec)).toEqual(['number', 'title', 'Field.Area']);
    expect(normalizePrefs('junk').on).toBe(false);
    expect(normalizePrefs({ on: true, words: ['<script>alert(1)</script>'] }).on).toBe(false);
    expect(readPrefs(null).on).toBe(false);
  });
  it('reads from storage and survives a broken value', () => {
    expect(readPrefs({ getItem: (k) => (k === 'xray.s.issues.captions.on' ? 'true' : k === 'xray.s.issues.captions.words' ? '["id"]' : null), setItem: () => undefined }).on).toBe(true);
    expect(readPrefs({ getItem: () => '{not json', setItem: () => undefined }).on).toBe(false);
  });
});

describe('a caption that only repeats the pin number', () => {
  it('says nothing more than the pin when it is just the number', () => {
    expect(captionBeyondNumber('#2', 2)).toBe(false);
    expect(captionBeyondNumber('#2 · #2', 2)).toBe(false);
    expect(captionBeyondNumber('', 2)).toBe(false);
  });
  it('keeps a caption that carries other text, with or without the number', () => {
    expect(captionBeyondNumber('#2 · PUMP-01', 2)).toBe(true);
    expect(captionBeyondNumber('PUMP-01', 2)).toBe(true);
    expect(captionBeyondNumber('#3', 2)).toBe(true);
  });
});
