// The viewer pane's two browser storage keys (P2-VP2-T07c): read, write, clear, the width steps, a
// blocked storage, and the page start-up with a fake document. Nothing here makes a request or
// presses the rail. Run by `just test-js`.
import assert from "node:assert/strict";
import test from "node:test";
import { KEYS, clearPrefs, readPrefs, startPrefs, stepWidth, writePrefs } from "../../src/tl_web/static/viewerprefs.js";

// --- fakes ---------------------------------------------------------------------------------------

class MemoryStorage {
  constructor(seed = {}) {
    this.map = new Map(Object.entries(seed));
  }
  getItem(key) {
    return this.map.has(key) ? this.map.get(key) : null;
  }
  setItem(key, value) {
    this.map.set(key, String(value));
  }
  removeItem(key) {
    this.map.delete(key);
  }
}

class ThrowingStorage {
  getItem() {
    throw new Error("blocked");
  }
  setItem() {
    throw new Error("blocked");
  }
  removeItem() {
    throw new Error("blocked");
  }
}

class FakeElement {
  constructor(id, attrs = {}) {
    this.id = id;
    this.attrs = { ...attrs };
    this.children = [];
    this.listeners = {};
    this.observers = [];
    this.style = { props: {}, setProperty: (name, value) => (this.style.props[name] = value) };
  }
  getAttribute(name) {
    return name in this.attrs ? this.attrs[name] : null;
  }
  setAttribute(name, value) {
    this.attrs[name] = String(value);
    for (const observer of this.observers) observer.callback([{ attributeName: name }]);
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  click() {
    for (const fn of this.listeners.click || []) fn({ type: "click" });
  }
}

// A MutationObserver stand-in: it records what is watched and is called by the fake element.
class FakeObserver {
  constructor(callback) {
    this.callback = callback;
    this.target = null;
    this.options = null;
  }
  observe(target, options) {
    this.target = target;
    this.options = options;
    target.observers.push(this);
  }
}

function makeDom() {
  const aside = new FakeElement("tl-viewer", { class: "tl-viewer" });
  const rail = new FakeElement("tl-viewer-rail", { "aria-expanded": "false" });
  const narrower = new FakeElement("tl-viewer-narrower");
  const wider = new FakeElement("tl-viewer-wider");
  const slot = new FakeElement("tl-viewer-slot");
  const byId = { "tl-viewer": aside, "tl-viewer-rail": rail, "tl-viewer-narrower": narrower, "tl-viewer-wider": wider, "tl-viewer-slot": slot };
  const doc = { getElementById: (id) => byId[id] || null };
  return { doc, aside, rail, narrower, wider, slot };
}

// Counts every global fetch of the test (there must be none).
function countFetches(fn) {
  const saved = globalThis.fetch;
  let count = 0;
  globalThis.fetch = () => {
    count += 1;
    return Promise.resolve({ ok: true });
  };
  try {
    return fn(() => count);
  } finally {
    globalThis.fetch = saved;
  }
}

// The global observer is set for one test and removed after it.
function withObserver(fn) {
  const saved = globalThis.MutationObserver;
  globalThis.MutationObserver = FakeObserver;
  try {
    return fn();
  } finally {
    if (saved === undefined) delete globalThis.MutationObserver;
    else globalThis.MutationObserver = saved;
  }
}

// --- read ----------------------------------------------------------------------------------------

test("the two keys have the names the spec gives", () => {
  assert.deepEqual(KEYS, { open: "tl.viewer.open", width: "tl.viewer.width" });
});

test("reading absent keys gives the default: closed, 40 rem", () => {
  assert.deepEqual(readPrefs(new MemoryStorage()), { open: false, width: 40 });
  console.log("viewerprefs: absent -> closed, 40");
});

test("reading bad values is the same as absent", () => {
  const bad = new MemoryStorage({
    "tl.viewer.open": "true",
    "tl.viewer.width": "41",
  });
  assert.deepEqual(readPrefs(bad), { open: false, width: 40 });
  for (const value of ["", "-4", "2.5", "50", "20", "24x", "0x28", "28 ", "NaN"]) {
    const storage = new MemoryStorage({ "tl.viewer.width": value });
    assert.equal(readPrefs(storage).width, 40, value);
  }
  for (const value of ["0", "2", "yes"]) {
    assert.equal(readPrefs(new MemoryStorage({ "tl.viewer.open": value })).open, false, value);
  }
});

test("reading good values gives them back", () => {
  assert.deepEqual(readPrefs(new MemoryStorage({ "tl.viewer.open": "1", "tl.viewer.width": "32" })), { open: true, width: 32 });
  assert.deepEqual(readPrefs(new MemoryStorage({ "tl.viewer.open": "0", "tl.viewer.width": "24" })), { open: false, width: 24 });
  assert.equal(readPrefs(new MemoryStorage({ "tl.viewer.width": "48" })).width, 48);
});

// --- write and clear -----------------------------------------------------------------------------

test("write then read gives back what was written", () => {
  const storage = new MemoryStorage();
  writePrefs(storage, { open: true, width: 44 });
  assert.deepEqual(readPrefs(storage), { open: true, width: 44 });
  writePrefs(storage, { open: false });
  assert.deepEqual(readPrefs(storage), { open: false, width: 44 });
});

test("write keeps only values the reader accepts", () => {
  const storage = new MemoryStorage();
  writePrefs(storage, { width: 50 });
  writePrefs(storage, { width: 26 });
  writePrefs(storage, { width: "32" });
  assert.equal(storage.getItem("tl.viewer.width"), null);
});

test("clear removes both keys and nothing else", () => {
  const storage = new MemoryStorage({ "tl.viewer.open": "1", "tl.viewer.width": "32", "other.key": "keep" });
  clearPrefs(storage);
  assert.equal(storage.getItem("tl.viewer.open"), null);
  assert.equal(storage.getItem("tl.viewer.width"), null);
  assert.equal(storage.getItem("other.key"), "keep");
});

// --- width steps ---------------------------------------------------------------------------------

test("width steps by 4 and clamps at 24 and 48", () => {
  assert.equal(stepWidth(40, 1), 44);
  assert.equal(stepWidth(40, -1), 36);
  assert.equal(stepWidth(48, 1), 48);
  assert.equal(stepWidth(48, 1), 48);
  assert.equal(stepWidth(24, -1), 24);
  assert.equal(stepWidth(24, -1), 24);
  let w = 40;
  for (let i = 0; i < 10; i += 1) w = stepWidth(w, 1);
  assert.equal(w, 48);
  for (let i = 0; i < 10; i += 1) w = stepWidth(w, -1);
  assert.equal(w, 24);
});

// --- a blocked storage --------------------------------------------------------------------------

test("a storage that throws on get, set and remove is survived and reads as absent", () => {
  const storage = new ThrowingStorage();
  assert.deepEqual(readPrefs(storage), { open: false, width: 40 });
  assert.doesNotThrow(() => writePrefs(storage, { open: true, width: 32 }));
  assert.doesNotThrow(() => clearPrefs(storage));
  assert.doesNotThrow(() => readPrefs(null));
  console.log("viewerprefs: a throwing storage is absent");
});

// --- the page start-up ---------------------------------------------------------------------------

test("start-up applies the stored width, marks the rail and makes no request or click", () => {
  countFetches((fetches) => withObserver(() => {
    const dom = makeDom();
    const storage = new MemoryStorage({ "tl.viewer.open": "1", "tl.viewer.width": "32" });
    const started = startPrefs({ document: dom.doc, storage });
    assert.equal(dom.aside.style.props["--tl-viewer-width"], "32rem");
    assert.equal(dom.aside.getAttribute("data-was-open"), "1");
    assert.equal(fetches(), 0);
    assert.equal(dom.rail.getAttribute("aria-expanded"), "false");
    assert.equal(dom.rail.listeners.click, undefined);
    assert.equal(dom.slot.children.length, 0);
    assert.equal(started.width(), 32);
    console.log(`viewerprefs: start-up made ${fetches()} requests, 0 clicks, 0 slot nodes`);
  }));
});

test("start-up with nothing stored applies 40 rem and no mark", () => {
  withObserver(() => {
    const dom = makeDom();
    startPrefs({ document: dom.doc, storage: new MemoryStorage() });
    assert.equal(dom.aside.style.props["--tl-viewer-width"], "40rem");
    assert.equal(dom.aside.getAttribute("data-was-open"), null);
  });
});

test("a change of the rail's aria-expanded is written as open", () => {
  withObserver(() => {
    const dom = makeDom();
    const storage = new MemoryStorage();
    startPrefs({ document: dom.doc, storage });
    dom.rail.setAttribute("aria-expanded", "true");
    assert.equal(storage.getItem("tl.viewer.open"), "1");
    dom.rail.setAttribute("aria-expanded", "false");
    assert.equal(storage.getItem("tl.viewer.open"), "0");
  });
});

test("the menu buttons step the width, apply it and store it", () => {
  withObserver(() => {
    const dom = makeDom();
    const storage = new MemoryStorage({ "tl.viewer.width": "40" });
    startPrefs({ document: dom.doc, storage });
    dom.wider.click();
    dom.wider.click();
    assert.equal(dom.aside.style.props["--tl-viewer-width"], "48rem");
    dom.narrower.click();
    assert.equal(storage.getItem("tl.viewer.width"), "44");
    for (let i = 0; i < 10; i += 1) dom.narrower.click();
    assert.equal(dom.aside.style.props["--tl-viewer-width"], "24rem");
    assert.equal(storage.getItem("tl.viewer.width"), "24");
    assert.equal(dom.rail.getAttribute("aria-expanded"), "false");
    assert.equal(dom.slot.children.length, 0);
  });
});

test("start-up with no pane on the page does nothing", () => {
  const doc = { getElementById: () => null };
  assert.equal(startPrefs({ document: doc, storage: new MemoryStorage() }), null);
});
