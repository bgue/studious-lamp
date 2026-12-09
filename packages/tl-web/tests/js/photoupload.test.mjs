// The photo uploader (P2-VP2 S9) under `node --test`: a small fake DOM, an injected fetch and crypto.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { MAX_FILES, bind, refusalText, sha256Hex, uploadFile } from "../../src/tl_web/static/photoupload.js";

const HOSTILE = '<img src=x onerror=alert(1)>/../..\\evil.jpg';

class El {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.attrs = {};
    this.listeners = {};
    this.dataset = {};
    this.disabled = false;
    this.value = "x";
    this._text = "";
    this.parentElement = null;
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
  setAttribute(name, value) {
    this.attrs[name] = String(value);
  }
  append(...nodes) {
    for (const node of nodes) {
      node.parentElement = this;
      this.children.push(node);
    }
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  querySelector(selector) {
    if (selector === 'button[type="submit"]') return this.button || null;
    if (selector === "[data-photo-files]") return this.filesBox || null;
    if (selector === "[data-photo-ids]") return this.idsBox || null;
    return null;
  }
  fire(type) {
    const event = {
      stopped: false,
      prevented: false,
      preventDefault() {
        this.prevented = true;
      },
      stopImmediatePropagation() {
        this.stopped = true;
      },
    };
    for (const fn of this.listeners[type] || []) fn(event);
    return event;
  }
}

const doc = {
  createElement: (tag) => new El(tag),
  querySelector: (selector) => (selector === 'meta[name="csrf-token"]' ? { content: "tok-123" } : null),
};

function file(name, body = "abc") {
  const bytes = new TextEncoder().encode(body);
  return { name, arrayBuffer: async () => bytes.buffer.slice(0), size: bytes.length };
}

const webCrypto = {
  subtle: {
    digest: async (_algo, data) => createHash("sha256").update(Buffer.from(data)).digest().buffer,
  },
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

function field(files, answer) {
  const form = new El("form");
  form.button = new El("button");
  const input = new El("input");
  input.dataset = { uploadUrl: "/web/uploads/p/P123", max: "10" };
  input.files = files;
  input.form = form;
  form.append(input);
  const box = new El("span");
  box.filesBox = new El("span");
  box.idsBox = new El("span");
  box.append(input);
  const calls = [];
  const fetchFn = async (url, init) => {
    calls.push({ url, init });
    return answer(calls.length, init);
  };
  const controller = bind(input, { doc, fetchFn, cryptoApi: webCrypto, FormDataCtor: FakeForm });
  return { form, input, box, calls, controller };
}

const ok = (n) => response(201, { upload_id: `01J9Z6Q4W3X2Y1V0T9S8R7Q${String(n).padStart(3, "0")}` });
const lines = (box) => box.filesBox.children.filter((c) => c.tag === "span").map((c) => c.textContent);

test("sha256Hex is the hex digest of the bytes", async () => {
  assert.equal(await sha256Hex(file("a", "abc"), webCrypto), createHash("sha256").update("abc").digest("hex"));
});

test("hostile file names appear as text only", async () => {
  const f = field([file(HOSTILE)], ok);
  await f.controller.run();
  assert.deepEqual(lines(f.box), [`${HOSTILE}: added`]); // a textContent; innerHTML would have thrown
  assert.equal(f.box.filesBox.children[0].tag, "span");
  assert.ok(!JSON.stringify(f.box.filesBox.children.map((c) => c.attrs)).includes("onerror"));
});

test("a refusal is shown on the line of its file, the server's own text", async () => {
  const answers = [
    response(422, { error: "not_an_image", message: "the file is not a JPEG, PNG or WebP image" }),
    ok(2),
  ];
  const f = field([file("a.gif"), file("b.jpg")], (n) => answers[n - 1]);
  await f.controller.run();
  assert.deepEqual(lines(f.box), [
    "a.gif: the file is not a JPEG, PNG or WebP image",
    "b.jpg: added",
  ]);
  assert.equal(f.box.idsBox.children.length, 1); // only the accepted one is kept
});

test("a 429 shows Retry-After and an unreadable body falls back to a fixed text", async () => {
  assert.equal(
    refusalText(429, { message: "too many uploads; try again later" }, "42"),
    "too many uploads; try again later Try again in 42 seconds.",
  );
  assert.equal(refusalText(429, { message: "slow down" }, "<b>x</b>"), "slow down");
  assert.equal(refusalText(404, null, null), "Photos cannot be added here.");
  const f = field([file("a.jpg")], () => response(503, undefined));
  await f.controller.run();
  assert.deepEqual(lines(f.box), ["a.jpg: This photo could not be added."]);
});

test("a failed network call is a line, not an exception", async () => {
  const input = field([file("a.jpg")], () => {
    throw new Error("offline");
  });
  await input.controller.run();
  assert.deepEqual(lines(input.box), ["a.jpg: The upload did not go through. Try again."]);
});

test("the CSRF token is sent on every request, with the file and its hash", async () => {
  const f = field([file("a.jpg", "one"), file("b.jpg", "two")], (n) => ok(n));
  await f.controller.run();
  assert.equal(f.calls.length, 2);
  for (const call of f.calls) {
    assert.equal(call.url, "/web/uploads/p/P123");
    assert.equal(call.init.method, "POST");
    assert.equal(call.init.headers["X-CSRF-Token"], "tok-123");
    assert.deepEqual(call.init.body.entries.map(([name]) => name), ["file", "sha256"]);
  }
  assert.equal(f.calls[1].init.body.entries[1][1], createHash("sha256").update("two").digest("hex"));
});

test("a repeated answer is kept once", async () => {
  const f = field([file("a.jpg"), file("a-again.jpg")], () => ok(7));
  await f.controller.run();
  assert.equal(f.box.idsBox.children.length, 1);
  const hidden = f.box.idsBox.children[0];
  assert.equal(hidden.attrs.name, "upload_ids");
  assert.equal(hidden.attrs.type, "hidden");
});

test("a second submit is blocked while a file is in flight, and allowed after", async () => {
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const f = field([file("a.jpg")], () => gate);
  const running = f.controller.run();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(f.controller.busy(), true);
  assert.equal(f.form.button.disabled, true);
  const during = f.form.fire("submit");
  assert.ok(during.prevented && during.stopped);
  release(ok(1));
  await running;
  assert.equal(f.controller.busy(), false);
  assert.equal(f.form.button.disabled, false);
  const after = f.form.fire("submit");
  assert.ok(!after.prevented && !after.stopped);
});

test("11 files: the 11th is not sent", async () => {
  const many = Array.from({ length: MAX_FILES + 1 }, (_, i) => file(`p${i}.jpg`, `body${i}`));
  const f = field(many, (n) => ok(n));
  await f.controller.run();
  assert.equal(f.calls.length, MAX_FILES);
  assert.equal(f.box.idsBox.children.length, MAX_FILES);
  assert.equal(lines(f.box)[MAX_FILES], "p10.jpg: not added, at most 10 photos.");
});

test("uploadFile never throws", async () => {
  const result = await uploadFile(file("a.jpg"), {
    url: "/u",
    token: () => "t",
    fetchFn: async () => {
      throw new Error("boom");
    },
    cryptoApi: webCrypto,
    FormDataCtor: FakeForm,
  });
  assert.equal(result.ok, false);
});
