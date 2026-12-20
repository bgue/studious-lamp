// What the smokes read of an exported issue page now that the page's scripts take their data from the public block `xray-issues`
// (src/issues/overheadPayload.ts): the block, and the old shape of the private `xo-geo` block rebuilt from it (T, north, pins).
const unesc = (s) => s.replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
const CLOSED = /^(resolved|closed|done|solved|completed|rejected|cancel+ed|fixed|verified)$/i;
const RANK = [[/^(critical|blocker|urgent|emergency|p0|1)$/, 0], [/^(high|major|p1|2)$/, 1], [/^(medium|normal|moderate|minor|p2|3)$/, 2], [/^(low|trivial|p3|4)$/, 3]];

export const blockOf = (html) => JSON.parse(/<script type="application\/json" id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)[1]);
export const priorityRank = (s) => { const t = String(s ?? '').trim().toLowerCase(); for (const [re, r] of RANK) if (re.test(t)) return r; return 9; };

/** The old `xo-geo` of a live page: its settings, `T` and `north` from the block's georeference, and one entry per issue as the page's script builds them. */
export function geoOf(html) {
  const cfg = JSON.parse(/<script type="application\/json" id="xo-geo">([\s\S]*?)<\/script>/.exec(html)[1]);
  const b = blockOf(html);
  const g = b.frame.georef;
  const pinAttr = (n, a) => { const m = new RegExp(`id="xo-p${n}"[^>]*? ${a}="([^"]*)"`).exec(html); return m ? unesc(m[1]) : undefined; };
  return {
    ...cfg,
    T: { lat: g.lat, lon: g.lon, rot: g.rotation, sc: g.scale, sx: g.shift[0], sy: g.shift[1] },
    north: g.rotation,
    pins: b.issues.map((i) => ({ n: i.n, g: i.guid, s: i.status, x: i.position.x, y: i.position.y, lat: i.lat, lon: i.lon, o: CLOSED.test(i.status.trim()) ? 0 : 1, p: priorityRank(i.priority), t: i.title, c: pinAttr(i.n, 'data-c'), ...(i.level ? { lv: i.level } : {}), ...(pinAttr(i.n, 'data-cap') !== undefined ? { cap: pinAttr(i.n, 'data-cap') } : {}) })),
  };
}
