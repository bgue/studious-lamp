// The page start-up (base.html's rail and slot): nothing is requested at load, one request on the
// press, close and no frame on the collapse. Nothing is remembered here (browser storage is T07).
import assert from "node:assert/strict";
import test from "node:test";
import { ORIGIN, makePage } from "./fakeviewer.mjs";
import { startPane } from "../../src/tl_web/static/viewerbridge.js";

const start = (page) => startPane({ document: page.doc, window: page.win, fetch: page.fetch, clock: () => 0, swap: () => {} });
const ready = (page) =>
  page.win.deliver({ origin: ORIGIN, source: page.frameWindow, ports: [], data: { tl: 1, type: "ready", id: "v-1", json: JSON.stringify({ viewer_version: "0.1.0", versions: [1], verbs: ["open"] }) } });

test("at load nothing is requested, no frame exists and no message is listened for", () => {
  const page = makePage();
  start(page);
  assert.deepEqual(page.requests, []);
  assert.deepEqual(page.fetches, []);
  assert.equal(page.slot.children.length, 0);
  assert.equal(page.rail.getAttribute("aria-expanded"), "false");
  assert.equal(page.win.listeners.size, 0);
  console.log("pane: no request at load");
});

test("the press makes one request, shows the frame and starts the bridge", () => {
  const page = makePage();
  start(page);
  page.press();
  assert.equal(page.requests.length, 1);
  assert.equal(page.slot.children.length, 1);
  assert.equal(page.rail.getAttribute("aria-expanded"), "true");
  assert.equal(page.win.listeners.size, 1);
  ready(page);
  assert.deepEqual(page.posted.map((p) => [p.message.type, p.target]), [["hello", ORIGIN]]);
  assert.deepEqual(JSON.parse(page.posted[0].message.json), { version: 1, capabilities: [] });
});

test("navigation is read once from the frame's attribute", () => {
  const page = makePage({ navigation: "on" });
  start(page);
  page.press();
  ready(page);
  assert.deepEqual(JSON.parse(page.posted[0].message.json).capabilities, ["navigate"]);
});

test("collapsing posts close, removes the frame, makes no request and drops every later message", () => {
  const page = makePage();
  start(page);
  page.press();
  ready(page);
  page.press(); // the rail again: the beforeRequest is cancelled and the pane collapses
  assert.equal(page.requests.length, 1);
  assert.equal(page.posted.at(-1).message.type, "close");
  assert.equal(page.slot.children.length, 0);
  assert.equal(page.rail.getAttribute("aria-expanded"), "false");
  assert.equal(page.win.listeners.size, 0);
  const n = page.posted.length;
  ready(page);
  assert.equal(page.posted.length, n);
  page.press(); // a new press asks again, once
  assert.equal(page.requests.length, 2);
  assert.equal(page.slot.children.length, 1);
});

test("a /pane answer with no frame (the pane is off) leaves the rail collapsed and no bridge", () => {
  const page = makePage({ pane: "empty" });
  start(page);
  page.press();
  assert.equal(page.requests.length, 1);
  assert.equal(page.rail.getAttribute("aria-expanded"), "false");
  assert.equal(page.win.listeners.size, 0);
});

test("a frame whose address is not its data-origin is refused", () => {
  const page = makePage({ srcOrigin: "https://other.example" });
  start(page);
  page.press();
  assert.equal(page.slot.children.length, 0);
  assert.equal(page.win.listeners.size, 0);
});

test("a remembered open state makes no /pane request and is never read", () => {
  let reads = 0;
  const storage = new Proxy({ "tl.viewer.open": "1", "tl.viewer.width": "480" }, { get: (t, k) => ((reads += 1), t[k]) });
  const page = makePage({ storage });
  start(page);
  assert.deepEqual(page.requests, []);
  assert.equal(reads, 0);
  assert.equal(page.slot.children.length, 0);
  console.log("pane: a remembered open state makes no request at load");
});

test("a page that is not under /web/p/{project}/ makes no bridge", () => {
  const page = makePage();
  page.win.location.pathname = "/web/sign-in";
  start(page);
  page.press();
  assert.equal(page.win.listeners.size, 0);
});
