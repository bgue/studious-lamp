// The signature pad of the fill page (P2-SITEFORMS S9) under `node --test`: a small fake DOM and
// canvas, an injected fetch and crypto. Strokes, Clear, Use (accepted and refused), no ink.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import {
  CHANGED,
  HEIGHT,
  KEPT,
  MIN_SEGMENTS,
  NO_INK,
  NOT_MADE,
  Pad,
  USED,
  WIDTH,
  mount,
  mountOne,
  useSignature,
} from "../../src/tl_web/static/signature.js";

const HOSTILE = '<img src=x onerror=alert(1)>';
const UPLOAD_ID = "01J9Z6Q4W3X2Y1V0T9S8R7Q001";

class El {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.attrs = {};
    this.listeners = {};
    this.dataset = {};
    this.disabled = false;
    this.value = "";
    this._text = "";
  }
  set innerHTML(_) {
    throw new Error("innerHTML must never be set");
  }
  set outerHTML(_) {
    throw new Error("outerHTML must never be set");
  }
  set textContent(value) {
    this._text = String(value);
  }
  get textContent() {
    return this._text;
  }
  get style() {
    throw new Error("no inline style is ever written");
  }
  get width() {
    return Number(this.attrs.width);
  }
  get height() {
    return Number(this.attrs.height);
  }
  setAttribute(name, value) {
    this.attrs[name] = String(value);
  }
  getAttribute(name) {
    return this.attrs[name] ?? null;
  }
  append(...nodes) {
    this.children.push(...nodes);
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  fire(type, event = {}) {
    const seen = { prevented: false, preventDefault() { this.prevented = true; }, ...event };
    for (const fn of this.listeners[type] || []) fn(seen);
    return seen;
  }
  // canvas
  getContext() {
    this.ctx ||= {
      calls: [],
      beginPath() { this.calls.push("begin"); },
      moveTo(x, y) { this.calls.push(["move", x, y]); },
      lineTo(x, y) { this.calls.push(["line", x, y]); },
      stroke() { this.calls.push("stroke"); },
      clearRect(...a) { this.calls.push(["clear", ...a]); },
    };
    return this.ctx;
  }
  getBoundingClientRect() {
    return { left: 10, top: 20, width: WIDTH / 2, height: HEIGHT / 2 }; // shown at half size
  }
  setPointerCapture(id) {
    this.captured = id;
  }
  toBlob(callback, type) {
    this.blobType = type;
    if (this.noBlob) return callback(null);
    const bytes = new TextEncoder().encode("png-bytes");
    callback({ type, size: bytes.length, arrayBuffer: async () => bytes.buffer.slice(0) });
  }
}

const doc = {
  createElement: (tag) => new El(tag),
  querySelector: (selector) => (selector === 'meta[name="csrf-token"]' ? { content: "tok-123" } : null),
  getElementById: () => null,
};

const webCrypto = {
  subtle: { digest: async (_a, data) => createHash("sha256").update(Buffer.from(data)).digest().buffer },
};

class FakeForm {
  constructor() {
    this.entries = [];
  }
  append(name, value) {
    this.entries.push([name, value]);
  }
}

function response(status, body, headers = {}) {
  return {
    status,
    headers: { get: (name) => headers[name] ?? null },
    json: async () => {
      if (body === undefined) throw new Error("not json");
      return body;
    },
  };
}

function question(over = {}) {
  const calls = [];
  const answers = over.answers || [response(201, { upload_id: UPLOAD_ID })];
  const fetchFn = async (url, init) => {
    calls.push({ url, init });
    return answers[Math.min(calls.length, answers.length) - 1];
  };
  const root = new El("div");
  const parts = mountOne(root, over.question || { id: "sig", text: "Sign here", required: true }, {
    doc,
    url: "/web/uploads/p/P123",
    fetchFn,
    cryptoApi: webCrypto,
    FormDataCtor: FakeForm,
    saved: over.saved,
  });
  return { root, calls, ...parts };
}

// a stroke through the fake pointer events: the canvas is shown at half size, offset (10, 20)
function stroke(parts, points) {
  const at = ([x, y]) => ({ clientX: 10 + x / 2, clientY: 20 + y / 2, pointerId: 7 });
  parts.canvas.fire("pointerdown", at(points[0]));
  for (const p of points.slice(1)) parts.canvas.fire("pointermove", at(p));
  parts.canvas.fire("pointerup", {});
}
const SCRIBBLE = [[10, 10], [60, 40], [110, 20], [160, 60], [210, 30], [260, 70]];

test("a stroke is drawn in canvas pixels through the pointer events and marks ink", () => {
  const q = question();
  assert.equal(q.pad.inked(), false);
  stroke(q, SCRIBBLE);
  assert.equal(q.canvas.captured, 7); // mouse, touch and pen all arrive as pointer events
  assert.equal(q.pad.strokes.length, 1);
  assert.equal(q.pad.segments, SCRIBBLE.length - 1);
  assert.deepEqual(q.canvas.ctx.calls.slice(0, 4), ["begin", ["move", 10, 10], ["line", 60, 40], "stroke"]);
  assert.equal(q.pad.inked(), true);
});

test("a move with no pointer down draws nothing, and a tap is no ink", () => {
  const q = question();
  q.canvas.fire("pointermove", { clientX: 50, clientY: 50, pointerId: 1 });
  assert.equal(q.pad.segments, 0);
  q.canvas.fire("pointerdown", { clientX: 30, clientY: 30, pointerId: 1 });
  q.canvas.fire("pointerup", {});
  assert.equal(q.pad.inked(), false);
  const short = question();
  stroke(short, SCRIBBLE.slice(0, MIN_SEGMENTS)); // one fewer move than the minimum
  assert.equal(short.pad.inked(), false);
  const small = question();
  stroke(small, [[0, 0], [1, 1], [2, 2], [3, 3], [4, 4], [5, 5]]); // many moves over almost no ground
  assert.equal(small.pad.inked(), false);
});

test("Clear wipes the canvas, the ink and the kept id", async () => {
  const q = question();
  stroke(q, SCRIBBLE);
  await q.press();
  assert.equal(q.hidden.value, UPLOAD_ID);
  q.clear.fire("click");
  assert.equal(q.pad.inked(), false);
  assert.equal(q.hidden.value, "");
  assert.equal(q.status.textContent, "");
  assert.deepEqual(q.canvas.ctx.calls.at(-1), ["clear", 0, 0, WIDTH, HEIGHT]);
});

test("Use sends the PNG through the upload route and keeps the answered id", async () => {
  const q = question();
  stroke(q, SCRIBBLE);
  const got = await q.press();
  assert.deepEqual(got, { ok: true, uploadId: UPLOAD_ID });
  assert.equal(q.canvas.blobType, "image/png");
  assert.equal(q.calls.length, 1);
  assert.equal(q.calls[0].url, "/web/uploads/p/P123");
  assert.equal(q.calls[0].init.method, "POST");
  assert.equal(q.calls[0].init.headers["X-CSRF-Token"], "tok-123");
  const sent = Object.fromEntries(q.calls[0].init.body.entries);
  assert.equal(sent.sha256, createHash("sha256").update("png-bytes").digest("hex"));
  assert.equal(q.hidden.value, UPLOAD_ID);
  assert.equal(q.hidden.getAttribute("data-signature-q"), "sig");
  assert.equal(q.hidden.getAttribute("data-required"), "1");
  assert.equal(q.status.textContent, USED);
  assert.equal(q.use.disabled, false);
});

test("Use refused shows the server's own text and keeps no id", async () => {
  const refusal = response(422, { error: "not_an_image", message: "the file is not a JPEG, PNG or WebP image" });
  const q = question({ answers: [refusal] });
  stroke(q, SCRIBBLE);
  const got = await q.press();
  assert.deepEqual(got, { ok: false, text: "the file is not a JPEG, PNG or WebP image" });
  assert.equal(q.status.textContent, "the file is not a JPEG, PNG or WebP image");
  assert.equal(q.hidden.value, "");
});

test("Use with no ink drawn is not accepted and sends nothing", async () => {
  const q = question();
  const got = await q.press();
  assert.deepEqual(got, { ok: false, text: NO_INK });
  assert.equal(q.status.textContent, NO_INK);
  assert.equal(q.calls.length, 0);
  assert.equal(q.hidden.value, "");
  stroke(q, [[5, 5]]); // a tap
  assert.equal((await q.press()).ok, false);
  assert.equal(q.calls.length, 0);
});

test("a canvas that makes no PNG is a refusal, not a throw", async () => {
  const q = question();
  stroke(q, SCRIBBLE);
  q.canvas.noBlob = true;
  assert.deepEqual(await q.press(), { ok: false, text: NOT_MADE });
  assert.equal(q.calls.length, 0);
});

test("drawing again after Use drops the kept id until Use is pressed again", async () => {
  const q = question();
  stroke(q, SCRIBBLE);
  await q.press();
  assert.equal(q.hidden.value, UPLOAD_ID);
  q.canvas.fire("pointerdown", { clientX: 40, clientY: 40, pointerId: 1 });
  assert.equal(q.hidden.value, "");
  assert.equal(q.status.textContent, CHANGED);
});

test("a draft's kept id fills the hidden answer and says so", () => {
  const q = question({ saved: UPLOAD_ID });
  assert.equal(q.hidden.value, UPLOAD_ID);
  assert.equal(q.status.textContent, KEPT);
});

test("hostile question text appears as text only, with no inline style", () => {
  const q = question({ question: { id: "sig", text: HOSTILE, required: false } });
  const label = q.box.children[0];
  assert.equal(label.textContent, HOSTILE); // a textContent; innerHTML or style would have thrown
  assert.equal(q.hidden.getAttribute("data-required"), "0");
  assert.equal(q.canvas.getAttribute("width"), String(WIDTH));
});

test("mount reads the questions and the upload url from the data attributes and the draft", () => {
  const root = new El("div");
  root.dataset = {
    signature: JSON.stringify([{ id: "a", text: "A", required: true }, { id: "b", text: "B", required: false }, { id: 3 }]),
    uploadUrl: "/web/uploads/p/P123",
  };
  const draft = new El("input");
  draft.value = JSON.stringify([{ q: "a", value: UPLOAD_ID }, { q: "b", value: 7 }]);
  const mounted = mount(root, { doc: { ...doc, getElementById: (id) => (id === "answers_json" ? draft : null) } });
  assert.deepEqual(mounted.map((m) => m.hidden.getAttribute("data-signature-q")), ["a", "b"]);
  assert.equal(mounted[0].hidden.value, UPLOAD_ID);
  assert.equal(mounted[1].hidden.value, "");
  assert.equal(root.children.length, 2);
  root.dataset.signature = "not json";
  assert.deepEqual(mount(new El("div"), { doc }), []);
});

test("useSignature never throws when the upload fails", async () => {
  const canvas = new El("canvas");
  const pad = new Pad(canvas.getContext());
  for (const [i, p] of SCRIBBLE.entries()) i === 0 ? pad.down(...p) : pad.move(...p);
  const got = await useSignature(pad, canvas, {
    url: "/u", token: () => "t", fetchFn: async () => { throw new Error("offline"); },
    cryptoApi: webCrypto, FormDataCtor: FakeForm,
  });
  assert.equal(got.ok, false);
  assert.match(got.text, /did not go through/);
});
