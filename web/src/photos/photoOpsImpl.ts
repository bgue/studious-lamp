// Implementation of the photo operators (photoOps.ts). In the viewer they go through the photos service (IndexedDB, undo); on the command line
// they change the topics of `--issues` and write issues.bcfzip under --out, where a picture is only accepted as it is: a JPEG that is upright
// and at most 2048 px, whose Exif block is rewritten at byte level to the photo's time and position only (no decoder runs there). Anything else is refused with the reason.

import type { OpContext, OpImpl, OpOutcome, OpValue } from '../ops/types';
import type { BcfTopic } from '../bcf/model';
import { cleanMarkup, newPhoto, PHOTO_MAX_SIDE } from './model';
import type { PhotoShape } from './model';
import { jpegSize, metaOf, readExif, writeExif } from './exif';

const fail = (code: 'bad_params' | 'failed' | 'no_model', message: string): OpOutcome => ({ ok: false, error: { code, message } });

export type PhotoAddParams = { issue: number; file?: { $file: string }; data?: string; caption?: string; takenAt?: string; markup?: OpValue[] };

function topicOf(ctx: OpContext, n: number): BcfTopic | string {
  const topics = (ctx.issues?.topics() ?? []) as readonly BcfTopic[];
  if (!ctx.issues) return ctx.host === 'cli' ? 'No issues are loaded: give --issues FILE.bcfzip.' : 'No issues are loaded.';
  const t = topics.find((x) => x.pinNumber === n);
  return t ?? `There is no issue number ${n}.`;
}

const unb64 = (s: string): Uint8Array => {
  const bin = atob(s.replace(/^data:[^,]*,/, '').replace(/\s+/g, ''));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
};

export const photoAdd: OpImpl<PhotoAddParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const t = topicOf(ctx, p.issue);
    if (typeof t === 'string') return fail('bad_params', t);
    let bytes: Uint8Array;
    try {
      if (p.data) bytes = unb64(p.data);
      else bytes = (await ctx.io.read(p.file ?? { $file: '' })).bytes;
    } catch (e) {
      if (ctx.viewer && !p.file && !p.data) return { ok: false, error: { code: 'cancelled', message: 'No file was chosen.' } };
      return fail('bad_params', p.file || p.data ? `Could not read the picture: ${e instanceof Error ? e.message : 'error'}` : 'file: give the picture, --param file=photo.jpg');
    }
    let markup: PhotoShape[] | undefined;
    if (p.markup !== undefined) {
      markup = cleanMarkup(p.markup);
      if (p.markup.length && !markup?.length) return fail('bad_params', 'markup: no mark is valid. Each is {kind: arrow|circle|pen|text, colour: "#rrggbb", points: [[x, y]...] between 0 and 1}.');
    }
    const caption = (p.caption ?? '').slice(0, 500);
    const viewerPhotos = ctx.viewer ? ctx.services.get('photos') : undefined;
    if (ctx.viewer) {
      if (!viewerPhotos) return fail('failed', 'The photos are not installed.');
      let ph;
      try { ph = await viewerPhotos.add(t.guid, bytes, { caption, ...(p.takenAt ? { takenAt: p.takenAt } : {}), ...(markup?.length ? { markup } : {}) }); } catch (e) {
        return fail('bad_params', e instanceof Error ? e.message : 'The picture could not be read.');
      }
      return { ok: true, value: { issue: p.issue, id: ph.id, width: ph.width, height: ph.height, marks: ph.markup?.length ?? 0 }, summary: `Photo added to issue #${p.issue}`, facts: { marks: ph.markup?.length ?? 0 } };
    }
    // ---- the command line: accept only what needs no re-encoding
    if (!(bytes[0] === 0xff && bytes[1] === 0xd8)) return fail('bad_params', 'Only a JPEG file can be added on the command line (a PNG or another format needs the viewer, which re-encodes it).');
    const size = jpegSize(bytes);
    if (!size) return fail('bad_params', 'The JPEG file could not be read (no size found).');
    const exif = readExif(bytes);
    const orientation = exif.orientation;
    if (orientation && orientation !== 1) return fail('bad_params', `The picture is turned by its Exif orientation (${orientation}). Turn it upright first; the command line does not re-encode pictures. The viewer does it for you.`);
    if (Math.max(size.width, size.height) > PHOTO_MAX_SIDE) return fail('bad_params', `The picture is ${size.width}x${size.height} px; the longest side may be ${PHOTO_MAX_SIDE}. Scale it down first; the command line does not re-encode pictures.`);
    // the photo keeps its own time and position as a minimal EXIF block; Artist, serial numbers, maker notes, software and the thumbnail are cut out
    const meta = metaOf(exif);
    const photo = newPhoto({ width: size.width, height: size.height, caption, origin: 'operator', mime: 'image/jpeg', ...((p.takenAt ?? meta.takenAt) ? { takenAt: (p.takenAt ?? meta.takenAt)! } : {}), ...(meta.lat !== undefined && meta.lon !== undefined ? { lat: meta.lat, lon: meta.lon, ...(meta.alt !== undefined ? { alt: meta.alt } : {}), ...(meta.heading !== undefined ? { heading: meta.heading } : {}), ...(meta.gpsAt ? { gpsAt: meta.gpsAt } : {}) } : {}), ...(markup?.length ? { markup } : {}) });
    photo.data = { base: writeExif(bytes, metaOf(photo)) };
    t.photos = [...(t.photos ?? []), photo];
    ctx.issues!.adopt([t]);
    const { emptyProject } = await import('../bcf/model');
    const { writeBcf } = await import('../bcf/write');
    const { headlessProjectData } = await import('../bcf/projectFile');
    const pd = headlessProjectData(ctx.issues, ctx.partitions as { stored?(): never } | null, []);
    const out = await writeBcf({ ...emptyProject('2.1'), topics: [...ctx.issues!.topics()] as BcfTopic[] }, '2.1', { templates: pd.templates, project: pd });
    await ctx.io.write('issues.bcfzip', out, 'application/octet-stream');
    return { ok: true, value: { issue: p.issue, id: photo.id, width: size.width, height: size.height, marks: markup?.length ?? 0 }, summary: `Photo added to issue #${p.issue}; issues.bcfzip written`, facts: { marks: markup?.length ?? 0 } };
  },
};

export const photoList: OpImpl<{ issue: number }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const t = topicOf(ctx, p.issue);
    if (typeof t === 'string') return fail('bad_params', t);
    const photos = (t.photos ?? []).map((x) => ({ id: x.id, caption: x.caption, takenAt: x.takenAt, width: x.width, height: x.height, marks: x.markup?.length ?? 0, ...(x.lat !== undefined ? { lat: x.lat, lon: x.lon, ...(x.alt !== undefined ? { alt: x.alt } : {}), ...(x.heading !== undefined ? { heading: x.heading } : {}) } : {}) }));
    return { ok: true, value: { issue: p.issue, photos }, summary: `Issue #${p.issue} has ${photos.length} photo${photos.length === 1 ? '' : 's'}`, facts: { photos: photos.length } };
  },
};

export const photoRemove: OpImpl<{ issue: number; id: string }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const t = topicOf(ctx, p.issue);
    if (typeof t === 'string') return fail('bad_params', t);
    const hits = (t.photos ?? []).filter((x) => x.id === p.id || (p.id.length >= 4 && x.id.startsWith(p.id)));
    if (hits.length !== 1) return fail('bad_params', hits.length ? `id: ${p.id} matches ${hits.length} photos; give more characters.` : `id: issue #${p.issue} has no photo ${p.id}.`);
    const id = hits[0]!.id;
    if (ctx.viewer) {
      const svc = ctx.services.get('photos');
      if (!svc) return fail('failed', 'The photos are not installed.');
      const undo = await svc.remove(t.guid, id);
      if (!undo) return fail('bad_params', `id: issue #${p.issue} has no photo ${p.id}.`);
      return { ok: true, value: { issue: p.issue, removed: id }, summary: `Photo removed from issue #${p.issue}`, facts: { removed: 1 }, undo: () => { void undo(); } };
    }
    t.photos = (t.photos ?? []).filter((x) => x.id !== id);
    ctx.issues!.adopt([t]);
    const { emptyProject } = await import('../bcf/model');
    const { writeBcf } = await import('../bcf/write');
    const { headlessProjectData } = await import('../bcf/projectFile');
    const pd = headlessProjectData(ctx.issues, ctx.partitions as { stored?(): never } | null, []);
    const out = await writeBcf({ ...emptyProject('2.1'), topics: [...ctx.issues!.topics()] as BcfTopic[] }, '2.1', { templates: pd.templates, project: pd });
    await ctx.io.write('issues.bcfzip', out, 'application/octet-stream');
    return { ok: true, value: { issue: p.issue, removed: id }, summary: `Photo removed from issue #${p.issue}; issues.bcfzip written`, facts: { removed: 1 } };
  },
};
