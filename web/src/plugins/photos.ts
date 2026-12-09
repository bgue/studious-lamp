// Photos on issues (docs-features/issues.md, "Photos"): the plugin joins the BCF controller, the Issues panel and the toolbar.
//   - the service (photos/service.ts) with the browser codec and the IndexedDB store (photos/store.ts);
//   - the photo strip in the issue detail (the Issues sheet, the issue details in the Properties tab), the "Start from a photo" part of quick create,
//     the camera button of the toolbar ("add to which issue"), paste and drop;
//   - hooks of the BCF controller: the pictures come out of the store for an export and go into it after an import;
//   - the pin hover card: the first photo's thumbnail.
// Installs after the field issues plugin (it adds to the controllers they made). The `photos` service and window.__xrayPhotos are the seams.

import type { AppPlugin, ViewerApp } from '../app';
import { registerTool } from '../tools/registry';
import { bcfController } from './bcf';
import type { BcfTopic, Vec3 } from '../bcf/model';
import { ifcToViewer } from '../bcf/model';
import { browserCodec, flattenJpeg } from '../photos/browser';
import { DeferredPhotoStore } from '../photos/store';
import { PhotoService } from '../photos/service';
import { byTaken } from '../photos/model';
import { metaOf, writeExif } from '../photos/exif';
import { PhotoUi } from '../photos/ui';
import type { PhotoUiCtx } from '../photos/ui';
import type { PhotosApi } from '../photos/api';
import { enuOf, enuToViewer } from '../map/geo';
import { pushOwnUndo } from '../ops/ownUndo';
import { el } from '../ui/dom';

declare global {
  interface Window {
    __xrayPhotos?: PhotosApi;
  }
}

const PHONE = '(max-width: 700px)';
const CAMERA_ICON = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h3l1.6-2.4h6.8L17 8h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.6"/></svg>';

export const photosPlugin: AppPlugin = {
  name: 'photos',
  install(app: ViewerApp): void {
    const bcf = bcfController();
    const issues = app.services.get('issues')?.controller;
    if (!bcf || !issues) return;
    const store = new DeferredPhotoStore();
    const service = new PhotoService(
      { topic: (g) => bcf.topic(g), touch: (t) => bcf.touch(t) },
      store,
      browserCodec,
      (base, shapes, maxSide, quality) => flattenJpeg(base, shapes, { maxSide, quality }),
    );
    bcf.photoHooks = service.hooks();
    const mq = window.matchMedia ? window.matchMedia(PHONE) : null;
    const coarse = window.matchMedia ? window.matchMedia('(pointer: coarse)') : null;
    const isPhone = (): boolean => !!mq?.matches || !!coarse?.matches;

    const targetPoint = (): Vec3 => {
      const t = app.renderer.controls.target;
      return [t.x, t.y, t.z];
    };
    const ctx: PhotoUiCtx = {
      service,
      topics: () => bcf.currentTopics,
      topic: (g) => bcf.topic(g),
      selected: () => bcf.selectedTopic,
      nearest: () => {
        const here = targetPoint();
        const d = (t: BcfTopic): number => {
          const p = bcf.pinPoint(t);
          return p ? Math.hypot(p[0] - here[0], p[1] - here[1], p[2] - here[2]) : Infinity;
        };
        return [...bcf.currentTopics].sort((a, b) => d(a) - d(b));
      },
      newIssue: (title) => {
        if (!app.loaded) return null;
        const t = bcf.createTopic({ title, type: 'Issue', viewpoint: false, snapshot: false });
        return t;
      },
      placePin: (guid, lat, lon) => {
        const g = window.__xrayMap?.georef();
        if (!g || !app.loaded) return false;
        const [e, n] = enuOf(lat, lon, g.lat, g.lon);
        const [x, z] = enuToViewer(g, e, n);
        const t = bcf.topic(guid);
        const old = t?.pin ? ifcToViewer(t.pin.position, bcf.shift) : null;
        bcf.setPin(guid, [x, old ? old[1] : targetPoint()[1], z]);
        return true;
      },
      hasGeoref: () => !!window.__xrayMap?.georef(),
      open: (g) => { app.services.get('issues')?.openIssue(g); },
      say: (text) => bcf.setStatus(text),
      pushUndo: (label, undo) => pushOwnUndo(label, undo),
      isPhone,
    };
    const ui = new PhotoUi(ctx);
    issues.photos = { strip: (t) => ui.strip(t) };
    service.onChange(() => issues.emit());

    // ---- the service for other features and the tests
    const api: PhotosApi = {
      service,
      ui,
      list: (g) => service.photosOf(g).map((p) => ({ id: p.id, caption: p.caption, takenAt: p.takenAt, width: p.width, height: p.height, marks: p.markup?.length ?? 0, ...(p.lat !== undefined ? { lat: p.lat, lon: p.lon! } : {}) })),
      async add(g, bytes, o = {}) {
        const r = await service.addBytes(g, bytes, { origin: 'operator', ...(o.caption ? { caption: o.caption } : {}), ...(o.takenAt ? { takenAt: o.takenAt } : {}), ...(o.markup?.length ? { markups: [o.markup] } : {}) });
        return r.photos[0]!;
      },
      remove: (g, id) => service.remove(g, id),
      async thumb(g) {
        const p = service.photosOf(g)[0];
        return p ? service.url(p.id, 'thumb') : null;
      },
      async pictures(g, maxSide) {
        const out = [];
        for (const p of service.photosOf(g)) {
          const base = await service.bytes(p.id, 'base');
          if (!base) continue;
          // the canvas writes no EXIF: the photo's own time and position go back into the exported picture
          const jpeg = writeExif(await flattenJpeg(base, p.markup, { maxSide, quality: 0.8 }), metaOf(p));
          const long = Math.max(p.width, p.height);
          const s = Math.min(1, maxSide / long);
          out.push({ id: p.id, caption: p.caption, takenAt: p.takenAt, ...(p.lat !== undefined ? { lat: p.lat, lon: p.lon! } : {}), jpeg, width: Math.max(1, Math.round(p.width * s)), height: Math.max(1, Math.round(p.height * s)) });
        }
        return out;
      },
      usage: () => service.usage(),
    };
    app.services.provide('photos', api);
    window.__xrayPhotos = api;

    // ---- the camera button of the toolbar: add to which issue
    registerTool({
      id: 'photo', label: 'Photo', title: 'Take or choose a photo and add it to an issue (or start a new one)', icon: CAMERA_ICON, order: 96,
      host: { open: () => ui.chooser(), close: () => ui.closeChooser(), isOpen: () => ui.chooserOpen },
    });

    // ---- paste a picture onto the selected issue
    document.addEventListener('paste', (e) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
      const g = bcf.selectedTopic;
      if (!g || !bcf.topic(g) || !bcf.inScope(bcf.topic(g)!)) return;
      ui.paste(e, g);
    });

    // ---- the pin hover card: the first photo's thumbnail
    const card = el('div', 'ph-pincard', { 'data-photo-pincard': '' });
    card.style.cssText = 'position:fixed;z-index:1500;display:none;pointer-events:none;background:#121722;color:#e8edf3;border:1px solid #2b3446;border-radius:8px;padding:4px;font:12px system-ui,sans-serif;max-width:180px;box-shadow:0 4px 14px rgba(0,0,0,.4)';
    document.body.appendChild(card);
    let cardFor: string | null = null;
    bcf.pinHover = (guid, x, y) => {
      cardFor = guid;
      const t = guid ? bcf.topic(guid) : undefined;
      if (!guid || !t?.photos?.length) { card.style.display = 'none'; return; }
      void service.url(byTaken(t.photos)[0]!.id, 'thumb').then((u) => {
        if (cardFor !== guid || !u) return;
        card.textContent = '';
        const img = el('img', undefined, { src: u, alt: 'First photo', draggable: 'false' });
        img.style.cssText = 'display:block;width:160px;max-height:120px;object-fit:cover;border-radius:5px';
        card.append(img, el('div', undefined, undefined, `${t.photos!.length} photo${t.photos!.length === 1 ? '' : 's'}`));
        card.style.left = `${Math.min(x + 14, window.innerWidth - 190)}px`;
        card.style.top = `${Math.max(4, y - 150)}px`;
        card.style.display = 'block';
      });
    };
  },
};
