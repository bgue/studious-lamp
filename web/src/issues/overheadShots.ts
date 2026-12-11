// Overhead HTML with 3D pictures: the size budget and the settings ladder, pure (tests/issues-split.test.ts). The viewer renders the pictures
// (overheadShotsUi.ts); this decides how big and how compressed they may be so that the file stays small enough to send.
//
//   - the area picture: one render of the region from a 3/4 view (or the current view), with the plan the file stays under ~1.5 MB;
//   - a picture per issue (optional, off by default): ~640 x 400, the whole file under ~4 MB for 60 issues; quality then size go down to fit.

export const AREA_BUDGET = 1.5 * 1024 * 1024;
export const SHOTS_BUDGET = 4 * 1024 * 1024;
/** A page with the interactive 3D model (the model, the viewer code and the pictures) stays under this: the pictures step down the ladder to fit. */
export const PAGE_BUDGET_3D = 2.5 * 1024 * 1024;
/** Per-issue pictures are on by default up to this many issues (when the option is offered at all). */
export const SHOTS_DEFAULT_MAX = 60;

export interface ShotSettings { w: number; h: number; quality: number; mime: 'image/webp' | 'image/jpeg' }

/** From best to smallest. The first entry that fits is used. */
export const SHOT_LADDER: readonly ShotSettings[] = [
  { w: 960, h: 600, quality: 0.74, mime: 'image/webp' },
  { w: 960, h: 600, quality: 0.62, mime: 'image/webp' },
  { w: 640, h: 400, quality: 0.78, mime: 'image/webp' },
  { w: 640, h: 400, quality: 0.66, mime: 'image/webp' },
  { w: 560, h: 350, quality: 0.6, mime: 'image/webp' },
  { w: 480, h: 300, quality: 0.55, mime: 'image/webp' },
  { w: 400, h: 250, quality: 0.5, mime: 'image/webp' },
  { w: 320, h: 200, quality: 0.45, mime: 'image/webp' },
];

/** Pictures are drawn at 960 x 600 up to this many issues; above it the ladder starts at 640 x 400. */
export const LARGE_SHOTS_MAX = 20;
/** The first step of the ladder for `count` pictures. */
export const firstStep = (count: number): number => (count <= LARGE_SHOTS_MAX ? 0 : SHOT_LADDER.findIndex((s) => s.w <= 640));

/** The picture of the whole region: the first that fits is used (the picture is rendered once at the largest size and scaled down to the others). */
export const AREA_LADDER: readonly ShotSettings[] = [
  { w: 1280, h: 800, quality: 0.8, mime: 'image/webp' },
  { w: 1280, h: 800, quality: 0.66, mime: 'image/webp' },
  { w: 1024, h: 640, quality: 0.6, mime: 'image/webp' },
  { w: 800, h: 500, quality: 0.55, mime: 'image/webp' },
  { w: 640, h: 400, quality: 0.5, mime: 'image/webp' },
];

/** Bytes per pixel of a render of a model at a quality, until a real one is measured (a line drawing of flat colours is cheap). */
export const bytesPerPixel = (quality: number): number => 0.05 + 0.5 * quality * quality;

/** base64 text is 4/3 of the bytes. */
export const base64Size = (bytes: number): number => Math.ceil(bytes / 3) * 4;

export function estimateShot(s: ShotSettings, bpp: number | null = null): number {
  return base64Size(s.w * s.h * (bpp ?? bytesPerPixel(s.quality)));
}

export interface ShotPlan {
  settings: ShotSettings;
  /** Estimated size of all pictures, bytes (as written into the file). */
  total: number;
  /** The whole file, with `base` bytes of page, fits the budget. */
  fits: boolean;
  /** The settings are not the best ones of the ladder. */
  reduced: boolean;
}

/**
 * The best settings of the ladder for `count` pictures in a file whose page is `base` bytes. `bpp`: a measured bytes-per-pixel at the best
 * quality scales the estimates (a heavy scene compresses worse). When nothing fits the smallest settings are returned with `fits` false.
 */
export function planShots(count: number, base: number, budget = SHOTS_BUDGET, bpp: number | null = null): ShotPlan {
  const scale = bpp === null ? 1 : bpp / bytesPerPixel(SHOT_LADDER[0]!.quality);
  let last: ShotPlan | null = null;
  const from = firstStep(count);
  for (let i = from; i < SHOT_LADDER.length; i++) {
    const s = SHOT_LADDER[i]!;
    const total = Math.round(count * estimateShot(s) * scale);
    last = { settings: s, total, fits: base + total <= budget, reduced: i > from };
    if (last.fits) return last;
  }
  return last!;
}

/** The sizes the dialog shows. */
export function sizeText(bytes: number): string {
  return bytes >= 1024 * 1024 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/**
 * While the pictures are rendered one by one: `settings` is what the next one is made at; `record(bytes)` takes the real size of the one just
 * made (made at `settings`). The measured size against the estimate scales the estimate of the rest, and the settings step down the ladder
 * while the projected file would be over the budget.
 */
export class ShotBudget {
  private step: number;
  private first: number;
  private actual = 0;
  private estimated = 0;
  private made = 0;
  /** `large`: start at the 960 x 600 steps (20 pictures or fewer); else at 640 x 400. */
  constructor(private readonly count: number, private readonly base: number, private readonly budget = SHOTS_BUDGET, large = false) {
    this.first = large ? 0 : firstStep(LARGE_SHOTS_MAX + 1);
    this.step = this.first;
  }
  get settings(): ShotSettings { return SHOT_LADDER[this.step]!; }
  get total(): number { return this.actual; }
  get reduced(): boolean { return this.step > this.first; }
  record(bytes: number): void {
    this.actual += bytes;
    this.estimated += estimateShot(this.settings);
    this.made++;
    const left = this.count - this.made;
    const ratio = this.estimated > 0 ? this.actual / this.estimated : 1;
    while (left > 0 && this.step < SHOT_LADDER.length - 1 && this.base + this.actual + left * estimateShot(this.settings) * ratio > this.budget) this.step++;
  }
  /** Whether the file stayed inside the budget. */
  fits(): boolean { return this.base + this.actual <= this.budget; }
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
/** A 960 x 600 picture (20 issues or fewer) against a 640 x 400 one: 2.25 times the pixels at a lower quality (the ladder): 1.38 to 1.49 times the bytes, measured on a house and on the plant. */
export const SHOT_LARGE_K = 1.45;
/** One per-issue picture (640 x 400 WebP as base64; `large`: 960 x 600). A plain model compresses better than a busy plant. */
export const shotPageBytes = (elements: number, large = false): number => Math.round((6300 + 13.85 * elements) * (large ? SHOT_LARGE_K : 1));
/** The overview picture of the area (1280 x 800). */
export const areaPageBytes = (elements: number): number => Math.round(20_200 + 23 * elements);
/** Seconds to draw one picture, and the fixed time of one export. */
export const pictureSeconds = (elements: number): number => 0.3 + 0.00035 * elements;
/** One sheet of the PDF, with its model view. */
export const pdfSheetBytes = (elements: number): number => Math.round(20_000 + 24 * elements);
export const PDF_BASE_BYTES = 15_000;
/** E-mail often refuses more than this. */
export const LARGE_FILE_BYTES = 5 * 1024 * 1024;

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
/** The most the model takes in a file (the budget of overheadModel3d.ts). */
export const MODEL3D_MAX_BYTES = 1024 * 1024;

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
  return MODEL3D_PAGE_BYTES + Math.min(MODEL3D_MAX_BYTES, Math.round(model3dTriangles(f, issues, radius) * MODEL3D_BYTES_PER_TRIANGLE) + 2_000);
}
