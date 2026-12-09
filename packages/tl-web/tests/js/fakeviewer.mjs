// Test support for the viewer bridge (P2-VP2 S2): an in-process page window, frame and event source,
// and the viewer's side of every message. It is not a served page and not a test file.
//
// `makeEnv()` builds a bridge over fakes and returns the page-side observations (what was fetched,
// posted, swapped, whether the address or a half-filled form changed) and `viewer`, the viewer's
// side. `HOSTILE` is the list of hostile cases of ADR-0033 decision 5: each is dropped with no
// request, no answer and no change.
import { createBridge } from "../../src/tl_web/static/viewerbridge.js";

export const ORIGIN = "https://viewer.example";
export const PROJECT = "P123";
const DOC = "01ARZ3NDEKTSV4RRFFQ69G5FAV";
const REV = "01ARZ3NDEKTSV4RRFFQ69G5FAW";
const OTHER_DOC = "01ARZ3NDEKTSV4RRFFQ69G5FAZ";
const GID = (n) => `2O2Fr$t4X7Zf8NOew3FL${String(n).padStart(2, "0")}`;
export const MODEL = `tlf:1/m/${DOC}@${REV}`;
export const MODEL_E = (n = 1) => `${MODEL}?e=${GID(n)}`;
export const OTHER_MODEL = `tlf:1/m/${OTHER_DOC}@${REV}`;
export const DRAWING = `tlf:1/d/${DOC}@${REV}?p=2`;
export const CAMERA = { view_point: [1, 2, 3], direction: [0, 1, 0], up_vector: [0, 0, 1], field_of_view: 60 };
export const VIEWPOINT = { perspective_camera: CAMERA, components: { selection: [GID(1)] } };
export const PACKET = {
  fragment: MODEL,
  label: "Tower A, structure",
  sources: [{ url: "https://viewer-bytes.example/viewer-bytes/EXAMPLE-TOKEN", mode: "signed" }],
  capabilities: [],
  ttl_seconds: 300,
};
export const RECORDS_HTML = '<ul class="tl-records"><li><a href="/web/p/P123/records/R1">RFI-0001 Pipe clash</a></li></ul>';

// --- blobs --------------------------------------------------------------------------------------

const bytes = (head, size = head.length) => {
  const out = new Uint8Array(size);
  out.set(head);
  return out;
};
export const png = (size = 64) => new Blob([bytes([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a], size)], { type: "image/png" });
export const jpeg = (size = 64) => new Blob([bytes([0xff, 0xd8, 0xff, 0xe0], size)], { type: "image/jpeg" });
export const svgAsPng = () => new Blob(['<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'], { type: "image/png" });
export const htmlAsJpeg = () => new Blob(["<!doctype html><script>alert(1)</script>"], { type: "image/jpeg" });
export const bigPng = () => png(2 * 1024 * 1024 + 1);

// --- responses ----------------------------------------------------------------------------------

export const jsonResponse = (body, status = 200) => ({ ok: status < 400, status, json: async () => body, text: async () => JSON.stringify(body) });
export const htmlResponse = (html, status = 200) => ({ ok: status < 400, status, json: async () => JSON.parse(html), text: async () => html });

class FakeWindow {
  constructor() {
    this.listeners = new Set();
    this.location = { href: "https://tl.example/web/p/P123/rfis", pathname: "/web/p/P123/rfis", assigned: 0, assign: () => (this.location.assigned += 1), replace: () => (this.location.assigned += 1) };
    this.history = { pushed: 0, pushState: () => (this.history.pushed += 1), replaceState: () => (this.history.pushed += 1) };
  }
  addEventListener(type, fn) {
    if (type === "message") this.listeners.add(fn);
  }
  removeEventListener(type, fn) {
    if (type === "message") this.listeners.delete(fn);
  }
  deliver(event) {
    for (const fn of [...this.listeners]) fn(event);
  }
}

// --- the environment ----------------------------------------------------------------------------

export function makeEnv({ navigation = false, respond = null, handOver = "ok", frameOrigin = ORIGIN } = {}) {
  const win = new FakeWindow();
  const posted = []; // what the page posted to the frame: { message, target }
  const fetches = [];
  const swaps = [];
  const handOvers = [];
  const clockState = { now: 1_000_000 };
  const frameWindow = { postMessage: (message, target) => posted.push({ message, target }) };
  const otherWindow = { postMessage: () => {} }; // a second tab, a nested frame
  const frame = { contentWindow: frameWindow };
  const records = { id: "tl-viewer-records" };
  const form = { value: "half-filled" }; // a form the person is filling
  const state = { respond: respond || (async () => jsonResponse({}, 404)) };
  const handlers = {
    handOver:
      handOver === "none"
        ? null
        : async (message) => {
            handOvers.push(message);
            if (handOver === "throw") throw new Error("boom");
            return { ok: true, text: message.type === "attach-view" ? "Attached." : "Created." };
          },
  };
  const bridge = createBridge({
    window: win,
    frame,
    origin: ORIGIN,
    navigation,
    fetch: async (url, init) => {
      fetches.push({ url, init });
      return state.respond(url, init);
    },
    csrf: () => "csrf-token-1",
    clock: () => clockState.now,
    project: PROJECT,
    records,
    swap: (target, html) => swaps.push({ target, html }),
    handlers,
  });

  const envelope = (type, body, { id = "v-1", tl = 1, json, blob, extra } = {}) => {
    const data = { tl, type, id, json: json === undefined ? JSON.stringify(body ?? {}) : json, ...(extra || {}) };
    if (blob !== undefined) data.blob = blob;
    return data;
  };
  const viewer = {
    // the viewer's message as the browser delivers it
    sendRaw(data, { origin = frameOrigin, source = frameWindow, ports } = {}) {
      win.deliver({ origin, source, data, ports: ports || [] });
    },
    send(type, body, options = {}) {
      viewer.sendRaw(envelope(type, body, options), options);
    },
    ready(body = {}, options = {}) {
      viewer.send(
        "ready",
        { viewer_version: "0.1.0", versions: [1], verbs: ["open", "show", "selection-changed", "create-from-selection", "attach-view", "navigate", "need-packet"], ...body },
        { id: "v-ready", ...options },
      );
    },
    envelope,
  };
  const env = {
    win,
    frame,
    frameWindow,
    otherWindow,
    bridge,
    viewer,
    posted,
    fetches,
    swaps,
    handOvers,
    form,
    records,
    state,
    handlers,
    now: () => clockState.now,
    tick: (ms) => (clockState.now += ms),
    // let promises settle (fetch, blob reads, handlers)
    settle: async () => {
      for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setImmediate(resolve));
    },
    // the page-side facts a hostile message must not change
    snapshot: () =>
      JSON.stringify({
        fetches: fetches.length,
        posted: posted.length,
        swaps: swaps.length,
        handOvers: handOvers.length,
        href: win.location.href,
        assigned: win.location.assigned,
        pushed: win.history.pushed,
        form: form.value,
        listeners: win.listeners.size,
        bridge: bridge.state(),
      }),
    types: () => posted.map((p) => p.message.type),
    // a valid `ready` and the page's `hello`
    async handshake() {
      viewer.ready();
      await env.settle();
      return env;
    },
    // a handshake and one canned `open` the page has sent
    async opened(fragment = MODEL) {
      await env.handshake();
      state.respond = async (url) => (url.endsWith("/viewer/open") ? jsonResponse({ ...PACKET, fragment }) : jsonResponse({}, 404));
      await bridge.openFragment(fragment);
      await env.settle();
      return env;
    },
  };
  return env;
}

// --- the hostile cases (ADR-0033 decision 5) ----------------------------------------------------
// Each: { id, name, nav, setup(env), send(env) }. `setup` runs before the snapshot and may send
// valid messages; `send` is the hostile message; the page must then show no change at all.

const ready = async (env) => {
  await env.handshake();
};
const opened = async (env) => {
  await env.opened();
};
const hostileHandOver = (type, extra = {}) => (env) =>
  env.viewer.send(type, { fragment: MODEL_E(), viewpoint: VIEWPOINT }, { id: "h-1", ...extra });

export const HOSTILE = [
  { id: 1, name: "a message from another origin", setup: ready, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E() }, { origin: "https://evil.example" }) },
  { id: 2, name: "the right origin from a window that is not the frame", setup: ready, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E() }, { source: e.otherWindow }) },
  { id: 3, name: "origin null", setup: ready, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E() }, { origin: "null" }) },
  { id: 4, name: "a message before ready", setup: async () => {}, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E() }) },
  { id: 5, name: "an unknown type", setup: ready, send: (e) => e.viewer.send("explode", {}) },
  { id: 6, name: "an unknown tl", setup: ready, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E() }, { tl: 2 }) },
  { id: 7, name: "open from the viewer (wrong direction)", setup: ready, send: (e) => e.viewer.send("open", PACKET) },
  { id: 8, name: "result from the viewer (wrong direction)", setup: ready, send: (e) => e.viewer.send("result", { ok: true, text: "Created." }) },
  { id: 9, name: "json missing", setup: ready, send: (e) => e.viewer.sendRaw({ tl: 1, type: "selection-changed", id: "v-1" }) },
  { id: 10, name: "json not a string", setup: ready, send: (e) => e.viewer.sendRaw({ tl: 1, type: "selection-changed", id: "v-1", json: { fragment: MODEL_E() } }) },
  { id: 11, name: "json over 64 KiB", setup: ready, send: (e) => e.viewer.send("selection-changed", null, { json: JSON.stringify({ fragment: MODEL_E(), pad: "x".repeat(65536) }) }) },
  { id: 12, name: "json that is not JSON", setup: ready, send: (e) => e.viewer.send("selection-changed", null, { json: "{not json" }) },
  { id: 13, name: "a key outside the closed shape", setup: ready, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E(), extra: 1 }) },
  { id: 14, name: "a __proto__ key", setup: ready, send: (e) => e.viewer.send("selection-changed", null, { json: `{"fragment":"${MODEL_E()}","__proto__":{"x":1}}` }) },
  { id: 15, name: "a constructor key", setup: ready, send: (e) => e.viewer.send("selection-changed", null, { json: `{"fragment":"${MODEL_E()}","constructor":{}}` }) },
  { id: 16, name: "a nested __proto__ key in a viewpoint", setup: ready, send: (e) => e.viewer.send("create-from-selection", null, { id: "h-1", json: `{"fragment":"${MODEL_E()}","viewpoint":{"perspective_camera":{"view_point":[1,2,3],"direction":[0,1,0],"up_vector":[0,0,1],"field_of_view":60},"__proto__":{}}}` }) },
  { id: 17, name: "a fragment the parser refuses", setup: ready, send: (e) => e.viewer.send("selection-changed", { fragment: `${MODEL}?b=1.50,0,0,10,10,10` }) },
  { id: 18, name: "a blob on a type that takes none", setup: ready, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E() }, { blob: png() }) },
  { id: 19, name: "a blob over 2 MiB", setup: ready, send: hostileHandOver("create-from-selection", { blob: bigPng() }) },
  { id: 20, name: "a blob that is not a Blob", setup: ready, send: hostileHandOver("create-from-selection", { blob: { type: "image/png", size: 64 } }) },
  { id: 21, name: "a blob that is an SVG named as an image", setup: ready, send: hostileHandOver("create-from-selection", { blob: svgAsPng() }) },
  { id: 22, name: "a blob that is HTML named as an image", setup: ready, send: hostileHandOver("attach-view", { blob: htmlAsJpeg() }) },
  { id: 23, name: "a repeated hand-over id (the first counts)", setup: async (e) => { await ready(e); hostileHandOver("create-from-selection", { blob: png() })(e); await e.settle(); }, send: hostileHandOver("create-from-selection", { blob: png() }) },
  { id: 24, name: "selection-changed over 4 a second", setup: async (e) => { await ready(e); for (let n = 1; n <= 4; n += 1) e.viewer.send("selection-changed", { fragment: MODEL_E(n) }, { id: `s-${n}` }); }, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E(9) }, { id: "s-9" }) },
  { id: 25, name: "hand-overs over 6 a minute", setup: async (e) => { await ready(e); for (let n = 1; n <= 6; n += 1) { e.viewer.send("attach-view", { fragment: MODEL_E(), viewpoint: VIEWPOINT }, { id: `h-${n}` }); e.tick(1000); await e.settle(); } }, send: (e) => e.viewer.send("attach-view", { fragment: MODEL_E(), viewpoint: VIEWPOINT }, { id: "h-7" }) },
  { id: 27, name: "a message after the pane closed", setup: async (e) => { await ready(e); e.bridge.close(); }, send: (e) => e.viewer.send("selection-changed", { fragment: MODEL_E() }) },
  { id: 28, name: "a message after the frame navigated elsewhere", setup: ready, send: (e) => { e.frame.contentWindow = null; e.viewer.send("selection-changed", { fragment: MODEL_E() }, { source: e.frameWindow }); } },
  { id: 29, name: "a second ready (the page answers once)", setup: ready, send: (e) => e.viewer.ready({}, { id: "v-ready-2" }) },
  { id: 30, name: "a navigate while navigation is off", setup: ready, send: (e) => e.viewer.send("navigate", { fragment: MODEL_E() }) },
  { id: 31, name: "hello from the viewer", setup: ready, send: (e) => e.viewer.send("hello", { version: 1, capabilities: [] }) },
  { id: 32, name: "show from the viewer", setup: ready, send: (e) => e.viewer.send("show", { fragment: MODEL_E(), label: "x", mode: "select" }) },
  { id: 33, name: "clear from the viewer", setup: ready, send: (e) => e.viewer.send("clear", {}) },
  { id: 34, name: "close from the viewer", setup: ready, send: (e) => e.viewer.send("close", {}) },
  { id: 35, name: "a navigate of a drawing", nav: true, setup: ready, send: (e) => e.viewer.send("navigate", { fragment: DRAWING }) },
  { id: 36, name: "a navigate with neither s nor e", nav: true, setup: ready, send: (e) => e.viewer.send("navigate", { fragment: `${MODEL}?b=0,0,0,1,1,1` }) },
  { id: 37, name: "a navigate with more than 20 ids", nav: true, setup: ready, send: (e) => e.viewer.send("navigate", { fragment: `${MODEL}?e=${Array.from({ length: 21 }, (_, n) => GID(n)).join(".")}` }) },
  { id: 38, name: "a navigate with a model-less fragment", nav: true, setup: ready, send: (e) => e.viewer.send("navigate", { fragment: MODEL }) },
  { id: 39, name: "a navigate with an address", nav: true, setup: ready, send: (e) => e.viewer.send("navigate", { fragment: MODEL_E(), url: "https://evil.example/" }) },
  { id: 40, name: "a navigate with a record id", nav: true, setup: ready, send: (e) => e.viewer.send("navigate", { fragment: MODEL_E(), record_id: "R1" }) },
  { id: 41, name: "a need-packet with a fragment", setup: opened, send: (e) => e.viewer.send("need-packet", { fragment: MODEL_E() }) },
  { id: 42, name: "a need-packet with a label", setup: opened, send: (e) => e.viewer.send("need-packet", { label: "x" }) },
  { id: 43, name: "a need-packet before the page sent any open", setup: ready, send: (e) => e.viewer.send("need-packet", {}) },
  { id: 44, name: "a need-packet over 1 in 10 seconds", setup: async (e) => { await opened(e); e.viewer.send("need-packet", {}, { id: "n-1" }); await e.settle(); }, send: (e) => { e.tick(2000); e.viewer.send("need-packet", {}, { id: "n-2" }); } },
  { id: 45, name: "a need-packet over 12 in 10 minutes", setup: async (e) => { await opened(e); for (let n = 1; n <= 12; n += 1) { e.viewer.send("need-packet", {}, { id: `n-${n}` }); await e.settle(); e.tick(11_000); } }, send: (e) => e.viewer.send("need-packet", {}, { id: "n-13" }) },
  { id: 46, name: "a navigate over 1 a second", nav: true, setup: async (e) => { await ready(e); e.state.respond = async () => htmlResponse(RECORDS_HTML); e.viewer.send("navigate", { fragment: MODEL_E(1) }, { id: "g-1" }); await e.settle(); }, send: (e) => { e.tick(500); e.viewer.send("navigate", { fragment: MODEL_E(2) }, { id: "g-2" }); } },
  { id: 47, name: "a navigate over 30 in 10 minutes", nav: true, setup: async (e) => { await ready(e); e.state.respond = async () => htmlResponse(RECORDS_HTML); for (let n = 1; n <= 30; n += 1) { e.viewer.send("navigate", { fragment: MODEL_E(n) }, { id: `g-${n}` }); await e.settle(); e.tick(1100); } }, send: (e) => e.viewer.send("navigate", { fragment: MODEL_E(31) }, { id: "g-31" }) },
  { id: 48, name: "a navigate while one is in flight", nav: true, setup: async (e) => { await ready(e); e.state.respond = () => new Promise(() => {}); e.viewer.send("navigate", { fragment: MODEL_E(1) }, { id: "g-1" }); await e.settle(); }, send: (e) => { e.tick(2000); e.viewer.send("navigate", { fragment: MODEL_E(2) }, { id: "g-2" }); } },
  { id: 49, name: "a hand-over with a bloated viewpoint (over 16 KiB)", setup: ready, send: (e) => e.viewer.send("create-from-selection", { fragment: MODEL_E(), viewpoint: { ...VIEWPOINT, title: "t", guid: "g", clipping_planes: [], components: { selection: [GID(1)] }, pad: "x".repeat(17000) } }, { id: "h-1" }) },
  { id: 50, name: "a hand-over with two cameras", setup: ready, send: (e) => e.viewer.send("create-from-selection", { fragment: MODEL_E(), viewpoint: { ...VIEWPOINT, orthogonal_camera: { ...CAMERA, field_of_view: undefined, view_to_world_scale: 2 } } }, { id: "h-1" }) },
];

// --- a tiny DOM for the page start-up ------------------------------------------------------------

export class FakeElement {
  constructor(id, attrs = {}) {
    this.id = id;
    this.attrs = { ...attrs };
    this.children = [];
    this.listeners = {};
  }
  getAttribute(name) {
    return name in this.attrs ? this.attrs[name] : null;
  }
  setAttribute(name, value) {
    this.attrs[name] = String(value);
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  // returns true when no listener cancelled it
  dispatch(type) {
    const event = { type, cancelled: false, preventDefault() { this.cancelled = true; } };
    for (const fn of this.listeners[type] || []) fn(event);
    return !event.cancelled;
  }
  querySelector(selector) {
    return selector === "#tl-viewer-frame" ? this.children.find((c) => c.id === "tl-viewer-frame") || null : null;
  }
  replaceChildren(...nodes) {
    this.children = nodes;
  }
}

// The page of base.html with the pane on, a stand-in for htmx (one GET of /pane per press) and the
// fake window. `pane` is what /pane answers: a frame element, or nothing.
export function makePage({ pane = "frame", navigation = "off", srcOrigin = ORIGIN, storage = null } = {}) {
  const win = new FakeWindow();
  const rail = new FakeElement("tl-viewer-rail", { "aria-expanded": "false" });
  const slot = new FakeElement("tl-viewer-slot");
  const recordsArea = new FakeElement("tl-viewer-records");
  const meta = new FakeElement("csrf", { content: "csrf-token-1" });
  const doc = {
    getElementById: (id) => ({ "tl-viewer-rail": rail, "tl-viewer-slot": slot, "tl-viewer-records": recordsArea })[id] || null,
    querySelector: (selector) => (selector === 'meta[name="csrf-token"]' ? meta : null),
  };
  const frameWindow = { postMessage: () => {} };
  const posted = [];
  frameWindow.postMessage = (message, target) => posted.push({ message, target });
  const requests = [];
  const fetches = [];
  if (storage) win.localStorage = storage;
  const page = {
    win, doc, rail, slot, recordsArea, posted, requests, fetches, frameWindow,
    // pressing the rail: htmx fires `htmx:beforeRequest`, and unless it is cancelled makes one GET
    // of /pane and swaps its answer into the slot
    press() {
      if (!rail.dispatch("htmx:beforeRequest")) return;
      requests.push(`GET /web/p/${PROJECT}/pane`);
      slot.children = [];
      if (pane === "frame") {
        const frame = new FakeElement("tl-viewer-frame", {
          src: `${srcOrigin}/`,
          "data-origin": ORIGIN,
          "data-navigation": navigation,
        });
        frame.contentWindow = frameWindow;
        slot.children = [frame];
      }
      slot.dispatch("htmx:afterSwap");
    },
    fetch: async (url, init) => {
      fetches.push({ url, init });
      return jsonResponse({}, 404);
    },
  };
  return page;
}
