// A photo taken or chosen on site: drawn again on a canvas at most 1,600 px on the long side and written as a JPEG. A canvas keeps only pixels,
// so no EXIF (no GPS stamp, no device name, no time) can leave the phone in it. Orientation is applied while decoding.

import { fitSize } from './marks';

async function decode(file: Blob): Promise<{ src: CanvasImageSource; w: number; h: number; done(): void }> {
  if (typeof createImageBitmap === 'function') {
    try {
      const b = await createImageBitmap(file, { imageOrientation: 'from-image' });
      return { src: b, w: b.width, h: b.height, done: () => b.close() };
    } catch { /* fall back to an image element */ }
  }
  const url = URL.createObjectURL(file);
  const img = new Image();
  await new Promise<void>((res, rej) => { img.onload = () => res(); img.onerror = () => rej(new Error('This picture could not be read.')); img.src = url; });
  return { src: img, w: img.naturalWidth, h: img.naturalHeight, done: () => URL.revokeObjectURL(url) };
}

function toBlob(c: HTMLCanvasElement, q: number): Promise<Blob> {
  return new Promise((res, rej) => c.toBlob((b) => (b ? res(b) : rej(new Error('This picture could not be saved.'))), 'image/jpeg', q));
}

export async function reencode(file: Blob, max = 1600, quality = 0.82): Promise<{ bytes: ArrayBuffer; w: number; h: number }> {
  const d = await decode(file);
  try {
    const { w, h } = fitSize(d.w, d.h, max);
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    const g = c.getContext('2d');
    if (!g) throw new Error('This device cannot draw pictures.');
    g.fillStyle = '#fff';
    g.fillRect(0, 0, w, h);
    g.drawImage(d.src, 0, 0, w, h);
    const b = await toBlob(c, quality);
    return { bytes: await b.arrayBuffer(), w, h };
  } finally { d.done(); }
}

/** A small data: URL of JPEG bytes for the sheet (the page's CSP allows data: images only). */
export async function thumb(bytes: ArrayBuffer, side = 96): Promise<string> {
  const d = await decode(new Blob([bytes], { type: 'image/jpeg' }));
  try {
    const { w, h } = fitSize(d.w, d.h, side);
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    c.getContext('2d')?.drawImage(d.src, 0, 0, w, h);
    return c.toDataURL('image/jpeg', 0.7);
  } finally { d.done(); }
}
