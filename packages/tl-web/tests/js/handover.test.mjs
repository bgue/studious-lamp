// The hand-over (P2-MOD3-T5): fake document, fake fetch, fake FormData, fake clock, no network.
// Every fake element has an innerHTML setter that throws, so a write of any message value there fails.
import assert from "node:assert/strict";
import test from "node:test";
import { install, makeHandOver } from "../../src/tl_web/static/handover.js";

const CREATED = "Shown on the page.";
const ATTACHED = "Attached.";
const FAILED = "That did not work.";
const PRESS = "Choose the view in the model, then press Attach there.";
const PROJECT = "P123";
const FORM = `/web/p/${PROJECT}/new/RfiCreate/form`;

function element(tag, attrs = {}) {
  const node = {
    tag,
    attrs: { ...attrs },
    textContent: "",
    clicks: 0,
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this.attrs, name) ? this.attrs[name] : null;
    },
    closest(selector) {
      return selector === `#${this.attrs.id}` ? this : null;
    },
    click() {
      this.clicks += 1;
    },
  };
  Object.defineProperty(node, "innerHTML", {
    set() {
      throw new Error("innerHTML written");
    },
  });
  return node;
}

function makeDoc({ newButtons = 1, attachUrl = `/web/p/${PROJECT}/records/R1/attach-view`, rail = "false" } = {}) {
  const buttons = Array.from({ length: newButtons }, () => element("button", { "data-new": "" }));
  const byId = {};
  if (attachUrl !== null) byId["rec-attach-view"] = element("button", { id: "rec-attach-view", "data-attach-url": attachUrl });
  byId["rec-attach-status"] = element("span", { id: "rec-attach-status" });
  const railEl = element("button", { id: "tl-viewer-rail", "aria-expanded": rail });
  const meta = element("meta", { name: "csrf-token", content: "tok-1" });
  const body = { listeners: [] };
  body.addEventListener = (type, fn) => body.listeners.push([type, fn]);
  return {
    buttons,
    byId,
    rail: railEl,
    body,
    querySelectorAll(selector) {
      return selector === "button[data-new]" ? buttons : [];
    },
    querySelector(selector) {
      if (selector === "meta[name=\"csrf-token\"]") return meta;
      if (selector === "#tl-viewer-rail") return railEl;
      return null;
    },
    getElementById(id) {
      return byId[id] ?? null;
    },
  };
}

function fakeFormData() {
  return class {
    constructor() {
      this.entries = [];
    }
    append(k, v) {
      this.entries.push([k, v]);
    }
    get(k) {
      const hit = this.entries.find(([key]) => key === k);
      return hit ? hit[1] : null;
    }
    has(k) {
      return this.entries.some(([key]) => key === k);
    }
  };
}

const crypto = {
  subtle: {
    digest: async () => new Uint8Array([0xab, 0x01]).buffer,
  },
};

function blob(bytes = [1, 2, 3]) {
  return { size: bytes.length, arrayBuffer: async () => new Uint8Array(bytes).buffer };
}

// `replies` maps a URL prefix to a status, or to "throw"; an upload gets 201 with `uploadId` by default.
function fakeFetch({ upload = { status: 201, json: { upload_id: "U1" } }, post = { ok: true, status: 200 } } = {}) {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init });
    if (url.startsWith("/web/uploads/")) {
      if (upload === "throw") throw new Error("network");
      return { status: upload.status, ok: upload.status === 201, json: async () => upload.json };
    }
    if (post === "throw") throw new Error("network");
    return post;
  };
  fn.calls = calls;
  return fn;
}

function fakeEnv(doc, fetch, { now = 0, project = PROJECT, reloads = [] } = {}) {
  const clock = { now };
  const env = {
    document: doc,
    fetch,
    crypto,
    FormData: fakeFormData(),
    clock: () => clock.now,
    reload: () => reloads.push("reload"),
    project,
  };
  env.clockState = clock;
  return env;
}

function formRequest(path, verb = "post", parameters = {}) {
  return { detail: { path, verb, parameters } };
}

const VIEW = { camera: [1, 2, 3], zoom: 2 };

test("install sets the hand-over and adds one htmx listener and one click listener", () => {
  const doc = makeDoc();
  const handlers = { handOver: null };
  install(handlers, fakeEnv(doc, fakeFetch()));
  assert.equal(typeof handlers.handOver, "function");
  assert.deepEqual(doc.body.listeners.map(([t]) => t), ["htmx:configRequest", "click"]);
  console.log("handover: install adds two listeners");
});

test("create with a blob and one data-new button: one upload, one click, the fields ride the next form", async () => {
  const doc = makeDoc({ newButtons: 1 });
  const fetch = fakeFetch();
  const env = fakeEnv(doc, fetch);
  const handOver = makeHandOver(env);
  const result = await handOver({ type: "create-from-selection", id: "h1", fragment: "tlf:1/m/A@~", viewpoint: VIEW, blob: blob() });
  assert.deepEqual(result, { ok: true, text: CREATED });
  assert.equal(doc.buttons[0].clicks, 1);
  assert.equal(fetch.calls.length, 1);
  const [{ url, init }] = fetch.calls;
  assert.equal(url, `/web/uploads/p/${PROJECT}`);
  assert.equal(init.method, "POST");
  assert.equal(init.credentials, "same-origin");
  assert.equal(init.headers["X-CSRF-Token"], "tok-1");
  assert.equal(init.body.get("kind"), "snapshot");
  assert.equal(init.body.get("sha256"), "ab01");
  assert.ok(init.body.has("file"));

  const first = formRequest(FORM);
  handOver.onConfigRequest(first);
  assert.equal(first.detail.parameters.fragment, "tlf:1/m/A@~");
  assert.equal(first.detail.parameters.viewpoint, JSON.stringify(VIEW));
  assert.equal(first.detail.parameters.snapshot_upload_id, "U1");

  const second = formRequest(FORM);
  handOver.onConfigRequest(second);
  assert.deepEqual(second.detail.parameters, {});
});

test("create with two buttons: no click, the next matching form request carries the fields", async () => {
  const doc = makeDoc({ newButtons: 2 });
  const env = fakeEnv(doc, fakeFetch());
  const handOver = makeHandOver(env);
  const result = await handOver({ type: "create-from-selection", id: "h2", fragment: "f", viewpoint: VIEW, blob: blob() });
  assert.deepEqual(result, { ok: true, text: CREATED });
  assert.deepEqual(doc.buttons.map((b) => b.clicks), [0, 0]);
  const other = formRequest(`/web/p/${PROJECT}/new/X`);
  handOver.onConfigRequest(other);
  const otherProject = formRequest(`/web/p/OTHER/new/RfiCreate/form`);
  handOver.onConfigRequest(otherProject);
  const getPath = formRequest(FORM, "get");
  handOver.onConfigRequest(getPath);
  assert.deepEqual(other.detail.parameters, {});
  assert.deepEqual(otherProject.detail.parameters, {});
  assert.deepEqual(getPath.detail.parameters, {});
  const match = formRequest(FORM);
  handOver.onConfigRequest(match);
  assert.equal(match.detail.parameters.fragment, "f");
  assert.equal(match.detail.parameters.snapshot_upload_id, "U1");
});

test("a pending create expires after five minutes on the injected clock", async () => {
  const doc = makeDoc({ newButtons: 2 });
  const env = fakeEnv(doc, fakeFetch(), { now: 1000 });
  const handOver = makeHandOver(env);
  await handOver({ type: "create-from-selection", id: "h3", fragment: "f", viewpoint: VIEW, blob: null });
  env.clockState.now = 1000 + 5 * 60 * 1000 - 1;
  const almost = formRequest(FORM);
  handOver.onConfigRequest(almost);
  assert.equal(almost.detail.parameters.fragment, "f");
  env.clockState.now = 1000 + 5 * 60 * 1000 + 1;
  const late = formRequest(FORM);
  handOver.onConfigRequest(late);
  assert.deepEqual(late.detail.parameters, {});
});

test("create without a blob: no upload and no snapshot id; one button is clicked", async () => {
  const doc = makeDoc({ newButtons: 1 });
  const fetch = fakeFetch();
  const handOver = makeHandOver(fakeEnv(doc, fetch));
  const result = await handOver({ type: "create-from-selection", id: "h5", fragment: "f", viewpoint: VIEW, blob: null });
  assert.deepEqual(result, { ok: true, text: CREATED });
  assert.equal(fetch.calls.length, 0);
  assert.equal(doc.buttons[0].clicks, 1);
  const req = formRequest(FORM);
  handOver.onConfigRequest(req);
  assert.equal(Object.prototype.hasOwnProperty.call(req.detail.parameters, "snapshot_upload_id"), false);
  assert.equal(req.detail.parameters.fragment, "f");
});

test("create with no data-new button: the refusal text, no upload, nothing armed", async () => {
  const doc = makeDoc({ newButtons: 0 });
  const fetch = fakeFetch();
  const handOver = makeHandOver(fakeEnv(doc, fetch));
  const result = await handOver({ type: "create-from-selection", id: "h6", fragment: "f", viewpoint: VIEW, blob: blob() });
  assert.deepEqual(result, { ok: false, text: FAILED });
  assert.equal(fetch.calls.length, 0);
  const req = formRequest(FORM);
  handOver.onConfigRequest(req);
  assert.deepEqual(req.detail.parameters, {});
});

for (const [label, upload] of [
  ["422", { status: 422, json: { error: "x", message: "no" } }],
  ["429", { status: 429, json: {} }],
  ["500", { status: 500, json: {} }],
  ["a throw", "throw"],
  ["201 without a string id", { status: 201, json: { upload_id: 7 } }],
]) {
  test(`create, upload answered ${label}: the refusal text, no click, nothing armed`, async () => {
    const doc = makeDoc({ newButtons: 1 });
    const handOver = makeHandOver(fakeEnv(doc, fakeFetch({ upload })));
    const result = await handOver({ type: "create-from-selection", id: "h7", fragment: "f", viewpoint: VIEW, blob: blob() });
    assert.deepEqual(result, { ok: false, text: FAILED });
    assert.equal(doc.buttons[0].clicks, 0);
    const req = formRequest(FORM);
    handOver.onConfigRequest(req);
    assert.deepEqual(req.detail.parameters, {});
  });
}

test("attach: one upload, one POST to the button URL with the three fields, then reload once", async () => {
  const doc = makeDoc();
  const fetch = fakeFetch();
  const reloads = [];
  const handOver = makeHandOver(fakeEnv(doc, fetch, { reloads }));
  const result = await handOver({ type: "attach-view", id: "h8", fragment: "tlf:1/m/A@~", viewpoint: VIEW, blob: blob() });
  assert.deepEqual(result, { ok: true, text: ATTACHED });
  assert.deepEqual(reloads, ["reload"]);
  assert.equal(fetch.calls.length, 2);
  const post = fetch.calls[1];
  assert.equal(post.url, `/web/p/${PROJECT}/records/R1/attach-view`);
  assert.equal(post.init.method, "POST");
  assert.equal(post.init.headers["X-CSRF-Token"], "tok-1");
  assert.equal(post.init.headers["Content-Type"], "application/x-www-form-urlencoded");
  const sent = new URLSearchParams(post.init.body);
  assert.equal(sent.get("fragment"), "tlf:1/m/A@~");
  assert.equal(sent.get("viewpoint"), JSON.stringify(VIEW));
  assert.equal(sent.get("snapshot_upload_id"), "U1");
});

test("attach without a blob: one POST with no snapshot id", async () => {
  const doc = makeDoc();
  const fetch = fakeFetch();
  const handOver = makeHandOver(fakeEnv(doc, fetch));
  const result = await handOver({ type: "attach-view", id: "h9", fragment: "f", viewpoint: VIEW, blob: null });
  assert.deepEqual(result, { ok: true, text: ATTACHED });
  assert.equal(fetch.calls.length, 1);
  assert.equal(new URLSearchParams(fetch.calls[0].init.body).has("snapshot_upload_id"), false);
});

for (const [label, post] of [
  ["404", { ok: false, status: 404 }],
  ["422", { ok: false, status: 422 }],
  ["a throw", "throw"],
]) {
  test(`attach answered ${label}: the refusal text and no reload`, async () => {
    const doc = makeDoc();
    const reloads = [];
    const handOver = makeHandOver(fakeEnv(doc, fakeFetch({ post }), { reloads }));
    const result = await handOver({ type: "attach-view", id: "h10", fragment: "f", viewpoint: VIEW, blob: null });
    assert.deepEqual(result, { ok: false, text: FAILED });
    assert.deepEqual(reloads, []);
  });
}

test("attach on a page with no attach button: the refusal text and no upload", async () => {
  const doc = makeDoc({ attachUrl: null });
  const fetch = fakeFetch();
  const handOver = makeHandOver(fakeEnv(doc, fetch));
  const result = await handOver({ type: "attach-view", id: "h11", fragment: "f", viewpoint: VIEW, blob: blob() });
  assert.deepEqual(result, { ok: false, text: FAILED });
  assert.equal(fetch.calls.length, 0);
});

test("a message that is not a hand-over gets the refusal text", async () => {
  const handOver = makeHandOver(fakeEnv(makeDoc(), fakeFetch()));
  assert.deepEqual(await handOver({ type: "other", id: "x", fragment: "f", viewpoint: VIEW, blob: null }), { ok: false, text: FAILED });
  assert.deepEqual(await handOver({ type: "attach-view", id: "x", fragment: 5, viewpoint: VIEW, blob: null }), { ok: false, text: FAILED });
});

test("the button press opens the rail only when it is not expanded and writes one fixed line", () => {
  for (const [expanded, clicks] of [["false", 1], ["true", 0]]) {
    const doc = makeDoc({ rail: expanded });
    const handlers = { handOver: null };
    install(handlers, fakeEnv(doc, fakeFetch()));
    const [, onClick] = doc.body.listeners.find(([t]) => t === "click");
    onClick({ target: doc.byId["rec-attach-view"] });
    assert.equal(doc.rail.clicks, clicks, `aria-expanded=${expanded}`);
    assert.equal(doc.byId["rec-attach-status"].textContent, PRESS);
  }
});

test("a click elsewhere does nothing", () => {
  const doc = makeDoc();
  install({ handOver: null }, fakeEnv(doc, fakeFetch()));
  const [, onClick] = doc.body.listeners.find(([t]) => t === "click");
  onClick({ target: element("span", { id: "other" }) });
  assert.equal(doc.rail.clicks, 0);
  assert.equal(doc.byId["rec-attach-status"].textContent, "");
});

test("no message value is ever written as markup", async () => {
  const doc = makeDoc({ newButtons: 1 });
  const handOver = makeHandOver(fakeEnv(doc, fakeFetch()));
  const evil = "<img src=x onerror=alert(1)>";
  const result = await handOver({ type: "create-from-selection", id: evil, fragment: evil, viewpoint: { t: evil }, blob: null });
  assert.deepEqual(result, { ok: true, text: CREATED });
  assert.equal(doc.buttons[0].textContent, "");
});
