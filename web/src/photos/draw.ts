// Draws the vector markup of a photo onto a 2D canvas context (the full-screen editor, the viewer, the flattened copy for the thumbnail,
// the BCF file, the report and the HTML page all use this one function). Shapes are fractions of the picture; line widths and text
// sizes scale with the long side, so the marks look the same at any size.

import type { PhotoShape } from './model';

type Ctx = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

/** Line width in pixels for a picture of this size (about 0.6% of the long side, at least 3). */
export const strokeOf = (w: number, h: number): number => Math.max(3, Math.round(Math.max(w, h) * 0.006));
export const fontOf = (w: number, h: number): number => Math.max(14, Math.round(Math.max(w, h) * 0.034));

export function drawShape(g: Ctx, s: PhotoShape, w: number, h: number): void {
  const lw = strokeOf(w, h);
  const px = (p: [number, number]): [number, number] => [p[0] * w, p[1] * h];
  g.save();
  g.lineWidth = lw;
  g.lineCap = 'round';
  g.lineJoin = 'round';
  g.strokeStyle = s.colour;
  g.fillStyle = s.colour;
  if (s.kind === 'arrow' && s.points.length >= 2) {
    const [x0, y0] = px(s.points[0]!);
    const [x1, y1] = px(s.points[1]!);
    const a = Math.atan2(y1 - y0, x1 - x0);
    const head = Math.max(lw * 4.5, 14);
    g.beginPath();
    g.moveTo(x0, y0);
    g.lineTo(x1 - Math.cos(a) * head * 0.6, y1 - Math.sin(a) * head * 0.6);
    g.stroke();
    g.beginPath();
    g.moveTo(x1, y1);
    g.lineTo(x1 - head * Math.cos(a - 0.45), y1 - head * Math.sin(a - 0.45));
    g.lineTo(x1 - head * Math.cos(a + 0.45), y1 - head * Math.sin(a + 0.45));
    g.closePath();
    g.fill();
  } else if (s.kind === 'circle' && s.points.length >= 2) {
    const [cx, cy] = px(s.points[0]!);
    const [rx, ry] = px(s.points[1]!);
    g.beginPath();
    g.arc(cx, cy, Math.max(2, Math.hypot(rx - cx, ry - cy)), 0, Math.PI * 2);
    g.stroke();
  } else if (s.kind === 'pen' && s.points.length >= 2) {
    g.beginPath();
    s.points.forEach((p, i) => { const [x, y] = px(p); if (i === 0) g.moveTo(x, y); else g.lineTo(x, y); });
    g.stroke();
  } else if (s.kind === 'text' && s.text && s.points.length >= 1) {
    const [x, y] = px(s.points[0]!);
    const size = fontOf(w, h);
    g.font = `700 ${size}px system-ui, sans-serif`;
    g.textBaseline = 'middle';
    g.lineWidth = Math.max(3, size * 0.18);
    g.strokeStyle = s.colour.toLowerCase() === '#111111' ? '#ffffff' : '#111111';
    g.strokeText(s.text, x, y);
    g.fillText(s.text, x, y);
  }
  g.restore();
}

export function drawMarkup(g: Ctx, shapes: readonly PhotoShape[] | undefined, w: number, h: number): void {
  for (const s of shapes ?? []) drawShape(g, s, w, h);
}
