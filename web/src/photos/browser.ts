// The browser side of photo processing: the codec (createImageBitmap + canvas), the flattened copy (picture + markup as one JPEG), and a
// smaller copy for an exported page. Pure functions over bytes; no state. The decode runs off the main thread inside the browser
// (createImageBitmap); the draw and encode steps are short, so no worker of our own (see docs-features/issues.md, Photos).

import { drawMarkup } from './draw';
import { orientMatrix } from './process';
import type { Decoded, PhotoCodec } from './process';
import type { PhotoShape } from './model';
import { PHOTO_PAGE_SIDE, PHOTO_QUALITY } from './model';
import { fitSize } from './process';

type Surface = { canvas: HTMLCanvasElement | OffscreenCanvas; g: CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D };

function surface(w: number, h: number): Surface {
  if (typeof OffscreenCanvas !== 'undefined') {
    const canvas = new OffscreenCanvas(w, h);
    const g = canvas.getContext('2d');
    if (g) return { canvas, g };
  }
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const g = canvas.getContext('2d');
  if (!g) throw new Error('No 2D canvas here.');
  return { canvas, g };
}

async function jpegOf(s: Surface, quality: number): Promise<Uint8Array> {
  const c = s.canvas;
  const blob = 'convertToBlob' in c
    ? await c.convertToBlob({ type: 'image/jpeg', quality })
    : await new Promise<Blob | null>((res) => (c as HTMLCanvasElement).toBlob(res, 'image/jpeg', quality));
  if (!blob) throw new Error('The picture could not be encoded.');
  return new Uint8Array(await blob.arrayBuffer());
}

const blobOf = (bytes: Uint8Array, mime: string): Blob => new Blob([bytes as Uint8Array<ArrayBuffer>], { type: mime });

async function bitmapOf(bytes: Uint8Array, mime: string, orient: 'from-image' | 'none'): Promise<ImageBitmap> {
  try { return await createImageBitmap(blobOf(bytes, mime), { imageOrientation: orient }); } catch { return createImageBitmap(blobOf(bytes, mime)); }
}

/** Fill under any transparent pixel (a pasted PNG), then draw. */
function paint(s: Surface, src: CanvasImageSource, w: number, h: number, m?: [number, number, number, number, number, number], sw?: number, sh?: number): void {
  s.g.fillStyle = '#ffffff';
  s.g.fillRect(0, 0, w, h);
  s.g.imageSmoothingQuality = 'high';
  if (m && sw !== undefined && sh !== undefined) {
    // draw the unturned picture through the orientation, scaled into the w x h result
    const turned = m[1] !== 0 || m[2] !== 0 ? [sh, sw] : [sw, sh];
    s.g.save();
    s.g.scale(w / turned[0]!, h / turned[1]!);
    s.g.transform(...m);
    s.g.drawImage(src, 0, 0);
    s.g.restore();
  } else s.g.drawImage(src, 0, 0, w, h);
}

/** The codec: createImageBitmap with the orientation of the file honoured. If the browser handed back an unturned picture for a turned file, it is turned here. */
export const browserCodec: PhotoCodec = {
  async decode(bytes, orientation, size): Promise<Decoded> {
    const mime = bytes[0] === 0x89 ? 'image/png' : 'image/jpeg';
    const bmp = await bitmapOf(bytes, mime, 'from-image');
    // a quarter turn that the browser did not apply shows as the file's own width and height
    const turnedByBrowser = !(orientation >= 5 && size && bmp.width === size.width && bmp.height === size.height && size.width !== size.height);
    const manual = orientation > 1 && !turnedByBrowser ? orientMatrix(orientation, bmp.width, bmp.height) : undefined;
    const width = manual && orientation >= 5 ? bmp.height : bmp.width;
    const height = manual && orientation >= 5 ? bmp.width : bmp.height;
    return {
      width,
      height,
      async encode(w, h, q): Promise<Uint8Array> {
        const s = surface(w, h);
        paint(s, bmp, w, h, manual, bmp.width, bmp.height);
        return jpegOf(s, q);
      },
      close: () => bmp.close?.(),
    };
  },
};

/** The picture with its marks burned in, as a JPEG (the thumbnail, the BCF file, the report and the viewer's flat view). */
export async function flattenJpeg(base: Uint8Array, shapes: readonly PhotoShape[] | undefined, o: { maxSide?: number; quality?: number; mime?: string } = {}): Promise<Uint8Array> {
  const bmp = await bitmapOf(base, o.mime ?? 'image/jpeg', 'none');
  try {
    const f = fitSize(bmp.width, bmp.height, o.maxSide ?? Math.max(bmp.width, bmp.height));
    const s = surface(f.width, f.height);
    paint(s, bmp, f.width, f.height);
    drawMarkup(s.g, shapes, f.width, f.height);
    return await jpegOf(s, o.quality ?? PHOTO_QUALITY);
  } finally {
    bmp.close?.();
  }
}

/** The picture at most `maxSide` px on the long side, marks burned in. For a page that is exported (1024) or the report. */
export const smallJpeg = (base: Uint8Array, shapes: readonly PhotoShape[] | undefined, maxSide = PHOTO_PAGE_SIDE, quality = 0.78): Promise<Uint8Array> => flattenJpeg(base, shapes, { maxSide, quality });

/** The pixel size of image bytes, or null when the browser cannot read them. */
export async function imageSize(bytes: Uint8Array, mime: string): Promise<{ width: number; height: number } | null> {
  try {
    const b = await createImageBitmap(blobOf(bytes, mime));
    const r = { width: b.width, height: b.height };
    b.close?.();
    return r;
  } catch { return null; }
}
