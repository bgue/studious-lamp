// Overhead HTML with 3D pictures: the picture settings and the estimates of the export dialog, pure (tests/issues-split.test.ts). The viewer renders the
// pictures (overheadShotsUi.ts). A file has no size limit: the pictures are always drawn at the settings below, and the dialog's size and time are information.

/** Per-issue pictures are on by default up to this many issues (when the option is offered at all). */
export const SHOTS_DEFAULT_MAX = 60;

export interface ShotSettings { w: number; h: number; quality: number; mime: 'image/webp' | 'image/jpeg' }

/** The per-issue close-ups: always drawn at this size and quality. There is no size limit on a file, so nothing steps them down. */
export const SHOT_SETTINGS: ShotSettings = { w: 960, h: 600, quality: 0.74, mime: 'image/webp' };

/** The picture of the whole region (rendered once, at this size and quality). */
export const AREA_SETTINGS: ShotSettings = { w: 1280, h: 800, quality: 0.8, mime: 'image/webp' };

/** Bytes per pixel of a render of a model at a quality, until a real one is measured (a line drawing of flat colours is cheap). */
export const bytesPerPixel = (quality: number): number => 0.05 + 0.5 * quality * quality;

/** base64 text is 4/3 of the bytes. */
export const base64Size = (bytes: number): number => Math.ceil(bytes / 3) * 4;

export function estimateShot(s: ShotSettings, bpp: number | null = null): number {
  return base64Size(s.w * s.h * (bpp ?? bytesPerPixel(s.quality)));
}

/** The sizes the dialog shows. */
export function sizeText(bytes: number): string {
  return bytes >= 1024 * 1024 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

// ---------------------------------------------------------------- the estimates of the export dialog
// Fitted to the measured exports of docs/design/field-export-review.md section 0 (fzk-haus 3 issues, a building with 20, process-plant with 20 and 60)
// and meant to be within 30% of the real file: the dialog says "about 1.5 MB, about 30 s" before anything is drawn. Sizes are bytes in the file
// (pictures as base64 text), `elements` is the element count of the model, and the times are for a desktop browser.

/** The page's script and style, the title block and the legend. */
export const PAGE_BASE_BYTES = 101_000;
/** The extra script of a page that carries 3D pictures. */
export const PICTURES_SCRIPT_BYTES = 35_000;
/** The data of one issue on a page (its row and its panel). */
export const ISSUE_PAGE_BYTES = 650;
/** One photo on a page: a flattened JPEG of at most 1024 px, as base64. */
export const PHOTO_PAGE_BYTES = 90_000;
/** The plan as SVG, from the elements the model has. */
export const planSvgBytes = (elements: number): number => Math.round(2000 + 71 * elements);
/** One per-issue picture: 960 x 600 WebP as base64. A plain model compresses better than a busy plant (measured on a house and on the plant: 1.38 to 1.49 times a 640 x 400 one). */
export const shotPageBytes = (elements: number): number => Math.round((6300 + 13.85 * elements) * 1.45);
/** The overview picture of the area (1280 x 800). */
export const areaPageBytes = (elements: number): number => Math.round(20_200 + 23 * elements);
/** Seconds to draw one picture, and the fixed time of one export. */
export const pictureSeconds = (elements: number): number => 0.3 + 0.00035 * elements;
/** One sheet of the PDF, with its model view. */
export const pdfSheetBytes = (elements: number): number => Math.round(20_000 + 24 * elements);
export const PDF_BASE_BYTES = 15_000;

/** "30 s", "about 2 min" in the words of the dialog: rounded so that it does not claim more than it knows. */
export function secondsText(s: number): string {
  if (s < 1) return 'under 1 s';
  if (s < 10) return `${Math.round(s)} s`;
  if (s < 100) return `${Math.round(s / 5) * 5} s`;
  return `${Math.round(s / 30) / 2} min`;
}

// ---------------------------------------------------------------- the interactive 3D model (docs/design/field-export-review.md section 5)

/** The viewer code of the interactive 3D (three.js renderer and OrbitControls, gzip, base64): measured on the build, tests/field-model3d.test.ts keeps it honest. */
export const MODEL3D_PAGE_BYTES = 188_000;
/** What the estimate of the dialog knows of the model: the triangles of the whole model, the plan area it covers (m2) and its storeys. */
export interface Model3dFacts { triangles?: number; area?: number; storeys?: number; elements?: number }
/** Bytes of text per triangle of the packed model (measured on the process plant and the house; the best case is about 5 bytes of gzip, base64 adds a third). */
export const MODEL3D_BYTES_PER_TRIANGLE = 7;

/** The triangles the model will have: the share of the model within `radius` of `issues` pins, on one level of its storeys, under the budget of 150,000. */
export function model3dTriangles(f: Model3dFacts, issues: number, radius: number): number {
  const total = f.triangles ?? 0;
  if (!total) return 0;
  const area = Math.max(f.area ?? 0, 1);
  const share = Math.min(1, (issues * Math.PI * radius * radius) / area);
  const level = 1 / Math.max(1, f.storeys ?? 1);
  return Math.min(150_000, Math.round(total * Math.min(1, share * Math.max(level, 0.5) * 1.5)));
}

/** What the interactive 3D adds to the page: the viewer code and the packed model. */
export function model3dBytes(f: Model3dFacts, issues: number, radius: number): number {
  return MODEL3D_PAGE_BYTES + Math.round(model3dTriangles(f, issues, radius) * MODEL3D_BYTES_PER_TRIANGLE) + 2_000;
}
