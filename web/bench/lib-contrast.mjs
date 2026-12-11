// Text contrast audit for an open page (shared by bench/smoke-field-marks.mjs). Walks every visible element that owns text, takes its colour
// (CSS `color`, or `fill` for SVG text), composites it over the effective background (the first opaque background found walking up; for SVG text the
// circle or the plan background under it) and measures the WCAG contrast ratio. Body text (the page text colour) needs 7:1, any other text 4.5:1;
// disabled controls are skipped. Returns { rows, failures, worst }; rows are sorted worst first.
export const BODY_MIN = 7;
export const MUTED_MIN = 4.5;

export async function auditContrast(page) {
  return page.evaluate(({ BODY_MIN, MUTED_MIN }) => {
    const parse = (s) => { const m = /rgba?\(([^)]+)\)/.exec(s || ''); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
    const over = (f, b) => ({ r: f.r * f.a + b.r * (1 - f.a), g: f.g * f.a + b.g * (1 - f.a), b: f.b * f.a + b.b * (1 - f.a), a: 1 });
    const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
    const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    const hex = (c) => '#' + [c.r, c.g, c.b].map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');
    const bodyColor = parse(getComputedStyle(document.body).color);
    const isBody = (c) => bodyColor && Math.abs(c.r - bodyColor.r) + Math.abs(c.g - bodyColor.g) + Math.abs(c.b - bodyColor.b) < 12;
    const visible = (el) => {
      for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const s = getComputedStyle(e); if (s.display === 'none' || s.visibility === 'hidden' || Number(s.opacity) === 0) return false; }
      const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight;
    };
    const htmlBg = (el) => {
      let acc = null; // translucent layers collected on the way up, composited at the end
      const layers = [];
      for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
        const c = parse(getComputedStyle(e).backgroundColor);
        if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; }
      }
      let base = { r: 255, g: 255, b: 255, a: 1 };
      for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i], base);
      return base;
    };
    const svgBg = (el) => {
      const cs = [...el.parentElement.querySelectorAll(':scope > circle:not(.xo-ring):not(.xo-ring0)')].filter((c) => { const f = parse(getComputedStyle(c).fill); return f && f.a > 0; });
      if (cs.length) return over(parse(getComputedStyle(cs[cs.length - 1]).fill), htmlBg(el.closest('svg')));
      const svg = el.closest('svg'); const bg = svg && svg.querySelector('.xo-bg');
      if (bg) { const f = parse(getComputedStyle(bg).fill); if (f && f.a > 0) return over(f, htmlBg(svg)); }
      return htmlBg(svg || el);
    };
    const rows = [];
    const all = document.body.querySelectorAll('*');
    for (const el of all) {
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'TITLE', 'OPTION'].includes(el.tagName)) continue;
      const own = [...el.childNodes].filter((n) => n.nodeType === 3 && n.nodeValue.trim()).map((n) => n.nodeValue.trim()).join(' ');
      if (!own) continue;
      if (el.disabled || el.closest('[disabled]')) continue;
      if (!visible(el)) continue;
      const cs = getComputedStyle(el);
      const svg = el instanceof SVGElement;
      let fg = parse(svg ? cs.fill : cs.color); if (!fg) continue;
      let bg = svg ? svgBg(el) : htmlBg(el);
      // opacity of the element and its ancestors dims the text towards the background
      let op = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) op *= Number(getComputedStyle(e).opacity);
      fg = over({ ...fg, a: fg.a * op }, bg);
      const r = ratio(fg, bg);
      const min = isBody(parse(svg ? cs.fill : cs.color)) ? BODY_MIN : MUTED_MIN;
      const path = (() => { const p = []; for (let e = el; e && p.length < 3; e = e.parentElement) p.push(e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + ((e.getAttribute('class') || '') ? '.' + e.getAttribute('class').trim().split(/\s+/).slice(0, 2).join('.') : '')); return p.join(' < '); })();
      rows.push({ text: own.slice(0, 40), ratio: Math.round(r * 100) / 100, min, fg: hex(fg), bg: hex(bg), path, ok: r >= min });
    }
    rows.sort((a, b) => a.ratio / a.min - b.ratio / b.min);
    return { rows, failures: rows.filter((r) => !r.ok), worst: rows[0] ?? null };
  }, { BODY_MIN, MUTED_MIN });
}

export function formatAudit(label, a, n = 8) {
  const lines = [`${label}: ${a.rows.length} texts, ${a.failures.length} below threshold`];
  for (const r of a.rows.slice(0, n)) lines.push(`    ${r.ratio.toFixed(2)} (min ${r.min}) ${r.fg} on ${r.bg} "${r.text}" ${r.path}`);
  return lines.join('\n');
}
