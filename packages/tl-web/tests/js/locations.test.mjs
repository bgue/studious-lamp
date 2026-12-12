// The "View in model" buttons (P2-MOD2-T06b): one delegated click listener, the fragment of the
// pressed button goes to open(), and the answer is one of two fixed texts. The fake document has no
// innerHTML at all, so a write through it would throw.
import assert from "node:assert/strict";
import test from "node:test";
import { bind } from "../../src/tl_web/static/locations.js";

const SHOWN = "Shown in the viewer.";
const NOT_SHOWN = "Open the model (Show the model) first, then try again.";

function element(attrs = {}, parent = null) {
  const node = {
    attrs: { ...attrs },
    textContent: "",
    parent,
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this.attrs, name) ? this.attrs[name] : null;
    },
    closest(selector) {
      const want = selector.match(/^button\[(data-[a-z-]+)\]$/)[1];
      for (let n = this; n; n = n.parent) {
        if (n.tag === "button" && n.getAttribute(want) !== null) return n;
      }
      return null;
    },
  };
  return node;
}

function makeDoc() {
  const listeners = [];
  const status = element({ id: "loc-status" });
  const button = element({ "data-open-fragment": "", "data-fragment": "tlf:1/m/A@~" });
  button.tag = "button";
  const label = element({}, button);
  const other = element({ class: "cell" });
  const doc = {
    listeners,
    status,
    button,
    label,
    other,
    addEventListener(type, fn) {
      listeners.push([type, fn]);
    },
    getElementById(id) {
      return id === "loc-status" ? status : null;
    },
  };
  return doc;
}

async function click(doc, target) {
  const [[type, fn]] = doc.listeners;
  assert.equal(type, "click");
  await fn({ target });
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

test("bind adds one click listener and nothing else at load", () => {
  const doc = makeDoc();
  const calls = [];
  bind(doc, async (f) => calls.push(f));
  assert.equal(doc.listeners.length, 1);
  assert.deepEqual(calls, []);
  assert.equal(doc.status.textContent, "");
  console.log("locations: one delegated listener");
});

test("a press on the button calls open once with its fragment", async () => {
  const doc = makeDoc();
  const calls = [];
  bind(doc, async (f) => {
    calls.push(f);
    return true;
  });
  await click(doc, doc.button);
  assert.deepEqual(calls, ["tlf:1/m/A@~"]);
});

test("a press on a child of the button counts as a press on the button", async () => {
  const doc = makeDoc();
  const calls = [];
  bind(doc, async (f) => {
    calls.push(f);
    return true;
  });
  await click(doc, doc.label);
  assert.deepEqual(calls, ["tlf:1/m/A@~"]);
});

test("a click elsewhere does not call open and writes nothing", async () => {
  const doc = makeDoc();
  const calls = [];
  bind(doc, async (f) => calls.push(f));
  await click(doc, doc.other);
  await click(doc, null);
  assert.deepEqual(calls, []);
  assert.equal(doc.status.textContent, "");
});

test("true gives the shown text", async () => {
  const doc = makeDoc();
  bind(doc, async () => true);
  await click(doc, doc.button);
  await flush();
  assert.equal(doc.status.textContent, SHOWN);
});

test("false gives the open-the-model text", async () => {
  const doc = makeDoc();
  bind(doc, async () => false);
  await click(doc, doc.button);
  await flush();
  assert.equal(doc.status.textContent, NOT_SHOWN);
});

test("an open that rejects gives the open-the-model text", async () => {
  const doc = makeDoc();
  bind(doc, () => Promise.reject(new Error("refused")));
  await click(doc, doc.button);
  await flush();
  assert.equal(doc.status.textContent, NOT_SHOWN);
});

test("the fake document has no innerHTML, and the result is set as text", async () => {
  const doc = makeDoc();
  assert.equal(doc.innerHTML, undefined);
  bind(doc, async () => true);
  await click(doc, doc.button);
  await flush();
  assert.equal(doc.status.textContent, SHOWN);
  console.log("locations: two fixed texts, set with textContent");
});
