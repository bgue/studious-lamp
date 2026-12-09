// The viewer bridge (ADR-0033 decision 5; P2-VP2 S2): how the page talks to the owner's viewer.
// The viewer runs in a sandboxed frame on its own origin and is untrusted content. Nothing crosses
// but messages of version 1, twelve types, each with a closed shape (a mirror of
// docs/reference/viewer-contract/bridge-messages.schema.json). The page accepts a message only from
// the frame's own window and the one configured origin, drops every other silently (no answer, no
// request, no change), and posts only to that origin, never "*". No eval, no innerHTML of anything
// that came in a message; the only markup ever inserted is the server's own list (swap).
//
// The version 1 shapes are frozen at the merge of this file: a change is `tl: 2` and an owner decision.
//
// For the pieces that call in (MOD-2, MOD-3, PANEL):
//   openFragment(fragment, {id})  ask the server for an open packet and send `open` (a Promise<boolean>)
//   follow(fragment, mode, label?) / clearFollow()  send `show` / `clear` (only while navigation is on)
//   handlers.handOver(message)    MOD-3 sets it: gets {type, id, fragment, viewpoint, blob} and returns
//                                 (a Promise of) {ok, text}, text one of the five fixed texts; with
//                                 none set, or on a throw, the viewer is answered "That did not work."

export const TL_VERSION = 1;
const ID_RE = /^[A-Za-z0-9_-]{1,64}$/;
const MAX_JSON = 65536;
const MAX_BLOB = 2 * 1024 * 1024;
const MAX_VIEWPOINT = 16 * 1024;
const MAX_FRAGMENT = 6000;
const MAX_ELEMENTS = 200;
const MAX_NAVIGATE_ELEMENTS = 20;
const ENVELOPE_KEYS = ["tl", "type", "id", "json", "blob"];
const VIEWER_TO_PAGE = new Set(["ready", "selection-changed", "create-from-selection", "attach-view", "navigate", "need-packet"]);
const PAGE_TO_VIEWER = new Set(["hello", "open", "show", "clear", "close", "result"]);
const HAND_OVERS = new Set(["create-from-selection", "attach-view"]);
const VERBS = new Set(["open", "show", "selection-changed", "create-from-selection", "attach-view", "navigate", "need-packet"]);
const SHOW_MODES = new Set(["select", "highlight", "isolate"]);
export const RESULT_TEXTS = ["Created.", "Attached.", "That location is not available.", "That did not work.", "Shown on the page."];
const FAILED = { ok: false, text: "That did not work." };
const SHOWN = { ok: true, text: "Shown on the page." };

// --- the fragment grammar (a mirror of tl_core.locators.fragment; frozen with it) -----------------

const RECORD_ID = /^[0-9A-HJKMNP-TV-Z]{26}$/;
const GID = /^[0-3][0-9A-Za-z_$]{21}$/;
const PAGE = /^[1-9][0-9]{0,3}$/;
// an optional minus, an integer without a leading zero (at most 7 digits), at most 4 fraction digits,
// the last of them not a zero
const NUMBER = /^-?(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{0,3}[1-9])?$/;
const MODEL_KEYS = ["s", "e", "b", "c"];
const DRAWING_KEYS = ["p", "r"];

// A number as an integer of ten-thousandths (exact, so the order checks need no float), or null.
function scaled(text) {
  if (!NUMBER.test(text) || (text.startsWith("-0") && !text.includes("."))) return null;
  const negative = text.startsWith("-");
  const [whole, fraction = ""] = (negative ? text.slice(1) : text).split(".");
  const value = Number(whole) * 10000 + Number(fraction.padEnd(4, "0"));
  return negative ? -value : value;
}

function numbers(text, count) {
  const parts = text.split(",");
  if (parts.length !== count) return null;
  const out = parts.map(scaled);
  return out.some((n) => n === null) ? null : out;
}

function valueOk(kind, key, value) {
  if (key === "s") return RECORD_ID.test(value);
  if (key === "e") {
    const ids = value.split(".");
    return ids.length <= MAX_ELEMENTS && ids.every((id) => GID.test(id)) && new Set(ids).size === ids.length;
  }
  if (key === "b") {
    const n = numbers(value, 6);
    return n !== null && n[0] < n[3] && n[1] < n[4] && n[2] < n[5];
  }
  if (key === "c") {
    const mode = value.split(",", 1)[0];
    const n = mode === "p" || mode === "o" ? numbers(value.slice(2), 10) : null;
    if (n === null || value.charAt(1) !== ",") return false;
    return mode === "p" ? n[9] >= 10000 && n[9] <= 1790000 : n[9] > 0;
  }
  if (key === "p") return PAGE.test(value);
  const r = numbers(value, 4); // key "r": a region of a drawing page, in 0..1
  return r !== null && r.every((v) => v >= 0 && v <= 10000) && r[0] < r[2] && r[1] < r[3];
}

// The parts of a fragment, or null when the string is not exactly one in canonical form.
export function parseFragment(text) {
  if (typeof text !== "string" || text.length === 0 || text.length > MAX_FRAGMENT) return null;
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    if (code < 0x20 || code > 0x7e) return null;
  }
  if (text.includes("%") || !text.startsWith("tlf:1/")) return null;
  const kind = text.charAt(6);
  if ((kind !== "m" && kind !== "d") || text.charAt(7) !== "/") return null;
  const rest = text.slice(8);
  const question = rest.indexOf("?");
  const head = question < 0 ? rest : rest.slice(0, question);
  const at = head.indexOf("@");
  if (at < 0) return null;
  const doc = head.slice(0, at);
  const rev = head.slice(at + 1);
  if (!RECORD_ID.test(doc) || (rev !== "~" && !RECORD_ID.test(rev))) return null;
  const params = Object.create(null);
  if (question >= 0) {
    const order = kind === "m" ? MODEL_KEYS : DRAWING_KEYS;
    let last = -1;
    for (const param of rest.slice(question + 1).split("&")) {
      const equals = param.indexOf("=");
      if (equals < 0 || equals === param.length - 1) return null;
      const key = param.slice(0, equals);
      const at2 = order.indexOf(key);
      if (at2 <= last) return null; // unknown, of the other kind, repeated or out of order
      last = at2;
      params[key] = param.slice(equals + 1);
    }
    if ("r" in params && !("p" in params)) return null;
    for (const key of Object.keys(params)) if (!valueOk(kind, key, params[key])) return null;
  }
  return { kind, doc, rev, params, place: `${kind}/${doc}@${rev}` };
}

export function fragmentOk(text) {
  return parseFragment(text) !== null;
}

// What `navigate` may carry: a model fragment with `s` or with `e` of at most 20 ids.
export function navigateFragmentOk(text) {
  const parsed = parseFragment(text);
  if (parsed === null || parsed.kind !== "m") return false;
  const first = Object.keys(parsed.params)[0];
  if (first !== "s" && first !== "e") return false;
  return !("e" in parsed.params) || parsed.params.e.split(".").length <= MAX_NAVIGATE_ELEMENTS;
}

// --- the closed shapes (a mirror of the schema) -----------------------------------------------

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const isNumber = (v) => typeof v === "number" && Number.isFinite(v);
const isText = (v, min, max) => typeof v === "string" && v.length >= min && v.length <= max;
const closed = (o, allowed, required) =>
  isObject(o) && Object.keys(o).every((k) => allowed.includes(k)) && required.every((k) => own(o, k));
const isVec3 = (v) => Array.isArray(v) && v.length === 3 && v.every(isNumber);
const unique = (list) => new Set(list).size === list.length;

// `__proto__` or `constructor` as a key anywhere, or a body nested too deep to be a real one.
function hasBadKey(value, depth = 0) {
  if (depth > 32) return true;
  if (Array.isArray(value)) return value.some((item) => hasBadKey(item, depth + 1));
  if (!isObject(value)) return false;
  return Object.keys(value).some((k) => k === "__proto__" || k === "constructor" || hasBadKey(value[k], depth + 1));
}

function cameraOk(camera, scaleKey) {
  if (!closed(camera, ["view_point", "direction", "up_vector", scaleKey], ["view_point", "direction", "up_vector", scaleKey])) return false;
  if (!isVec3(camera.view_point) || !isVec3(camera.direction) || !isVec3(camera.up_vector)) return false;
  const scale = camera[scaleKey];
  if (!isNumber(scale)) return false;
  return scaleKey === "field_of_view" ? scale >= 1 && scale <= 179 : scale > 0;
}

export function viewpointOk(vp) {
  const keys = ["guid", "title", "perspective_camera", "orthogonal_camera", "clipping_planes", "components"];
  if (!closed(vp, keys, [])) return false;
  if (own(vp, "perspective_camera") === own(vp, "orthogonal_camera")) return false; // exactly one camera
  if (own(vp, "guid") && !isText(vp.guid, 0, 64)) return false;
  if (own(vp, "title") && !isText(vp.title, 0, 120)) return false;
  if (own(vp, "perspective_camera") && !cameraOk(vp.perspective_camera, "field_of_view")) return false;
  if (own(vp, "orthogonal_camera") && !cameraOk(vp.orthogonal_camera, "view_to_world_scale")) return false;
  if (own(vp, "clipping_planes")) {
    const planes = vp.clipping_planes;
    const planeOk = (p) => closed(p, ["location", "direction"], ["location", "direction"]) && isVec3(p.location) && isVec3(p.direction);
    if (!Array.isArray(planes) || planes.length > 6 || !planes.every(planeOk)) return false;
  }
  if (own(vp, "components")) {
    if (!closed(vp.components, ["selection"], ["selection"])) return false;
    const selection = vp.components.selection;
    if (!Array.isArray(selection) || selection.length > MAX_ELEMENTS) return false;
    if (!selection.every((g) => typeof g === "string" && GID.test(g)) || !unique(selection)) return false;
  }
  return new TextEncoder().encode(JSON.stringify(vp)).length <= MAX_VIEWPOINT;
}

const handOverOk = (b) => closed(b, ["fragment", "viewpoint"], ["fragment", "viewpoint"]) && fragmentOk(b.fragment) && viewpointOk(b.viewpoint);
const emptyOk = (b) => isObject(b) && Object.keys(b).length === 0;
const capabilitiesOk = (c) => Array.isArray(c) && c.length <= 1 && c.every((x) => x === "navigate") && unique(c);

export function openPacketOk(b) {
  if (!closed(b, ["fragment", "label", "sources", "capabilities", "ttl_seconds"], ["fragment", "label", "sources", "capabilities"])) return false;
  if (!fragmentOk(b.fragment) || !isText(b.label, 1, 120) || !capabilitiesOk(b.capabilities)) return false;
  if (!Array.isArray(b.sources) || b.sources.length < 1 || b.sources.length > 20) return false;
  const sourceOk = (s) =>
    closed(s, ["url", "mode"], ["url", "mode"]) &&
    typeof s.url === "string" && s.url.length <= 2000 && /^https:\/\/[^\s@/]+(\/\S*)?$/.test(s.url) &&
    (s.mode === "signed" || s.mode === "external");
  if (!b.sources.every(sourceOk)) return false;
  const ttl = b.ttl_seconds;
  if (own(b, "ttl_seconds") && !(Number.isInteger(ttl) && ttl >= 60 && ttl <= 900)) return false;
  return !b.sources.some((s) => s.mode === "signed") || own(b, "ttl_seconds");
}

// The body of each message type: true when it matches the closed shape of its type.
const BODIES = {
  ready: (b) =>
    closed(b, ["viewer_version", "versions", "verbs"], ["viewer_version", "versions", "verbs"]) &&
    isText(b.viewer_version, 1, 40) &&
    Array.isArray(b.versions) && b.versions.length >= 1 && b.versions.length <= 4 && b.versions.every((v) => v === 1) && unique(b.versions) &&
    Array.isArray(b.verbs) && b.verbs.length <= 7 && b.verbs.every((v) => VERBS.has(v)) && unique(b.verbs),
  "selection-changed": (b) => closed(b, ["fragment"], ["fragment"]) && fragmentOk(b.fragment),
  "create-from-selection": handOverOk,
  "attach-view": handOverOk,
  navigate: (b) => closed(b, ["fragment"], ["fragment"]) && navigateFragmentOk(b.fragment),
  "need-packet": emptyOk,
};

// A blob is a PNG or a JPEG by its first bytes (never by its declared type).
async function imageBlobOk(blob) {
  const head = new Uint8Array(await blob.slice(0, 8).arrayBuffer());
  const png = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
  const isPng = head.length >= 8 && png.every((byte, i) => head[i] === byte);
  const isJpeg = head.length >= 3 && head[0] === 0xff && head[1] === 0xd8 && head[2] === 0xff;
  return isPng || isJpeg;
}

// Sliding windows: `take(now)` is true (and counts) only when every `[max, ms]` rule still has room.
function limiter(...rules) {
  let stamps = [];
  return (now) => {
    const widest = Math.max(...rules.map(([, ms]) => ms));
    stamps = stamps.filter((t) => now - t < widest);
    if (rules.some(([max, ms]) => stamps.filter((t) => now - t < ms).length >= max)) return false;
    stamps.push(now);
    return true;
  };
}

// --- the bridge -------------------------------------------------------------------------------

let current = null;
export const handlers = { handOver: null }; // MOD-3 sets handOver; read at each hand-over

export function createBridge(options) {
  const { window: win, frame, origin, fetch: doFetch } = options;
  const clock = options.clock || (() => Date.now());
  const navigation = options.navigation === true; // read once; no message can change it
  const project = options.project || "";
  const hooks = options.handlers || handlers;
  const swap = options.swap || ((target, html) => win.htmx.swap(target, html, { swapStyle: "innerHTML" }));
  const csrf = () => (typeof options.csrf === "function" ? options.csrf() : options.csrf || "");
  const takeSelection = limiter([4, 1000]);
  const takeHandOver = limiter([6, 60000]);
  const takeNeed = limiter([1, 10000], [12, 600000]);
  const takeNavigate = limiter([1, 1000], [30, 600000]);
  const takeShow = limiter([4, 1000]);
  const takeClear = limiter([4, 1000]);
  const seenIds = new Set();
  let isClosed = false;
  let isReady = false;
  let counter = 0;
  let openSeq = 0;
  let lastOpen = null; // { fragment, place, label } of the last `open` the page sent
  let pending = null; // an openFragment called before `ready`
  let inFlight = false;
  let selection = null;

  function post(type, body, id) {
    const target = frame.contentWindow;
    if (isClosed || !target) return;
    counter += 1;
    target.postMessage({ tl: TL_VERSION, type, id: id || `p-${counter}`, json: JSON.stringify(body) }, origin);
  }

  const form = (fields) => new URLSearchParams(fields).toString();
  const postForm = (path, fields) =>
    doFetch(`/web/p/${project}/viewer/${path}`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRF-Token": csrf(), "Content-Type": "application/x-www-form-urlencoded" },
      body: form(fields),
    });

  // The fetch and the checks of one open: { ok, refused, stale }; posts `open` only on success. A
  // stale answer (the pane closed, or a newer open began) is dropped and never closes the viewer.
  async function fetchOpen(fragment, id) {
    openSeq += 1;
    const mine = openSeq;
    let response;
    try {
      response = await postForm("open", { fragment });
    } catch {
      return { ok: false, refused: false, stale: mine !== openSeq };
    }
    if (isClosed || mine !== openSeq) return { ok: false, refused: false, stale: true };
    if (!response.ok) return { ok: false, refused: response.status >= 400 && response.status < 500, stale: false };
    let packet;
    try {
      packet = await response.json();
    } catch {
      return { ok: false, refused: false, stale: mine !== openSeq };
    }
    if (isClosed || mine !== openSeq) return { ok: false, refused: false, stale: true };
    if (hasBadKey(packet) || !openPacketOk(packet)) return { ok: false, refused: false, stale: false };
    post("open", packet, id);
    lastOpen = { fragment: packet.fragment, place: parseFragment(packet.fragment).place, label: packet.label };
    return { ok: true, refused: false, stale: false };
  }

  // The page asks the server for a place and hands the answer to the viewer unchanged.
  async function openFragment(fragment, opts) {
    if (isClosed || !fragmentOk(fragment)) return false;
    if (!isReady) {
      return new Promise((resolve) => {
        if (pending) pending.resolve(false);
        pending = { fragment, opts, resolve };
      });
    }
    const done = await fetchOpen(fragment, opts && opts.id);
    if (done.refused && !done.stale) post("close", {});
    return done.ok;
  }

  async function reopen(id) {
    const done = await fetchOpen(lastOpen.fragment, id);
    if (!done.ok && !done.stale) post("close", {});
  }

  function follow(fragment, mode, label) {
    if (isClosed || !navigation || !isReady || lastOpen === null || !SHOW_MODES.has(mode)) return false;
    const parsed = parseFragment(fragment);
    if (parsed === null || parsed.place !== lastOpen.place) return false; // the same model and revision only
    const text = label === undefined ? lastOpen.label : label;
    if (!isText(text, 1, 120) || !takeShow(clock())) return false;
    post("show", { fragment, label: text, mode });
    return true;
  }

  function clearFollow() {
    if (isClosed || !navigation || !isReady || !takeClear(clock())) return false;
    post("clear", {});
    return true;
  }

  async function handOver(type, id, body, blob) {
    if (blob && !(await imageBlobOk(blob))) return;
    if (isClosed) return;
    const message = { type, id, fragment: body.fragment, viewpoint: body.viewpoint, blob: blob || null };
    let result = FAILED;
    try {
      const handler = hooks.handOver;
      const answer = typeof handler === "function" ? await handler(message) : FAILED;
      if (isObject(answer) && typeof answer.ok === "boolean" && RESULT_TEXTS.includes(answer.text)) {
        result = { ok: answer.ok, text: answer.text };
      }
    } catch {
      result = FAILED;
    }
    post("result", result, id);
  }

  async function navigate(id, fragment) {
    inFlight = true;
    let result = FAILED;
    try {
      const response = await postForm("records", { fragment });
      if (isClosed) return;
      if (response.ok && options.records) {
        const html = await response.text();
        if (isClosed) return;
        swap(options.records, html); // the server's own list: the only markup inserted
        result = SHOWN;
      }
    } catch {
      result = FAILED;
    } finally {
      inFlight = false;
    }
    post("result", result, id);
  }

  function dispatch(message, body) {
    const { type, id, blob } = message;
    if (type === "ready") {
      if (isReady) return; // the page answers the first one only
      isReady = true;
      post("hello", { version: TL_VERSION, capabilities: navigation ? ["navigate"] : [] }, id);
      if (pending) {
        const waiting = pending;
        pending = null;
        openFragment(waiting.fragment, waiting.opts).then(waiting.resolve);
      }
    } else if (type === "selection-changed") {
      if (takeSelection(clock())) selection = body.fragment; // no server call
    } else if (HAND_OVERS.has(type)) {
      if (seenIds.has(id) || !takeHandOver(clock())) return;
      seenIds.add(id);
      handOver(type, id, body, blob);
    } else if (type === "need-packet") {
      if (lastOpen === null || !takeNeed(clock())) return;
      reopen(id);
    } else if (type === "navigate") {
      if (!navigation || inFlight || !takeNavigate(clock())) return;
      navigate(id, body.fragment);
    }
  }

  function handle(event) {
    if (isClosed || event.origin !== origin) return;
    const target = frame.contentWindow;
    if (!target || event.source !== target) return; // the frame's own window only; ports are never read
    const data = event.data;
    if (!isObject(data) || ![null, Object.prototype].includes(Object.getPrototypeOf(data))) return;
    if (!Object.keys(data).every((k) => ENVELOPE_KEYS.includes(k))) return;
    if (data.tl !== TL_VERSION || typeof data.type !== "string" || typeof data.id !== "string") return;
    if (!VIEWER_TO_PAGE.has(data.type) || !ID_RE.test(data.id)) return; // also the wrong direction
    if (!isReady && data.type !== "ready") return;
    if (typeof data.json !== "string" || data.json.length > MAX_JSON) return;
    let blob = null;
    if (own(data, "blob")) {
      if (!HAND_OVERS.has(data.type) || typeof Blob === "undefined" || !(data.blob instanceof Blob)) return;
      if (data.blob.size < 1 || data.blob.size > MAX_BLOB) return;
      blob = data.blob;
    }
    const body = JSON.parse(data.json);
    if (hasBadKey(body) || !BODIES[data.type](body)) return;
    dispatch({ type: data.type, id: data.id, blob }, body);
  }

  function onMessage(event) {
    try {
      handle(event);
    } catch {
      // every drop is silent
    }
  }
  win.addEventListener("message", onMessage);

  // The pane collapsed: tell the viewer to free its memory, stop listening, drop everything after.
  function close() {
    if (isClosed) return;
    if (isReady) post("close", {});
    isClosed = true;
    win.removeEventListener("message", onMessage);
    if (pending) pending.resolve(false);
    pending = null;
  }

  return {
    openFragment,
    follow,
    clearFollow,
    close,
    state: () => ({ closed: isClosed, ready: isReady, navigation, opened: lastOpen !== null, selection }),
  };
}

// --- what the other pieces call ---------------------------------------------------------------

export const openFragment = (fragment, opts) => (current ? current.openFragment(fragment, opts) : Promise.resolve(false));
export const follow = (fragment, mode, label) => (current ? current.follow(fragment, mode, label) : false);
export const clearFollow = () => (current ? current.clearFollow() : false);

// --- the page start-up --------------------------------------------------------------------------

const ORIGIN_ATTR = /^https?:\/\/[a-z0-9.-]{1,253}(:[0-9]{1,5})?$/;

// The rail and the slot of base.html. Nothing is requested until the person presses the rail
// (htmx does the one GET of /pane, from the button's own hx-get); nothing is remembered here.
export function startPane(env) {
  const { document: doc, window: win } = env;
  const rail = doc.getElementById("tl-viewer-rail");
  const slot = doc.getElementById("tl-viewer-slot");
  if (!rail || !slot) return null;
  const records = doc.getElementById("tl-viewer-records");
  const found = /^\/web\/p\/([^/]+)\//.exec(win.location.pathname);
  let bridge = null;

  function collapse() {
    if (bridge) bridge.close();
    bridge = null;
    current = null;
    slot.replaceChildren();
    if (records) records.replaceChildren();
    rail.setAttribute("aria-expanded", "false");
  }

  slot.addEventListener("htmx:afterSwap", () => {
    const frame = slot.querySelector("#tl-viewer-frame");
    const origin = frame ? frame.getAttribute("data-origin") || "" : "";
    let same = false;
    try {
      same = Boolean(frame) && ORIGIN_ATTR.test(origin) && slot.children.length === 1 && new URL(frame.getAttribute("src") || "", win.location.href).origin === origin;
    } catch {
      same = false;
    }
    if (!same || !found) {
      collapse(); // nothing to show: the pane answered empty (it is off) or the frame is not ours
      return;
    }
    bridge = createBridge({
      window: win,
      frame,
      origin,
      navigation: frame.getAttribute("data-navigation") === "on",
      fetch: env.fetch,
      csrf: () => {
        const meta = doc.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute("content") || "" : "";
      },
      clock: env.clock,
      project: found[1],
      records,
      swap: env.swap,
    });
    current = bridge;
    rail.setAttribute("aria-expanded", "true");
  });

  // pressing the rail while the pane is open collapses it (and makes no request)
  rail.addEventListener("htmx:beforeRequest", (event) => {
    if (bridge) {
      event.preventDefault();
      collapse();
    }
  });
  return { collapse, state: () => (bridge ? bridge.state() : null) };
}

if (typeof document !== "undefined" && typeof window !== "undefined" && document.getElementById) {
  startPane({
    document,
    window,
    fetch: (...args) => window.fetch(...args),
    clock: () => Date.now(),
    swap: (target, html) => window.htmx.swap(target, html, { swapStyle: "innerHTML" }),
  });
}
