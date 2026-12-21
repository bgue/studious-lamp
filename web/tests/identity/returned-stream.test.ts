// The chunked reader of a returned IFC gives exactly what the whole-text reader gives, at any chunk size, and does not hold the text.
import { describe, expect, it } from 'vitest';
import { parseReturnedIfc, parseReturnedIfcStream } from '../../src/identity/returned';
import type { ReturnedStreamStats } from '../../src/identity/returned';
import { encodeString } from '../../src/ifcsave/stepText';

const G = (n: number): string => `${String(n).padStart(2, '0')}abcdefghijklmnopqrst`.slice(0, 22);
const enc = new TextEncoder();

/** An element with XR_Identity and a reference, one with rebar members, strings with `;`, `/*`, quotes, escapes and astral characters. */
function sample(): string {
  const tricky = encodeString("D-äö ; /* not a comment */ 'q' \\ \u{1F600}");
  return [
    'ISO-10303-21;', 'HEADER;', "FILE_DESCRIPTION(('x;y'),'2;1');", 'ENDSEC;', 'DATA;',
    '/* a comment; with a semicolon */',
    `#1=IFCWALL('${G(1)}',$,'W1',$,$,$,$,$);`,
    `#2=IFCPROPERTYSINGLEVALUE('Uid',$,IFCIDENTIFIER('XU-1'),$);`,
    `#3=IFCPROPERTYSINGLEVALUE('ExportId',$,IFCIDENTIFIER('XE1-AAAA'),$);`,
    `#4=IFCPROPERTYSINGLEVALUE('Reference',$,IFCLABEL('${tricky}'),$);`,
    "#5=IFCPROPERTYSET('p5',$,'XR_Identity',$,(#2,#3));",
    "#6=IFCPROPERTYSET('p6',$,'Pset_Rebar',$,(#4));",
    '#7=IFCRELDEFINESBYPROPERTIES(\'r7\',$,$,$,(#1),#5);',
    '#8 = IFCRELDEFINESBYPROPERTIES ( \'r8\' , $ , $ , $ , ( #1 ) , #6 ) ;',
    `#10=IFCSLAB('${G(10)}',$,'S1',$,$,$,$,$);`,
    "#11=IFCREINFORCINGBAR('b11',$,'bar',$,$,$,$,'T1');",
    "#12=IFCREINFORCINGBAR('b12',$,'bar',$,$,$,$,'T2');",
    '#13=IFCRELAGGREGATES(\'a13\',$,$,$,#10,(#11,#12));',
    `#14=IFCPROPERTYSINGLEVALUE('Uid',$,IFCIDENTIFIER('XU-2'),$);`,
    "#15=IFCPROPERTYSET('p15',$,'XR_Identity',$,(#14));",
    "#16=IFCRELDEFINESBYPROPERTIES('r16',$,$,$,(#10),#15);",
    "#20=IFCCARTESIANPOINT((0.,0.,0.)); /* trailing */ #21=IFCSTUFF('it''s; /* here */',$);",
    '/* unfinished', 'comment ; */',
    `#30=IFCDOOR('${G(30)}',$,'/* nope`.replace('/* nope', "x'"), '$,$,$,$,$);',
    'ENDSEC;', 'END-ISO-10303-21;', '',
  ].join('\n');
}

async function* chunked(bytes: Uint8Array, size: number): AsyncGenerator<Uint8Array> {
  for (let i = 0; i < bytes.length; i += size) yield bytes.slice(i, i + size);
}

describe('parseReturnedIfcStream', () => {
  const text = sample();
  const bytes = enc.encode(text);
  const expected = parseReturnedIfc(text, { source: 'r.ifc' });

  it('the sample reads rows through both properties and members', () => {
    expect(expected.rows.map((r) => r.uid)).toEqual(['XU-1', 'XU-2']);
    expect(expected.rows[0]!.detail).toContain('\u{1F600}');
    expect(expected.rows[1]!.detail).toContain('2 bar members');
  });

  it.each([1, 2, 3, 7, 16, 64, 1000, 1 << 20])('matches the whole-text reader at chunk size %i', async (size) => {
    expect(await parseReturnedIfcStream(chunked(bytes, size), { source: 'r.ifc' })).toEqual(expected);
  });

  it('matches from a Blob, a ReadableStream and string chunks', async () => {
    expect(await parseReturnedIfcStream(new Blob([bytes]), { source: 'r.ifc' })).toEqual(expected);
    const rs = new ReadableStream<Uint8Array>({ start(c) { for (let i = 0; i < bytes.length; i += 5) c.enqueue(bytes.slice(i, i + 5)); c.close(); } });
    expect(await parseReturnedIfcStream(rs, { source: 'r.ifc' })).toEqual(expected);
    expect(await parseReturnedIfcStream(text.match(/[\s\S]{1,9}/g)!, { source: 'r.ifc' })).toEqual(expected);
  });

  it('a cut inside every byte of the sample gives the same rows (two chunks)', async () => {
    for (let cut = 1; cut < bytes.length; cut++) {
      const r = await parseReturnedIfcStream([bytes.slice(0, cut), bytes.slice(cut)], { source: 'r.ifc' });
      if (JSON.stringify(r) !== JSON.stringify(expected)) throw new Error(`differs when cut at ${cut}`);
    }
  });

  it('honours custom reference names and an empty file', async () => {
    const o = { referenceNames: ['Pset_Rebar.Reference'] };
    expect(await parseReturnedIfcStream(chunked(bytes, 7), o)).toEqual(parseReturnedIfc(text, o));
    expect(await parseReturnedIfcStream(chunked(new Uint8Array(0), 7))).toEqual(parseReturnedIfc(''));
  });
});

describe('a large returned file is not held as text', () => {
  it('reads about 200 MB generated on the fly, keeping a bounded part of it', async () => {
    const CHUNK = 1_000_003;
    const TOTAL = 200 * 1024 * 1024;
    const filler = enc.encode(Array.from({ length: 2000 }, (_, i) => `#${900000 + i}=IFCCARTESIANPOINT((${i}.,0.,0.)); /* c;${i} */`).join('\n') + '\n');
    const element = (n: number): Uint8Array => enc.encode([
      `#${n * 10 + 1}=IFCWALL('${G(n % 90 + 10)}',$,'W',$,$,$,$,$);`,
      `#${n * 10 + 2}=IFCPROPERTYSINGLEVALUE('Uid',$,IFCIDENTIFIER('U-${n}'),$);`,
      `#${n * 10 + 3}=IFCPROPERTYSINGLEVALUE('Reference',$,IFCLABEL('D-${n}'),$);`,
      `#${n * 10 + 4}=IFCPROPERTYSET('p',$,'XR_Identity',$,(#${n * 10 + 2},#${n * 10 + 3}));`,
      `#${n * 10 + 5}=IFCRELDEFINESBYPROPERTIES('r',$,$,$,(#${n * 10 + 1}),#${n * 10 + 4});`, '',
    ].join('\n'));
    const ELEMENTS = 400;
    // a virtual file: header, filler with an element every so often, footer; handed out in odd-sized chunks, one at a time
    const pieces = function* (): Generator<Uint8Array> {
      yield enc.encode('ISO-10303-21;\nDATA;\n');
      let made = 0, n = 0;
      const every = Math.floor(TOTAL / filler.length / ELEMENTS);
      for (let f = 0; made < TOTAL; f++) {
        yield filler; made += filler.length;
        if (f % every === 0 && n < ELEMENTS) { const e = element(++n); yield e; made += e.length; }
      }
      yield enc.encode('ENDSEC;\nEND-ISO-10303-21;\n');
    };
    let produced = 0, consumed = 0, maxAhead = 0, total = 0;
    async function* source(): AsyncGenerator<Uint8Array> {
      const buf = new Uint8Array(CHUNK);
      let fill = 0;
      for (const p of pieces()) {
        for (let at = 0; at < p.length; ) {
          const take = Math.min(CHUNK - fill, p.length - at);
          buf.set(p.subarray(at, at + take), fill); fill += take; at += take;
          if (fill === CHUNK) { produced++; total += fill; maxAhead = Math.max(maxAhead, produced - consumed); yield buf.slice(); fill = 0; consumed++; }
        }
      }
      if (fill) { total += fill; produced++; yield buf.slice(0, fill); consumed++; }
    }
    const stats: ReturnedStreamStats = { chunks: 0, bytes: 0, statements: 0, kept: 0, maxHeldBytes: 0 };
    const r = await parseReturnedIfcStream(source(), { stats });
    expect(total).toBeGreaterThanOrEqual(TOTAL);
    expect(stats.bytes).toBe(total);
    expect(r.rows.length).toBe(ELEMENTS);
    expect(r.rows[0]).toMatchObject({ uid: 'U-1', detail: 'D-1' });
    expect(r.rows[ELEMENTS - 1]!.uid).toBe(`U-${ELEMENTS}`);
    expect(stats.chunks).toBeGreaterThan(190);
    // the reader pulls one chunk at a time, and the bytes it holds for unfinished statements stay tiny against the file
    expect(maxAhead).toBeLessThanOrEqual(1);
    expect(stats.maxHeldBytes).toBeLessThan(64 * 1024);
    expect(stats.kept).toBeLessThan(ELEMENTS * 6);
    // ~3.5 s of CPU alone, well over the 5 s default on a loaded machine: the checks are counts, so only the time limit is generous
  }, 120_000);
});
