// The script of the phone test page (html.ts). Each step says what it does, does it with the code of the real pages, and keeps what it found on this
// phone. Privacy: the position is used here and drawn here; what is kept and what is sent has distances, accuracies and counts, never a place, a picture
// or a name. Nothing is sent by itself. Built by tools/build-field-runtime.mjs to page.gen.ts.

import { writeFieldReturn } from '../bcf/writeField';
import { el } from '../field/dom';
import { funnelHalf, funnelSvg, inFunnel } from '../field/funnel';
import { INSIDE_TEXT, insideApp } from '../field/inside';
import { listenHeading } from '../field/heading';
import { newGuid } from '../field/marks';
import { reencode, thumb } from '../field/photo';
import { canShareFile, downloadFile, shareFile } from '../field/send';
import { getPhoto, getText, putPhoto, putText } from '../field/store';
import { Trace, wayText, wayTo } from '../field/trace';
import type { PhoneTestConfig } from './html';
import { STEPS, WORD, reportText } from './report';
import type { Result, State, Step } from './report';

declare global { interface Window { PT_CONFIG?: PhoneTestConfig } }
const cfg = window.PT_CONFIG!;
const ID = 'phone-test', KEY = `xf-${ID}`;
interface Kept { v: 1; t: number; opened: number; from: string; results: Partial<Record<Step, Result>> }
const parse = (s: string | null): Kept | null => { try { const k = JSON.parse(s ?? 'null') as Kept | null; return k && k.v === 1 && k.results && typeof k.opened === 'number' ? k : null; } catch { return null; } };

document.getElementById('off')!.hidden = true;
void Promise.race([getText(ID, 'state').catch(() => null), new Promise<null>((r) => { setTimeout(() => r(null), 3000); })]).then((s) => start(parse(s)));

function start(two: Kept | null): void {
  let one: Kept | null = null;
  try { one = parse(localStorage.getItem(KEY)); } catch { /* storage refused */ }
  const before = [one, two].filter((x): x is Kept => !!x).sort((a, b) => b.t - a.t)[0] ?? null;
  const nav = (performance.getEntriesByType?.('navigation')[0] as PerformanceNavigationTiming | undefined)?.type ?? '';
  const st: Kept = before ?? { v: 1, t: 0, opened: 0, from: '', results: {} };
  if (nav !== 'reload' || !before) st.opened++;

  const app = document.getElementById('app')!;
  const wrote = { ls: false, idb: false };
  const save = async (): Promise<void> => {
    st.t = Math.max(Date.now(), st.t + 1);
    const text = JSON.stringify(st);
    try { localStorage.setItem(KEY, text); wrote.ls = localStorage.getItem(KEY) === text; } catch { wrote.ls = false; }
    wrote.idb = await putText(ID, 'state', text);
  };
  const say = (k: Step, s: State, text: string): void => { st.results[k] = { s, text }; void save(); paint(); };

  // ---- a section for each step
  const heads = new Map<Step, { chip: HTMLElement; res: HTMLElement }>();
  const section = (title: string, steps: Step[], kids: Array<Node | string>): HTMLElement => {
    const chips = steps.map((k) => { const chip = el('span', { cls: 'st' }), res = el('p', { cls: 'res', id: `r-${k}` }); heads.set(k, { chip, res }); return { chip, res }; });
    const s = el('section', {}, [el('div', { cls: 'hd' }, [el('h2', { text: title }), ...chips.map((c) => c.chip)]), ...kids, ...chips.map((c, i) => (steps[i] === 'walk' ? el('details', { id: 'more' }, [el('summary', { text: 'Details' }), c.res]) : c.res))]);
    app.append(s);
    return s;
  };
  const btn = (id: string, text: string, on: () => void, go = false): HTMLButtonElement => { const b = el('button', { id, text, cls: go ? 'go' : '', attrs: { type: 'button' } }); b.addEventListener('click', on); return b; };
  const row = (...kids: Array<Node | string>): HTMLElement => el('div', { cls: 'row' }, kids);
  const p = (text: string): HTMLElement => el('p', { text });

  app.append(p('Open this page the way your crew gets its pages. Do the steps in this order and send the result at the end. It takes about five minutes, outdoors.'));

  if (insideApp()) app.append(el('p', { id: 'inside', text: `${INSIDE_TEXT} There the compass, GPS and saving a file are often blocked, so the result is about this app, not about the browser of your phone. To test that, open the page in Safari or Chrome. On an iPhone this needs a web address (https).` }));

  // ---- 1 where it was opened, and whether it keeps things
  const from = el('select', { id: 'from', attrs: { 'aria-label': 'Opened from' } }, ['', 'Files', 'Mail', 'WhatsApp', 'Teams', 'Another chat app', 'A web address', 'Another way'].map((x) => el('option', { text: x || 'Choose', attrs: { value: x } })));
  from.value = st.from;
  from.addEventListener('change', () => { st.from = from.value; void save(); paint(); });
  const lost = btn('lost', 'It forgot me', () => say('keep', 'bad', 'Closed and opened again: nothing was kept.'));
  section('1. Close it and open it again', ['keep'], [
    el('label', {}, ['I opened this page from ', from]),
    p('Then close the page completely and open it again in the same way. If this step is still not green, press It forgot me.'), row(lost),
  ]);

  // ---- 2 pictures
  const pics = el('span', { cls: 'row' });
  const shoot = (k: 'photo' | 'selfie', text: string, capture: string): HTMLElement => {
    const i = el('input', { id: `take-${k}`, attrs: { type: 'file', accept: 'image/*', capture, 'aria-label': text } });
    i.addEventListener('change', () => {
      const f = i.files?.[0];
      i.value = '';
      if (!f) return;
      void (async () => {
        try {
          const r = await reencode(f, 1024, 0.8);
          const kept = await putPhoto(ID, k, r.bytes), back = await getPhoto(ID, k);
          pics.append(el('img', { attrs: { src: await thumb(r.bytes), alt: text } }));
          say(k, kept && back ? 'ok' : 'part', `${f.type || 'unknown type'}, ${Math.round(f.size / 1024)} KB, made ${r.w} x ${r.h}, ${Math.round(r.bytes.byteLength / 1024)} KB${kept ? '' : '; the phone does not keep it'}.`);
        } catch (e) { say(k, 'bad', `${f.type || 'unknown type'}: ${e instanceof Error ? e.message : 'it could not be read'}`); }
      })();
    });
    return el('span', { cls: 'file' }, [text, i]);
  };
  section('2. Photo and selfie', ['photo', 'selfie'], [p('The camera should open by itself. The pictures stay on this phone.'), row(shoot('photo', 'Take a photo', 'environment'), shoot('selfie', 'Take a selfie', 'user')), pics]);

  // ---- 3 compass
  let heading: number | null = null, headingAt = 0, how = '', compassOff: (() => void) | null = null, accuracy: number | null = null, count = 0, answer: string | null = null;
  const seen = new Set<number>();
  const NS = 'http://www.w3.org/2000/svg';
  const svg = (tag: string, a: Record<string, string | number>, kids: Array<Node | string> = []): SVGElement => { const e = document.createElementNS(NS, tag); for (const k of Object.keys(a)) e.setAttribute(k, String(a[k])); e.append(...kids); return e; };
  const card = svg('g', {}, [
    ...Array.from({ length: 24 }, (_, i) => svg('line', { x1: 0, y1: -66, x2: 0, y2: i % 6 ? -60 : -54, stroke: '#46505c', 'stroke-width': i % 6 ? 1 : 2.5, transform: `rotate(${i * 15})` })),
    ...['N', 'E', 'S', 'W'].map((t, i) => svg('text', { x: 0, y: -38, 'text-anchor': 'middle', 'font-size': 17, 'font-weight': 700, fill: i ? '#10151c' : '#b3261e', transform: `rotate(${i * 90})` }, [t])),
  ]);
  const rose = svg('svg', { id: 'rose', viewBox: '-75 -75 150 150', role: 'img', 'aria-label': 'Compass' }, [svg('circle', { r: 70, fill: '#f7f9fa', stroke: '#46505c' }), card, svg('path', { d: 'M0 -74l7 14h-14z', fill: '#1558b0' }), svg('text', { id: 'deg', x: 0, y: 7, 'text-anchor': 'middle', 'font-size': 20, 'font-weight': 700 }, ['–'])]);
  const degrees = rose.querySelector('#deg')!;
  const onHeading = (h: number, w: string, a: number | null): void => {
    heading = h; headingAt = Date.now(); how = w; accuracy = a; count++;
    card.setAttribute('transform', `rotate(${-h})`);
    degrees.textContent = `${Math.round(h) % 360}°`;
    drawWay(); drawFunnel();
    const n = seen.size;
    seen.add(Math.floor(h / 45) % 8);
    // the first reading, then each new direction, so that nothing is written for every trembling
    if (seen.size !== n && st.results.compass?.s !== 'ok') compassSay();
  };
  const compassSay = (): void => { const all = seen.size >= 7; say('compass', all ? 'ok' : 'part', `${how === 'heading' ? 'iPhone heading' : 'absolute orientation'}${accuracy !== null ? `, says it is off by ${Math.round(accuracy)}°` : ''}${answer && answer !== 'granted' ? `, although the phone answered ${answer.slice(0, 60)}` : ''}. ${all ? 'It went all the way round.' : 'Turn around once on the spot.'}`); };
  const compassOn = async (): Promise<void> => {
    if (compassOff) return;
    // set at once, so that a second tap does not listen twice
    compassOff = () => undefined;
    count = 0;
    answer = null;
    try { const l = await listenHeading(onHeading); compassOff = l.stop; answer = l.answer; } catch (e) { compassOff = null; say('compass', 'bad', e instanceof Error ? e.message : 'It cannot be read.'); return; }
    setTimeout(() => { if (!count) { compassOff?.(); compassOff = null; say('compass', 'bad', answer === null || answer === 'granted' ? 'The phone gives no direction to this page.' : `The compass was not allowed (${answer.slice(0, 120)}).`); } }, 4000);
  };
  section('3. Turn around with the compass', ['compass'], [p('Hold the phone flat. Start, then turn around once. The red N should stay in the same direction.'), row(btn('compass', 'Start the compass', () => { void compassOn(); }, true)), rose]);

  // ---- 4 the walk
  let trace: Trace | null = null, watch: number | null = null, timer: ReturnType<typeof setInterval> | undefined, spot: { x: number; y: number; far: number } | null = null, hiddenAt = 0, hidden = 0, hides = 0, lock = '', failed = '';
  let backs: number[] = [];
  type Lock = { release(): Promise<void> };
  let wake: Lock | null = null;
  const awake = async (): Promise<void> => {
    const w = (navigator as { wakeLock?: { request(t: 'screen'): Promise<Lock> } }).wakeLock;
    if (!w) { lock = 'the page can not keep the screen on'; return; }
    try { wake = await w.request('screen'); lock = 'the page keeps the screen on'; if (watch === null) void wake.release(); } catch { lock = 'the page was not allowed to keep the screen on'; }
  };
  const map = svg('svg', { id: 'map', role: 'img', 'aria-label': 'Your walk; north is up' });
  const arrow = svg('path', { d: 'M0 -40L24 34L0 20L-24 34z', fill: '#1558b0' });
  const wayB = el('b', { id: 'way-text' }), waySub = el('span', { id: 'way-sub' });
  const way = el('div', { id: 'way', attrs: { hidden: '' } }, [svg('svg', { viewBox: '-48 -48 96 96', 'aria-hidden': 'true' }, [arrow]), wayB, waySub]);
  const num = (id: string, label: string): HTMLElement => el('div', {}, [el('b', { id, text: '–' }), el('span', { text: label })]);
  const nums = el('div', { cls: 'nums', attrs: { hidden: '' } }, [num('n-d', 'Distance'), num('n-t', 'Moving'), num('n-v', 'Speed'), num('n-a', 'GPS off by up to'), num('n-g', 'Longest hole'), num('n-s', 'Start to here')]);
  const note = el('p', { cls: 'res', id: 'walk-note', attrs: { 'aria-live': 'polite' } });
  const go = btn('walk', 'Start the walk', () => { if (watch === null) begin(); else finish(); }, true);
  const pause = btn('pause', 'Pause', () => { const t = Date.now(); if (trace!.paused) trace!.resume(t); else trace!.pause(t); pause.textContent = trace!.paused ? 'Go on' : 'Pause'; draw(); });
  const mark = btn('mark', 'Mark this spot', () => { const h = trace?.here(); if (!h) return; spot = { x: h.x, y: h.y, far: 0 }; draw(); });
  const here = btn('here', 'I am on the spot', () => {
    const w = spot && trace?.now ? wayTo(trace.now, spot) : null;
    if (!w || !spot) return;
    backs.push(w.d); spot.far = 0;
    waysay(); draw();
  });
  const waysay = (): void => {
    const l = [...backs].sort((a, b) => a - b), mid = l[Math.floor((l.length - 1) / 2)]!, acc = trace!.now!.acc;
    say('way', mid <= 5 ? 'ok' : mid <= 12 ? 'part' : 'bad', `Back on the spot the page said ${backs.map((d) => `${d.toFixed(1)} m`).join(', ')} away (GPS said off by up to ${Math.round(acc)} m).`);
  };
  const intro = el('div'), step = el('p', { id: 'walk-step', attrs: { 'aria-live': 'polite' } });
  intro.append(
    p('Outdoors, with the screen on. Start, stand on something you will recognise and press Mark this spot. Walk at least 50 m, around a corner. Then follow the distance and direction back to the spot, and press I am on the spot.'),
    p('Finish there. Your track stays on this page and is gone when you close it.'),
  );
  section('4. Go for a walk', ['walk', 'way'], [
    intro, step, way, row(here, go, pause, mark), map as unknown as HTMLElement, nums, note,
  ]);
  const metres = (d: number): string => (d < 1000 ? `${Math.round(d)} m` : `${(d / 1000).toFixed(2)} km`);
  const clock = (s: number): string => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
  const set = (id: string, t: string): void => { document.getElementById(id)!.textContent = t; };

  function begin(): void {
    if (!('geolocation' in navigator)) { say('walk', 'bad', 'This browser gives no position.'); return; }
    trace = new Trace(); spot = null; backs = []; hidden = 0; hides = 0; failed = ''; hiddenAt = 0; pause.textContent = 'Pause';
    note.textContent = 'Waiting for GPS…';
    // an iPhone asks for the compass only on a tap: this is one
    void compassOn();
    watch = navigator.geolocation.watchPosition((q) => {
      failed = '';
      // our own clock: some phones give the time of a fix in another way
      trace!.add({ lat: q.coords.latitude, lon: q.coords.longitude, acc: q.coords.accuracy, t: Date.now(), speed: q.coords.speed }, heading !== null && Date.now() - headingAt < 2000 ? heading : null);
      note.textContent = '';
      draw();
    }, (e) => {
      failed = e.code === 1 ? 'The position was not allowed.' : e.code === 2 ? 'The phone does not know where it is.' : 'GPS gave nothing in 30 seconds.';
      note.textContent = `${failed} ${e.message ? `(${e.message.slice(0, 120)})` : ''}`;
      if (e.code === 1 && !trace!.now) finish();
    }, { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 });
    timer = setInterval(draw, 1000);
    void awake();
    draw();
  }
  function finish(): void {
    if (watch !== null) navigator.geolocation.clearWatch(watch);
    watch = null; clearInterval(timer);
    void wake?.release().catch(() => undefined); wake = null;
    const t = trace!;
    t.pause(Date.now());
    const s = t.stats(Date.now());
    if (!t.now) { say('walk', 'bad', failed || 'GPS gave no position.'); draw(); return; }
    const good = s.accuracy !== null && s.accuracy <= 10 && s.gaps === 0 && s.distance >= 30;
    say('walk', good ? 'ok' : 'part', [
      `${metres(s.distance)}${s.bySpeed !== null ? ` (${metres(s.bySpeed)} by the speed the phone tells)` : ' (the phone tells no speed)'} in ${clock(s.moving)} moving, ${s.speed === null ? 'speed not known (GPS too poor)' : `${(s.speed * 3.6).toFixed(1)} km/h`}, ${clock(s.elapsed)} in all`,
      `${s.fixes} fixes, off by up to ${Math.round(s.accuracy ?? 0)} m (worst tenth ${Math.round(s.accuracyBad ?? 0)} m), ${s.poor} too poor, ${s.jumps} jumps`,
      `${s.gaps} holes, longest without a fix ${Math.round(s.longestGap)} s, page out of sight ${hides} times for ${Math.round(hidden / 1000)} s, ${lock}`,
      `start to end ${s.startToEnd.toFixed(1)} m`,
      s.compass === null ? 'no compass while walking' : `compass ${Math.abs(Math.round(s.compass))}° ${s.compass < 0 ? 'left' : 'right'} of the walking direction, give or take ${Math.round(s.compassSpread ?? 0)}° (${s.compassSteps} steps)`,
      ...(s.distance < 30 ? ['a short walk: 50 m or more says more'] : []),
    ].join('; ') + '.');
    if (spot && !backs.length) say('way', 'part', 'A spot was marked, but nobody pressed I am on the spot.');
    draw();
  }
  let funnel: SVGElement | null = null;
  // redrawn with each reading of the compass, the map only with each fix
  function drawFunnel(): void {
    const g = funnel?.firstElementChild;
    if (!g) return;
    if (heading === null || Date.now() - headingAt > 5000) { g.replaceChildren(); return; }
    const half = funnelHalf(accuracy), w = spot && trace?.now ? wayTo(trace.now, spot) : null, inside = !!w && inFunnel(heading, w.b, half), is = `${Math.round(half)} ${inside}`;
    if (g.getAttribute('data-is') !== is || !g.firstChild) { g.innerHTML = funnelSvg(half, inside); g.setAttribute('data-is', is); }
    g.setAttribute('transform', `rotate(${heading.toFixed(1)})`);
  }
  function drawWay(): void {
    const w = spot && trace?.now ? wayTo(trace.now, spot) : null;
    way.hidden = !w || watch === null;
    if (!w || !trace?.now) return;
    const live = heading !== null && Date.now() - headingAt < 5000, acc = trace.now.acc;
    wayB.textContent = wayText(w);
    waySub.textContent = w.d <= Math.max(5, acc) ? `Look around: GPS can be off by ${Math.round(acc)} m` : `GPS can be off by ${Math.round(acc)} m. ${live ? (inFunnel(heading!, w.b, funnelHalf(accuracy)) ? 'It is ahead of you' : 'Turn until the arrow points up') : 'Top of the arrow picture is north'}`;
    arrow.setAttribute('transform', `rotate(${(w.b - (live ? heading! : 0)).toFixed(1)})`);
  }
  function draw(): void {
    const on = watch !== null, t = trace;
    go.textContent = on ? 'Finish' : t ? 'Walk again' : 'Start the walk';
    pause.hidden = !on; mark.hidden = !on; here.hidden = !on || !spot;
    mark.disabled = !t?.now; mark.textContent = spot ? 'Mark a new spot' : 'Mark this spot';
    if (spot && t?.now) spot.far = Math.max(spot.far, wayTo(t.now, spot).d);
    // somebody who has not left yet cannot be back
    here.disabled = !spot || spot.far < 15;
    // one thing at a time while walking, so that the way back and the map are on one screen
    intro.hidden = on; step.hidden = !on;
    step.textContent = !t?.now ? '' : !spot ? 'Stand on something you will recognise and press Mark this spot.' : spot.far >= 15 ? 'Go back to the spot. When you stand on it, press I am on the spot.' : backs.length ? 'Press Finish, or walk away and come back once more.' : 'Walk away: at least 50 m, around a corner.';
    map.toggleAttribute('hidden', !t); nums.hidden = !t;
    drawWay();
    if (!t) return;
    const s = t.stats(Date.now());
    set('n-d', metres(s.distance)); set('n-t', clock(s.moving)); set('n-v', s.speed ? `${(s.speed * 3.6).toFixed(1)} km/h` : '–');
    set('n-a', t.now ? `${Math.round(t.now.acc)} m` : '–'); set('n-g', `${Math.round(s.longestGap)} s`); set('n-s', `${s.startToEnd.toFixed(1)} m`);
    const pts = [...t.parts.flat(), ...(t.now ? [t.now] : []), ...(spot ? [spot] : [])];
    map.replaceChildren();
    if (!pts.length) return;
    const W = map.clientWidth || 340, H = 300, xs = pts.map((q) => q.x), ys = pts.map((q) => q.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const k = Math.min((W - 60) / Math.max(20, x1 - x0), (H - 70) / Math.max(20, y1 - y0)), X = (x: number): number => W / 2 + (x - (x0 + x1) / 2) * k, Y = (y: number): number => H / 2 - (y - (y0 + y1) / 2) * k;
    map.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const at = (q: { x: number; y: number }): string => `${X(q.x).toFixed(1)},${Y(q.y).toFixed(1)}`;
    // a hole is dashed: nobody knows what was walked there
    t.parts.forEach((part, i) => { const a = t.parts[i - 1], e = a?.[a.length - 1]; if (e && part[0]) map.append(svg('polyline', { points: `${at(e)} ${at(part[0])}`, fill: 'none', stroke: '#8b96a1', 'stroke-width': 2, 'stroke-dasharray': '4 5' })); });
    t.parts.forEach((part, i) => { const last = i === t.parts.length - 1 && t.now && !t.paused ? [t.now] : []; if (part.length + last.length > 1) map.append(svg('polyline', { points: [...part, ...last].map(at).join(' '), fill: 'none', stroke: '#e8590c', 'stroke-width': 4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' })); });
    const first = t.parts[0]?.[0];
    if (first) map.append(svg('circle', { cx: X(first.x), cy: Y(first.y), r: 6, fill: '#1b7f3b', stroke: '#fff', 'stroke-width': 2 }));
    if (spot) { if (t.now && on) map.append(svg('polyline', { points: `${at(t.now)} ${at(spot)}`, fill: 'none', stroke: '#b3261e', 'stroke-width': 2.5, 'stroke-dasharray': '7 5' })); map.append(svg('path', { d: `M${X(spot.x)} ${Y(spot.y)}l-9 -20a10 10 0 1 1 18 0z`, fill: '#b3261e', stroke: '#fff', 'stroke-width': 1.5 })); }
    if (t.now) {
      const cx = X(t.now.x), cy = Y(t.now.y);
      map.append(svg('circle', { cx, cy, r: Math.max(8, t.now.acc * k), fill: 'rgba(21,88,176,.14)' }));
      if (on) { funnel = svg('g', { id: 'funnel', transform: `translate(${cx.toFixed(1)} ${cy.toFixed(1)})` }, [svg('g', {})]); map.append(funnel); drawFunnel(); }
      map.append(svg('circle', { cx, cy, r: 7, fill: '#1558b0', stroke: '#fff', 'stroke-width': 2 }));
    }
    const bar = [5, 10, 20, 50, 100, 200, 500, 1000].filter((m) => m * k <= W / 2).pop() ?? 5;
    map.append(svg('path', { d: `M12 ${H - 12}v4h${(bar * k).toFixed(1)}v-4`, fill: 'none', stroke: '#10151c', 'stroke-width': 2 }), svg('text', { x: 14, y: H - 17, 'font-size': 13 }, [`${bar} m`]), svg('text', { x: W - 20, y: 34, 'font-size': 14, 'font-weight': 700, 'text-anchor': 'middle', fill: '#b3261e' }, ['N']), svg('path', { d: `M${W - 20} 6l5 13h-10z`, fill: '#b3261e' }));
  }
  document.addEventListener('visibilitychange', () => {
    if (watch === null) return;
    if (document.hidden) { hides++; hiddenAt = Date.now(); } else { if (hiddenAt) hidden += Date.now() - hiddenAt; hiddenAt = 0; void awake(); draw(); }
  });

  // ---- 5 a file
  const makeFile = async (): Promise<File> => {
    const photo = await getPhoto(ID, 'photo'), iso = new Date().toISOString();
    const bytes = await writeFieldReturn([{ guid: newGuid(), title: 'Phone test', status: 'Done', created: cfg.made, comments: [], photos: photo?.byteLength ? [{ guid: newGuid(), date: iso, data: new Uint8Array(photo) }] : [] }], { page: ID, exported: cfg.made, sent: iso, title: 'Phone test' });
    return new File([bytes as BlobPart], 'phone-test.bcfzip', { type: 'application/zip' });
  };
  const can = (['bcfzip', 'json', 'txt'] as const).filter((x) => canShareFile(new File(['x'], `a.${x}`, { type: x === 'bcfzip' ? 'application/zip' : x === 'json' ? 'application/json' : 'text/plain' })));
  const canText = can.length ? `The share sheet takes ${can.map((x) => `.${x}`).join(', ')}` : 'The page can not open the share sheet';
  let tried = '';
  const hand = (share: boolean): void => {
    void (async () => {
      try { const f = await makeFile(); if (share) tried = (await shareFile(f, 'Phone test')) ? 'Shared' : 'Share was stopped'; else { downloadFile(f); tried = 'Saved'; } } catch (e) { tried = `It failed: ${e instanceof Error ? e.message : 'error'}`; }
      arrived.hidden = false; paint();
    })();
  };
  const arrived = el('div', { cls: 'row', attrs: { hidden: '' } }, ['Is phone-test.bcfzip there?', btn('file-yes', 'Yes', () => say('file', 'ok', `${tried}, and it was there. ${canText}.`)), btn('file-no', 'No', () => say('file', 'bad', `${tried}, but it was not there. ${canText}.`))]);
  const share = btn('share', 'Share the file', () => hand(true), true);
  share.hidden = !can.includes('bcfzip');
  section('5. Hand over a file', ['file'], [p('This is the kind of file a crew sends back. Send it to yourself or save it, then look for it.'), row(share, btn('save', 'Save the file', () => hand(false), share.hidden)), arrived]);

  // ---- 6 the office
  if (cfg.to) {
    const to = cfg.to, host = new URL(to).host;
    const b = btn('send', 'Send a test', () => {
      b.disabled = true;
      void (async () => {
        const stop = new AbortController(), t = setTimeout(() => stop.abort(), 10000), began = Date.now();
        try {
          const r = await fetch(to, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=UTF-8' }, body: '{"format":"xray-phone-test/1"}', credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', signal: stop.signal });
          const a = await r.json() as { ok?: unknown; code?: unknown };
          if (a.ok === false && a.code === 'refused') say('send', 'ok', `${host} answered in ${((Date.now() - began) / 1000).toFixed(1)} s.`); else say('send', 'bad', `${host} answered, but not as the office side does (${r.status}).`);
        } catch (e) { say('send', 'bad', `No answer from ${host}: ${e instanceof Error ? `${e.name}, ${e.message}`.slice(0, 160) : 'error'}. ${navigator.onLine ? 'The phone says it is online' : 'The phone is offline'}.`); } finally { clearTimeout(t); b.disabled = false; }
      })();
    }, true);
    section('6. Reach the office', ['send'], [p(`Sends one empty message to ${host}. Nothing is kept there.`), row(b)]);
  }

  // ---- the result
  const box = el('textarea', { id: 'report', attrs: { readonly: '', 'aria-label': 'The result' } });
  const sum = el('span', { cls: 'st', id: 'sum' });
  const report = (): File => new File([box.value], 'phone-test-result.txt', { type: 'text/plain' });
  const copy = btn('copy', 'Copy', () => { box.select(); const done = (): void => { copy.textContent = 'Copied'; setTimeout(() => { copy.textContent = 'Copy'; }, 2000); }; const old = (): void => { if (document.execCommand('copy')) done(); }; if (navigator.clipboard) navigator.clipboard.writeText(box.value).then(done, old); else old(); });
  app.append(el('section', {}, [el('div', { cls: 'hd' }, [el('h2', { text: 'Send the result' }), sum]), p('Send this text to the office. It says which phone and browser this is. It has no position, picture or name.'), row(btn('result', 'Send the result', () => { const f = report(); if (canShareFile(f)) void shareFile(f, 'Phone test'); else downloadFile(f); }, true), copy), box]));

  function paint(): void {
    const r = st.results;
    for (const [k, h] of heads) { const x = r[k]; h.chip.textContent = k === 'photo' || k === 'selfie' || (k === 'walk' && r.way) || k === 'way' ? `${STEPS[k]}: ${x ? WORD[x.s].toLowerCase() : 'to do'}` : x ? WORD[x.s] : 'To do'; if (x) h.chip.setAttribute('data-s', x.s); else h.chip.removeAttribute('data-s'); h.res.textContent = x?.text ?? ''; }
    heads.get('way')!.chip.hidden = !r.way;
    document.getElementById('more')!.hidden = !r.walk;
    if (r.walk?.s === 'bad') document.getElementById('more')!.setAttribute('open', '');
    lost.hidden = r.keep?.s === 'ok';
    const all = [...heads.keys()].filter((k) => k !== 'way' || r.way);
    sum.textContent = `${all.filter((k) => r[k]).length} of ${all.length} done`;
    const d = new Date(), two2 = (n: number): string => String(n).padStart(2, '0');
    box.value = reportText({
      version: cfg.version, at: `${d.getFullYear()}-${two2(d.getMonth() + 1)}-${two2(d.getDate())}`, from: st.from, phone: `${navigator.userAgent}; screen ${screen.width} x ${screen.height}`,
      page: `${location.protocol.replace(':', '')}, ${window.isSecureContext ? 'secure' : 'not secure'}, ${insideApp() ? `inside an app${window.top === window ? '' : ' (in a frame)'}` : 'in a browser'}, opened ${st.opened} times`, results: r, canSend: !!cfg.to,
    });
  }

  void save().then(() => {
    if (!wrote.ls && !wrote.idb) st.results.keep = { s: 'bad', text: 'The phone refuses to keep anything for this page.' };
    else if (before && st.opened > 1 && st.results.keep?.s !== 'ok') st.results.keep = { s: 'ok', text: `Opened again: ${one && two ? 'both copies were there' : `only the copy in ${one ? 'localStorage' : 'IndexedDB'} was there`}.` };
    void save(); paint();
  });
  paint(); draw();
}
