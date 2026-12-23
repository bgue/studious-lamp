// The PDF of the issue report, laid out from the report model with the hand-written writer (src/markup/pdf.ts). No DOM, no
// dependencies. Page 1 (and the pages after it when the list is long) is the cover: model, date, counts by status and a table
// of the issues, each row a link to the issue's page. Then one page per issue: title and fields, description, the snapshot, the
// Plan and Section when it has them, the elements, the sheet of a sheet issue, and the comments with their authors. An issue with
// a long thread continues on further pages. Tested in tests/issues-report.test.ts. Docs: docs-features/issues.md.

import { PdfDocument, textWidth, wrapPdfText } from '../markup/pdf';
import type { PdfImage, PdfPage, Rgb } from '../markup/pdf';
import { fitImage, formatDate } from '../markup/report';
import type { PageSize, ReportImage } from '../markup/report';
import type { ReportIssue, ReportModel } from './reportModel';

export type { PageSize };

/** Portrait page sizes in points. */
export const REPORT_PAGES: Record<PageSize, { w: number; h: number }> = { A4: { w: 595.28, h: 841.89 }, Letter: { w: 612, h: 792 } };

/** The pictures of one issue (JPEG bytes). */
export interface IssueImages {
  /** The snapshot of its view with the drawings, or of the sheet region. */
  snapshot?: ReportImage;
  /** `model`: the snapshot was drawn from the model for an issue that had none (it is named so on the sheet). */
  snapshotKind?: 'model';
  plan?: ReportImage;
  section?: ReportImage;
  /** The plan of the pins around the issue (the overhead view, a few metres around it). */
  site?: ReportImage;
  /** The photos of the issue, flattened (marks burned in), with their captions. */
  photos?: Array<{ image: ReportImage; caption: string; takenAt?: string; lat?: number; lon?: number }>;
}

export interface ReportPdfOptions {
  page: PageSize;
  /** Who made the report (the remembered author), for the Author field of the file. */
  author?: string;
  /** Leave the cover (the summary: counts and the table of issues) out: one sheet per issue. Default true. */
  summary?: boolean;
  /** The title of the cover and of the file (default "Issue report"). */
  title?: string;
  /** The pin caption of each issue by guid (issueCaption.ts), printed under the title of its sheet. */
  captions?: ReadonlyMap<string, string>;
  /** Print the links of each issue (format 2) as clickable lines. Default true. */
  links?: boolean;
  /** Print the "On site" box (tick boxes, notes, date, initials) on each sheet. Default true. */
  onSite?: boolean;
}

const INK: Rgb = [0.1, 0.1, 0.12];
const DIM: Rgb = [0.4, 0.42, 0.46];
const LINE: Rgb = [0.78, 0.8, 0.84];
const BAND: Rgb = [0.94, 0.95, 0.97];
const LINK: Rgb = [0.1, 0.35, 0.8];
const OPEN: Rgb = [0.78, 0.5, 0.05];
const DONE: Rgb = [0.15, 0.55, 0.3];
const HIGH: Rgb = [0.75, 0.15, 0.15];
const MARGIN = 40;
const FOOT = 34;
/** Height of the row of pictures of an issue page. */
export const ROW_H = 190;
/** Elements listed per issue; the rest are counted. */
export const MAX_TARGETS = 24;

/** `text` cut with an ellipsis so that it fits `width` points. */
export function ellipsize(text: string, width: number, size: number, bold = false): string {
  const t = text.replace(/\s+/g, ' ').trim();
  if (textWidth(t, size, bold) <= width) return t;
  let k = t.length;
  while (k > 1 && textWidth(`${t.slice(0, k)}...`, size, bold) > width) k--;
  return `${t.slice(0, k).trimEnd()}...`;
}

/** The rows of the cover table that fit on a page of height `h`: the first page has the header block above the table. */
export function coverCapacity(h: number): { first: number; rest: number } {
  const row = 17;
  const first = Math.floor((h - MARGIN - 250 - FOOT - row) / row);
  const rest = Math.floor((h - MARGIN - 50 - FOOT - row) / row);
  return { first: Math.max(1, first), rest: Math.max(1, rest) };
}

class Flow {
  page!: PdfPage;
  y = 0;
  constructor(private readonly doc: PdfDocument, readonly W: number, readonly H: number, private readonly onNew: (p: PdfPage, cont: boolean) => number) {
    this.next(false);
  }
  next(cont: boolean): void {
    this.page = this.doc.addPage(this.W, this.H);
    this.y = this.onNew(this.page, cont);
  }
  /** Room for `h` points: a continuation page when there is not. */
  need(h: number): void {
    if (this.y - h < MARGIN + FOOT) this.next(true);
  }
  get left(): number {
    return MARGIN;
  }
  get width(): number {
    return this.W - 2 * MARGIN;
  }
}

function statusColour(i: Pick<ReportIssue, 'open' | 'status'>): Rgb {
  return i.open ? OPEN : DONE;
}

/** An author as printed: nothing when nobody is recorded (the placeholder "unknown" is not a name). */
const who = (a: string): string => (/^\s*(unknown|anonymous|)\s*$/i.test(a) ? '' : a);

export function buildIssueReport(model: ReportModel, images: ReadonlyMap<string, IssueImages>, o: ReportPdfOptions): Uint8Array {
  const doc = new PdfDocument();
  const { w: W, h: H } = REPORT_PAGES[o.page];
  const when = formatDate(model.date);
  doc.info = {
    title: `${o.title?.trim() || 'Issue report'} - ${model.modelName}`,
    subject: model.filter,
    creator: 'X-ray mode for BIM reference viewer',
    created: model.date,
    ...(o.author ? { author: o.author } : {}),
  };

  // The JPEGs are registered once however many pages show them.
  const reg = new Map<ReportImage, PdfImage>();
  const image = (im: ReportImage): PdfImage => {
    let p = reg.get(im);
    if (!p) { p = doc.addJpeg(im.bytes, { width: im.width, height: im.height }); reg.set(im, p); }
    return p;
  };

  // ---------------------------------------------------------------- the cover
  const cap = coverCapacity(H);
  const coverRows: ReportIssue[][] = [];
  const withCover = o.summary !== false;
  for (let i = 0; withCover && i < Math.max(1, model.issues.length); ) {
    const n = coverRows.length === 0 ? cap.first : cap.rest;
    coverRows.push(model.issues.slice(i, i + n));
    i += n;
  }
  const coverPages: PdfPage[] = [];
  const rowsOf: Array<{ page: PdfPage; y: number; issue: ReportIssue }> = [];
  const cols = [
    { title: '#', x: 0, w: 26 },
    { title: 'Title', x: 26, w: 0 }, // fills
    { title: 'Level', x: 0, w: 54 },
    { title: 'Status', x: 0, w: 66 },
    { title: 'Priority', x: 0, w: 48 },
    { title: 'Assignee', x: 0, w: 70 },
    { title: 'Due', x: 0, w: 54 },
    { title: 'Page', x: 0, w: 30 },
  ];
  const tableW = W - 2 * MARGIN;
  cols[1]!.w = tableW - cols.reduce((a, c, k) => a + (k === 1 ? 0 : c.w), 0);
  let cx = 0;
  for (const c of cols) { c.x = cx; cx += c.w; }

  coverRows.forEach((rows, ci) => {
    const p = doc.addPage(W, H);
    coverPages.push(p);
    let y = H - MARGIN;
    if (ci === 0) {
      p.text(MARGIN, y - 20, ellipsize(o.title?.trim() || 'Issue report', tableW, 22, true), { size: 22, bold: true, color: INK });
      y -= 44;
      const m1 = ellipsize(model.modelName || 'Model', tableW, 13, true);
      p.text(MARGIN, y - 4, m1, { size: 13, bold: true, color: INK });
      y -= 20;
      if (model.projectName) { p.text(MARGIN, y - 2, ellipsize(`Project: ${model.projectName}`, tableW, 10), { size: 10, color: DIM }); y -= 15; }
      p.text(MARGIN, y - 2, `Made ${when}${o.author ? ` by ${o.author}` : ''}`, { size: 10, color: DIM });
      y -= 15;
      p.text(MARGIN, y - 2, ellipsize(`Showing: ${model.filter}`, tableW, 10), { size: 10, color: DIM });
      y -= 26;
      // Counts: total, open, closed, then a bar per status.
      p.text(MARGIN, y - 10, `${model.counts.total} issue${model.counts.total === 1 ? '' : 's'}`, { size: 14, bold: true, color: INK });
      p.text(MARGIN + 110, y - 10, `${model.counts.open} open`, { size: 11, bold: true, color: OPEN });
      p.text(MARGIN + 190, y - 10, `${model.counts.closed} closed`, { size: 11, bold: true, color: DONE });
      y -= 26;
      const max = Math.max(1, ...model.counts.byStatus.map((s) => s.count));
      for (const s of model.counts.byStatus.slice(0, 8)) {
        p.text(MARGIN, y - 8, ellipsize(s.status || 'No status', 110, 9), { size: 9, color: INK });
        const bw = ((tableW - 150) * s.count) / max;
        p.rect(MARGIN + 120, y - 9, Math.max(2, bw), 9, { fill: s.open ? OPEN : DONE });
        p.text(MARGIN + 126 + Math.max(2, bw), y - 8, String(s.count), { size: 9, bold: true, color: INK });
        y -= 14;
      }
      y -= 12;
    } else {
      p.text(MARGIN, y - 12, `Issues (continued)`, { size: 12, bold: true, color: INK });
      y -= 34;
    }
    // table head
    p.rect(MARGIN, y - 15, tableW, 15, { fill: BAND });
    for (const c of cols) p.text(MARGIN + c.x + 3, y - 11, c.title, { size: 8.5, bold: true, color: DIM });
    y -= 15;
    for (const i of rows) {
      const ry = y - 17;
      rowsOf.push({ page: p, y: ry, issue: i });
      const cell = (k: number, text: string, color: Rgb = INK, bold = false): void => p.text(MARGIN + cols[k]!.x + 3, ry + 5, ellipsize(text, cols[k]!.w - 6, 9, bold), { size: 9, bold, color });
      cell(0, String(i.number), DIM);
      cell(1, i.title, LINK);
      cell(2, i.level || '-');
      cell(3, i.status || '-', statusColour(i), true);
      cell(4, i.priority || '-', /high|critical|urgent|major/i.test(i.priority) ? HIGH : INK);
      cell(5, i.assignee || '-');
      cell(6, i.due || '-');
      p.line(MARGIN, ry, MARGIN + tableW, ry, { color: LINE, width: 0.4 });
      y = ry;
    }
    if (model.issues.length === 0) p.text(MARGIN + 3, y - 14, 'No issue matches the filter.', { size: 10, color: DIM });
  });

  // ---------------------------------------------------------------- the issue pages
  const firstPage = new Map<string, PdfPage>();
  for (const issue of model.issues) {
    const imgs = images.get(issue.guid) ?? {};
    const flow = new Flow(doc, W, H, (p, cont) => {
      let y = H - MARGIN;
      if (!cont) {
        firstPage.set(issue.guid, p);
        // The title band: number, wrapped title, the line of status, priority, assignee, due.
        const lines = wrapPdfText(issue.title || 'Untitled', W - 2 * MARGIN - 40, 15, true).slice(0, 3);
        const bh = 20 + lines.length * 19;
        p.rect(MARGIN - 8, y - bh, W - 2 * MARGIN + 16, bh, { fill: BAND });
        p.text(MARGIN, y - 15, `Issue ${issue.number}${issue.level ? `  |  Level ${issue.level.replace(/^level\s+/i, '')}` : ''}`, { size: 8.5, bold: true, color: DIM });
        const back = 'Back to the list';
        if (coverPages[0]) {
          p.text(W - MARGIN - textWidth(back, 8.5), y - 15, back, { size: 8.5, color: LINK });
          p.linkToPage(W - MARGIN - textWidth(back, 8.5), y - 18, textWidth(back, 8.5), 12, coverPages[0]);
        }
        lines.forEach((l, k) => p.text(MARGIN, y - 33 - k * 19, l, { size: 15, bold: true, color: INK }));
        y -= bh + 12;
      } else {
        p.text(MARGIN, y - 10, ellipsize(`Issue ${issue.number}: ${issue.title} (continued)`, W - 2 * MARGIN, 9, true), { size: 9, bold: true, color: DIM });
        y -= 26;
      }
      return y;
    });
    const { left, width } = flow;

    const heading = (t: string): void => {
      flow.need(34);
      flow.page.text(left, flow.y - 10, t, { size: 10, bold: true, color: DIM });
      flow.page.line(left, flow.y - 14, left + width, flow.y - 14, { color: LINE, width: 0.5 });
      flow.y -= 24;
    };
    const paragraph = (t: string, size = 10, color: Rgb = INK, indent = 0): void => {
      for (const l of wrapPdfText(t, width - indent, size)) {
        flow.need(size + 4);
        flow.page.text(left + indent, flow.y - size, l, { size, color });
        flow.y -= size + 3.5;
      }
    };

    // fields, three columns
    const caption = o.captions?.get(issue.guid) ?? '';
    const fields: Array<[string, string, Rgb?]> = [
      ...(caption ? [['Caption', caption] as [string, string]] : []),
      ['Status', issue.status || '-', statusColour(issue)],
      ['Priority', issue.priority || '-', /high|critical|urgent|major/i.test(issue.priority) ? HIGH : INK],
      ['Type', issue.type || '-'],
      ['Level', issue.level || '-'],
      ['Assigned to', issue.assignee || '-'],
      ['Due date', issue.due || '-'],
      ['Labels', issue.labels.join(', ') || '-'],
      ['Created', [who(issue.createdBy), issue.created ? formatDate(new Date(issue.created)) : ''].filter(Boolean).join(', ') || '-'],
      ['Last changed', issue.modified ? [who(issue.modifiedBy), formatDate(new Date(issue.modified))].filter(Boolean).join(', ') : '-'],
    ];
    const colW = width / 3;
    for (let k = 0; k < fields.length; k += 3) {
      flow.need(30);
      for (let j = 0; j < 3; j++) {
        const f = fields[k + j];
        if (!f) continue;
        const x = left + j * colW;
        flow.page.text(x, flow.y - 8, f[0], { size: 8, color: DIM });
        flow.page.text(x, flow.y - 20, ellipsize(f[1], colW - 12, 10, f[0] === 'Status'), { size: 10, bold: f[0] === 'Status', color: f[2] ?? INK });
      }
      flow.y -= 28;
    }
    if (issue.clash) {
      paragraph(`Raised from a ${issue.clash.check} check${issue.clash.missing ? '. Not found in the latest run.' : '.'}`, 9, DIM);
      flow.y -= 6;
    }

    if (issue.description.trim()) {
      heading('Description');
      paragraph(issue.description);
      flow.y -= 4;
    }
    if (o.links !== false && issue.links?.length) {
      heading('Links');
      for (const l of issue.links) {
        const t = ellipsize(`${l.kind}: ${l.label}`, width - 8, 10, false);
        flow.need(16);
        flow.page.text(left, flow.y - 10, t, { size: 10, color: LINK });
        flow.page.link(left, flow.y - 12, Math.min(width, textWidth(t, 10)), 14, l.url);
        flow.y -= 15;
      }
      flow.y -= 4;
    }

    // pictures
    const place = (im: ReportImage, box: { x: number; y: number; w: number; h: number }): void => {
      const f = fitImage(im.width, im.height, box);
      flow.page.rect(f.x - 0.5, f.y - 0.5, f.w + 1, f.h + 1, { stroke: LINE, lineWidth: 0.5 });
      flow.page.image(image(im), f.x, f.y, f.w, f.h);
    };
    if (issue.sheet) {
      heading('Sheet');
      paragraph(`${issue.sheet.name} (${issue.sheet.docName}), page ${issue.sheet.page}`);
      flow.y -= 2;
    }
    if (imgs.snapshot || imgs.plan || imgs.section || imgs.site) {
      const model = imgs.snapshotKind === 'model';
      const side = !!(imgs.plan || imgs.section);
      heading(issue.sheet ? 'Region of the sheet' : imgs.site ? (model ? 'Close-up and site plan' : 'View and site plan') : side ? 'Views' : model ? 'Close-up' : 'View');
      const note = model ? 'Close-up, cut just above the level of the issue; the ring marks it' : '';
      if (imgs.site) {
        // the close-up (or the view) and the site plan, half of the width each; the Plan and the Section, when the issue has them, in a row of halves under
        const gap = 14;
        const w = (width - gap) / 2;
        const row = (items: Array<[string, ReportImage | undefined, string?]>, h: number): void => {
          const list = items.filter((x) => !!x[1]);
          if (!list.length) return;
          flow.need(h + 18);
          const top = flow.y;
          list.forEach(([label, im, text], k) => {
            const f = fitImage(im!.width, im!.height, { x: 0, y: 0, w, h });
            const x = left + k * (w + gap);
            place(im!, { x, y: top - f.h, w: f.w, h: f.h });
            flow.page.text(x, top - f.h - 9, text || label, { size: 8, color: DIM });
          });
          flow.y -= h + 16;
        };
        row([[issue.sheet ? 'Region of the sheet' : model ? 'Close-up' : 'View', imgs.snapshot, note], ['Site plan', imgs.site, 'Site plan, as on the page']], ROW_H + 10);
        row([['Plan', imgs.plan], ['Section', imgs.section]], 100);
      } else {
        const rowH = ROW_H;
        const leftW = side ? Math.round(width * 0.58) : width;
        flow.need(rowH + 18);
        const top = flow.y;
        if (imgs.snapshot) {
          const f = fitImage(imgs.snapshot.width, imgs.snapshot.height, { x: 0, y: 0, w: leftW, h: rowH });
          place(imgs.snapshot, { x: left, y: top - f.h, w: f.w, h: f.h });
          if (model) flow.page.text(left, top - f.h - 9, note, { size: 8, color: DIM });
        }
        if (side) {
          // Plan above Section in the column right of the snapshot, each with its name under it.
          const x0 = left + leftW + 14;
          const bw = width - leftW - 14;
          const items = ([['Plan', imgs.plan], ['Section', imgs.section]] as Array<[string, ReportImage | undefined]>).filter((x) => !!x[1]);
          const bh = (rowH - items.length * 11 - (items.length - 1) * 8) / items.length;
          items.forEach(([label, im], k) => {
            const oy = top - k * (bh + 11 + 8);
            if (!im) return;
            const f = fitImage(im.width, im.height, { x: 0, y: 0, w: bw, h: bh });
            place(im, { x: x0, y: oy - f.h, w: f.w, h: f.h });
            flow.page.text(x0, oy - f.h - 9, label, { size: 8, color: DIM });
          });
        }
        flow.y -= rowH + 12;
      }
    }

    // photos: two to a row, the caption under each
    if (imgs.photos?.length) {
      heading(`Photos (${imgs.photos.length})`);
      const gap = 14;
      const cw = (width - gap) / 2;
      const ph = 150;
      for (let k = 0; k < imgs.photos.length; k += 2) {
        flow.need(ph + 30);
        const top = flow.y;
        for (let j = 0; j < 2; j++) {
          const it = imgs.photos[k + j];
          if (!it) continue;
          const x = left + j * (cw + gap);
          const f = fitImage(it.image.width, it.image.height, { x: 0, y: 0, w: cw, h: ph });
          place(it.image, { x, y: top - f.h, w: f.w, h: f.h });
          // the caption: the text, the time the photo was taken and, when it has one, where
          const when = it.takenAt && !Number.isNaN(Date.parse(it.takenAt)) ? `${it.takenAt.slice(0, 10)} ${it.takenAt.slice(11, 16)} UTC` : '';
          const where = it.lat !== undefined && it.lon !== undefined ? `${it.lat.toFixed(5)}, ${it.lon.toFixed(5)}` : '';
          const cap = [it.caption, when, where].filter(Boolean).join(' - ');
          if (cap) flow.page.text(x, top - f.h - 10, ellipsize(cap, cw, 8.5), { size: 8.5, color: DIM });
        }
        flow.y -= ph + 24;
      }
    }

    // elements
    if (issue.targets.length) {
      heading(`Elements (${issue.targets.length})`);
      const shown = issue.targets.slice(0, MAX_TARGETS);
      const w1 = width * 0.34;
      const w2 = width * 0.2;
      for (const t of shown) {
        flow.need(13);
        flow.page.text(left, flow.y - 9, ellipsize(t.name || '(not in this model)', w1 - 6, 8.5), { size: 8.5, color: INK });
        flow.page.text(left + w1, flow.y - 9, ellipsize(t.ifcClass.replace(/^Ifc/, '') || '-', w2 - 6, 8.5), { size: 8.5, color: DIM });
        flow.page.text(left + w1 + w2, flow.y - 9, t.globalId, { size: 8.5, color: DIM });
        flow.y -= 12;
      }
      if (issue.targets.length > shown.length) { paragraph(`and ${issue.targets.length - shown.length} more`, 8.5, DIM); }
      flow.y -= 6;
    }

    // comments
    if (issue.comments.length) {
      heading(`Comments (${issue.comments.length})`);
      for (const c of issue.comments) {
        flow.need(36);
        const d = c.date ? formatDate(new Date(c.date)) : '';
        flow.page.line(left, flow.y, left, flow.y - 12, { color: LINE, width: 1.5 });
        flow.page.text(left + 6, flow.y - 9, ellipsize(`${c.author}${d ? `, ${d}` : ''}`, width - 10, 8.5, true), { size: 8.5, bold: true, color: DIM });
        flow.y -= 14;
        paragraph(c.text || '(empty)', 10, INK, 6);
        flow.y -= 5;
      }
    }

    // The "On site" box: tick boxes, ruled notes, date and initials, to fill in by hand on a printed sheet.
    if (o.onSite !== false) {
      const bh = 118;
      flow.need(bh + 10);
      const top = flow.y;
      flow.page.rect(left, top - bh, width, bh, { stroke: LINE, lineWidth: 0.8 });
      flow.page.text(left + 8, top - 14, 'On site', { size: 10, bold: true, color: INK });
      ['Done', 'Not done', 'Constrained', 'Question'].forEach((t, k) => {
        const x = left + 8 + k * (width / 4);
        flow.page.rect(x, top - 34, 11, 11, { stroke: INK, lineWidth: 1 });
        flow.page.text(x + 16, top - 32, t, { size: 10, color: INK });
      });
      flow.page.text(left + 8, top - 48, 'Notes (if constrained: why)', { size: 8, color: DIM });
      for (let k = 0; k < 3; k++) flow.page.line(left + 8, top - 62 - k * 14, left + width - 8, top - 62 - k * 14, { color: LINE, width: 0.5 });
      flow.page.text(left + 8, top - bh + 10, 'Date', { size: 8, color: DIM });
      flow.page.line(left + 32, top - bh + 9, left + 150, top - bh + 9, { color: LINE, width: 0.5 });
      flow.page.text(left + 170, top - bh + 10, 'Initials', { size: 8, color: DIM });
      flow.page.line(left + 204, top - bh + 9, left + 290, top - bh + 9, { color: LINE, width: 0.5 });
      flow.y -= bh + 10;
    }
  }

  // ---------------------------------------------------------------- links of the cover rows, bookmarks, footers
  for (const r of rowsOf) {
    const target = firstPage.get(r.issue.guid);
    if (!target) continue;
    r.page.linkToPage(MARGIN, r.y, tableW, 17, target);
    const n = doc.pages.indexOf(target) + 1;
    const lbl = String(n);
    r.page.text(MARGIN + cols[7]!.x + 3, r.y + 5, lbl, { size: 9, color: DIM });
  }
  if (coverPages[0]) doc.outline.push({ title: 'Cover', page: coverPages[0] });
  for (const i of model.issues) {
    const p = firstPage.get(i.guid);
    if (p) doc.outline.push({ title: `${i.number}. ${i.title}`.slice(0, 120), page: p });
  }
  const total = doc.pages.length;
  doc.pages.forEach((p, k) => {
    p.line(MARGIN, FOOT, W - MARGIN, FOOT, { color: LINE, width: 0.4 });
    p.text(MARGIN, FOOT - 12, ellipsize(`${o.title?.trim() || 'Issue report'}, ${model.modelName}`, W - 2 * MARGIN - 80, 8), { size: 8, color: DIM });
    const t = `Page ${k + 1} of ${total}`;
    p.text(W - MARGIN - textWidth(t, 8), FOOT - 12, t, { size: 8, color: DIM });
  });
  return doc.build();
}
