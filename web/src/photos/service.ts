// The photo service: adds, edits and removes the photos of issues and keeps the pictures in the photo store (store.ts). The topic holds the
// small records (`BcfTopic.photos`); this class holds the logic, with the browser parts (the codec and the flattening) injected, so the same
// code runs in the viewer and in the tests. It also gives the BCF controller its hooks (hydrate before an export, ingest after an import).
// Docs: docs-features/issues.md, "Photos".

import type { BcfTopic } from '../bcf/model';
import { isMinimalExif, metaOf, writeExif } from './exif';
import type { ExifMeta } from './exif';
import { byTaken, PHOTO_CAPTION_MAX, PHOTO_MAX_SIDE, PHOTO_THUMB_SIDE, cloneShape, newPhoto, sniffMime } from './model';
import type { IssuePhoto, PhotoOrigin, PhotoShape } from './model';
import { processPhoto } from './process';
import type { PhotoCodec, PhotoHints, ProcessedPhoto } from './process';
import type { PhotoPart, PhotoRow, PhotoStoreApi } from './store';
import { storageEstimate } from './store';

/** What the service needs of the BCF side. */
export interface PhotoHost {
  topic(guid: string): BcfTopic | undefined;
  /** The topic changed: stamp it, mark the project changed, tell the views. */
  touch(t: BcfTopic): void;
}

/** The picture drawn with its marks, at most `maxSide` px: the browser's `flattenJpeg`. */
export type Flattener = (base: Uint8Array, shapes: readonly PhotoShape[] | undefined, maxSide: number, quality: number) => Promise<Uint8Array>;

export interface Prepared extends ProcessedPhoto {
  /** The file's name, only for the status text; never stored. */
  source?: string;
}

export interface AddOptions {
  origin?: PhotoOrigin;
  caption?: string;
  /** When the photo was taken; default now. */
  takenAt?: string;
  /** Marks, one list per prepared picture (same order); absent or empty: none. */
  markups?: ReadonlyArray<readonly PhotoShape[] | undefined>;
}

const blobOf = (b: Uint8Array, mime: string): Blob => new Blob([b as Uint8Array<ArrayBuffer>], { type: mime });
const bytesOf = async (b: Blob): Promise<Uint8Array> => new Uint8Array(await b.arrayBuffer());

export class PhotoService {
  private readonly urls = new Map<string, string>();
  private readonly listeners = new Set<() => void>();
  /** Set by the plugin: asks the person where the photo was taken; unused by the service itself. */
  constructor(readonly host: PhotoHost, readonly store: PhotoStoreApi, readonly codec: PhotoCodec, readonly flatten: Flattener) {}

  onChange(cb: () => void): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }
  private emit(): void { for (const l of this.listeners) l(); }

  // ---------------------------------------------------------------- reading

  /** The photos of an issue, in the order they were taken (a copy; the topic keeps the order they were added in). */
  photosOf(topicGuid: string): IssuePhoto[] {
    return byTaken(this.host.topic(topicGuid)?.photos);
  }

  find(topicGuid: string, id: string): IssuePhoto | undefined {
    return this.photosOf(topicGuid).find((p) => p.id === id);
  }

  /** An object URL for a part of a photo: `thumb` and `flat` show the marks, `base` is the picture alone. Null when the store has no such photo. */
  async url(id: string, part: PhotoPart = 'thumb'): Promise<string | null> {
    const k = `${id}:${part}`;
    const have = this.urls.get(k);
    if (have) return have;
    const row = await this.store.get(id);
    if (!row) return null;
    const blob = part === 'thumb' ? row.thumb : part === 'flat' ? (row.flat ?? row.base) : row.base;
    const u = URL.createObjectURL(blob);
    this.urls.set(k, u);
    return u;
  }

  async bytes(id: string, part: PhotoPart): Promise<Uint8Array | null> {
    const row = await this.store.get(id);
    if (!row) return null;
    const b = part === 'thumb' ? row.thumb : part === 'flat' ? (row.flat ?? row.base) : row.base;
    return bytesOf(b);
  }

  private forget(id: string): void {
    for (const part of ['thumb', 'flat', 'base']) {
      const k = `${id}:${part}`;
      const u = this.urls.get(k);
      if (u) { URL.revokeObjectURL(u); this.urls.delete(k); }
    }
  }

  async usage(): Promise<{ count: number; bytes: number; origin: { usage: number; quota: number } | null }> {
    const u = await this.store.usage();
    return { ...u, origin: await storageEstimate() };
  }

  // ---------------------------------------------------------------- adding

  /** Read a picture file: orientation honoured, downscaled, re-encoded without EXIF, with a thumbnail. Throws an Error with a plain message. */
  async prepare(file: Blob | Uint8Array, source?: string): Promise<Prepared> {
    const bytes = file instanceof Uint8Array ? file : new Uint8Array(await file.arrayBuffer());
    const r = await processPhoto(bytes, this.codec);
    return { ...r, ...(source ? { source } : {}) };
  }

  /** Marks burned into the picture, and its thumbnail: what is stored beside the plain picture. */
  private async marked(base: Uint8Array, markup: readonly PhotoShape[] | undefined, thumb: Uint8Array, meta: ExifMeta = {}): Promise<{ flat?: Uint8Array; thumb: Uint8Array }> {
    if (!markup?.length) return { thumb };
    // the flattened copy is drawn on a canvas, which writes no EXIF: the photo's own time and position are written back into it
    return { flat: writeExif(await this.flatten(base, markup, PHOTO_MAX_SIDE, 0.82), meta), thumb: await this.flatten(base, markup, PHOTO_THUMB_SIDE, 0.7) };
  }

  /** Add prepared pictures to an issue. Returns the new records; `undo` takes them away again. */
  async add(topicGuid: string, items: readonly Prepared[], o: AddOptions = {}): Promise<{ photos: IssuePhoto[]; undo: () => void }> {
    const t = this.host.topic(topicGuid);
    if (!t) throw new Error(`No issue ${topicGuid}`);
    const out: IssuePhoto[] = [];
    for (const [i, it] of items.entries()) {
      const markup = o.markups?.[i]?.map(cloneShape);
      const meta = it.meta ?? {};
      const p = newPhoto({ width: it.width, height: it.height, origin: o.origin ?? 'file', ...(o.takenAt ?? meta.takenAt ? { takenAt: (o.takenAt ?? meta.takenAt)! } : {}), ...(meta.lat !== undefined && meta.lon !== undefined ? { lat: meta.lat, lon: meta.lon, ...(meta.alt !== undefined ? { alt: meta.alt } : {}), ...(meta.heading !== undefined ? { heading: meta.heading } : {}), ...(meta.gpsAt ? { gpsAt: meta.gpsAt } : {}) } : {}), ...(o.caption ? { caption: o.caption.slice(0, PHOTO_CAPTION_MAX) } : {}), ...(markup?.length ? { markup } : {}) });
      const base = writeExif(it.base, metaOf(p));
      const m = await this.marked(base, markup, it.thumb, metaOf(p));
      const row: PhotoRow = { id: p.id, issue: topicGuid, base: blobOf(base, 'image/jpeg'), thumb: blobOf(m.thumb, 'image/jpeg'), ...(m.flat ? { flat: blobOf(m.flat, 'image/jpeg') } : {}) };
      await this.store.put(row);
      (t.photos ??= []).push(p);
      out.push(p);
    }
    this.host.touch(t);
    this.emit();
    const ids = out.map((p) => p.id);
    return { photos: out, undo: () => { void this.removeMany(topicGuid, ids); } };
  }

  /** Add the bytes of a picture file (an operator, a paste). */
  async addBytes(topicGuid: string, bytes: Uint8Array, o: AddOptions & { source?: string } = {}): Promise<{ photos: IssuePhoto[]; undo: () => void }> {
    return this.add(topicGuid, [await this.prepare(bytes, o.source)], o);
  }

  // ---------------------------------------------------------------- editing

  setCaption(topicGuid: string, id: string, text: string): boolean {
    const t = this.host.topic(topicGuid);
    const p = t?.photos?.find((x) => x.id === id);
    if (!t || !p) return false;
    const c = text.replace(/\s+/g, ' ').trim().slice(0, PHOTO_CAPTION_MAX);
    if (c === p.caption) return true;
    p.caption = c;
    this.host.touch(t);
    this.emit();
    return true;
  }

  /** Replace the vector layer (empty clears it) and make the flattened picture and the thumbnail again. The plain picture is never touched. */
  async setMarkup(topicGuid: string, id: string, shapes: readonly PhotoShape[]): Promise<boolean> {
    const t = this.host.topic(topicGuid);
    const p = t?.photos?.find((x) => x.id === id);
    const row = await this.store.get(id);
    if (!t || !p || !row) return false;
    const base = await bytesOf(row.base);
    const markup = shapes.map(cloneShape);
    const thumb = markup.length ? await this.flatten(base, markup, PHOTO_THUMB_SIDE, 0.7) : await this.flatten(base, undefined, PHOTO_THUMB_SIDE, 0.7);
    const next: PhotoRow = { id: row.id, issue: row.issue, base: row.base, thumb: blobOf(thumb, 'image/jpeg') };
    if (markup.length) next.flat = blobOf(await this.flatten(base, markup, PHOTO_MAX_SIDE, 0.82), 'image/jpeg');
    await this.store.put(next);
    if (markup.length) p.markup = markup; else delete p.markup;
    this.forget(id);
    this.host.touch(t);
    this.emit();
    return true;
  }

  // ---------------------------------------------------------------- removing

  /** Delete one photo (a tombstone: `undo` brings it back at the same place). Null when the issue has no such photo. */
  async remove(topicGuid: string, id: string): Promise<(() => Promise<void>) | null> {
    const t = this.host.topic(topicGuid);
    const at = t?.photos?.findIndex((x) => x.id === id) ?? -1;
    if (!t?.photos || at < 0) return null;
    const [p] = t.photos.splice(at, 1);
    if (!t.photos.length) delete t.photos;
    await this.store.setDeleted(id, true);
    this.forget(id);
    this.host.touch(t);
    this.emit();
    return async () => {
      const tt = this.host.topic(topicGuid);
      if (!tt || !p) return;
      await this.store.setDeleted(id, false);
      const list = (tt.photos ??= []);
      list.splice(Math.min(at, list.length), 0, p);
      this.host.touch(tt);
      this.emit();
    };
  }

  async removeMany(topicGuid: string, ids: readonly string[]): Promise<void> {
    for (const id of ids) await this.remove(topicGuid, id);
  }

  // ---------------------------------------------------------------- BCF hooks

  /** The hooks the BCF controller calls (bcf/controller.ts `photoHooks`). */
  hooks(): NonNullable<import('../bcf/controller').BcfController['photoHooks']> {
    return {
      hydrate: async (topics) => {
        for (const t of topics) {
          for (const p of t.photos ?? []) {
            if (p.data) continue;
            const row = await this.store.get(p.id);
            if (!row) continue;
            p.data = { base: await bytesOf(row.base), ...(row.flat ? { flat: await bytesOf(row.flat) } : {}) };
          }
        }
      },
      release: (topics) => { for (const t of topics) for (const p of t.photos ?? []) delete p.data; },
      ingest: async (topics) => { await this.ingest(topics); },
      gone: (t) => { for (const p of t.photos ?? []) { this.forget(p.id); void this.store.remove(p.id); } },
    };
  }

  /**
   * Photos that came in with a file carry their bytes: they go into the store and the bytes leave the record. Another tool's picture is
   * re-encoded here (its time and position are kept, everything else its EXIF held is dropped; at most 2048 px); a picture whose only metadata is
   * the minimal block (ours) is kept as it is.
   * A picture the browser cannot read is dropped with a note on the topic's warnings.
   */
  async ingest(topics: readonly BcfTopic[]): Promise<number> {
    let n = 0;
    for (const t of topics) {
      if (!t.photos?.length) continue;
      const keep: IssuePhoto[] = [];
      for (const p of t.photos) {
        if (!p.data) { keep.push(p); continue; }
        try {
          let base = p.data.base;
          let thumb: Uint8Array | null = null;
          const dim = Math.max(p.width, p.height);
          const clean = sniffMime(base) === 'image/jpeg' && isMinimalExif(base) && dim <= PHOTO_MAX_SIDE;
          if (!clean) {
            const r = await processPhoto(base, this.codec);
            base = r.base;
            thumb = r.thumb;
            p.width = r.width;
            p.height = r.height;
            p.mime = 'image/jpeg';
            // another tool's picture: its own time and position stay with it
            if (r.meta.takenAt && p.origin === 'document') p.takenAt = r.meta.takenAt;
            if (r.meta.lat !== undefined && r.meta.lon !== undefined && p.lat === undefined) { p.lat = r.meta.lat; p.lon = r.meta.lon; if (r.meta.alt !== undefined) p.alt = r.meta.alt; if (r.meta.heading !== undefined) p.heading = r.meta.heading; if (r.meta.gpsAt) p.gpsAt = r.meta.gpsAt; }
          }
          const m = await this.marked(base, p.markup, thumb ?? (await this.flatten(base, undefined, PHOTO_THUMB_SIDE, 0.7)), metaOf(p));
          await this.store.put({ id: p.id, issue: t.guid, base: blobOf(base, 'image/jpeg'), thumb: blobOf(m.thumb, 'image/jpeg'), ...(m.flat ? { flat: blobOf(m.flat, 'image/jpeg') } : {}) });
          delete p.data;
          keep.push(p);
          n++;
        } catch {
          // not a picture this browser reads
        }
      }
      if (keep.length) t.photos = keep; else delete t.photos;
    }
    if (n) this.emit();
    return n;
  }

  /** Is the picture of this record in the store? (A record whose picture is gone shows as missing.) */
  async has(id: string): Promise<boolean> {
    return !!(await this.store.get(id));
  }
}

export type { PhotoHints };
