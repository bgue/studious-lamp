// The bridge conformance test (P2-VP2 S2; ADR-0033 decision 5): the hostile cases, the accepted
// flows, the three asserted cases and the navigation-off test (i). Run by `just test-js`.
import assert from "node:assert/strict";
import test from "node:test";
import {
  CAMERA, DRAWING, HOSTILE, MODEL, MODEL_E, ORIGIN, OTHER_MODEL, PACKET, PROJECT, RECORDS_HTML, VIEWPOINT,
  htmlResponse, jpeg, jsonResponse, makeEnv, png,
} from "./fakeviewer.mjs";

const counts = { hostile: 0, accepted: 0, asserted: 0 };

test("every hostile case is dropped: no request, no answer, no change", async () => {
  for (const c of HOSTILE) {
    const env = makeEnv({ navigation: Boolean(c.nav) });
    await c.setup(env);
    await env.settle();
    const before = env.snapshot();
    await c.send(env);
    await env.settle();
    assert.equal(env.snapshot(), before, `case ${c.id}: ${c.name}`);
    counts.hostile += 1;
  }
  console.log(`hostile cases: ${counts.hostile} dropped, each with no request, no answer and no change`);
  assert.ok(counts.hostile >= 24);
});

test("every hostile case of the ADR list is in the table by name", () => {
  const names = HOSTILE.map((c) => c.name).join(" | ");
  for (const needle of [
    "another origin", "not the frame", "origin null", "before ready", "unknown type", "unknown tl",
    "open from the viewer", "result from the viewer", "json missing", "json not a string", "over 64 KiB",
    "not JSON", "outside the closed shape", "__proto__", "constructor", "parser refuses", "takes none",
    "over 2 MiB", "not a Blob", "SVG", "HTML", "repeated hand-over id", "over 4 a second", "over 6 a minute",
    "after the pane closed", "navigated elsewhere", "navigation is off", "hello from", "show from",
    "clear from", "close from", "drawing", "neither s nor e", "more than 20", "an address", "a record id",
    "need-packet with a fragment", "before the page sent any open", "over 1 in 10 seconds",
    "over 12 in 10 minutes", "navigate over 1 a second", "30 in 10 minutes", "in flight",
  ]) assert.ok(names.includes(needle), needle);
});

test("a message from the frame at the right origin is accepted and nothing else is", async () => {
  const env = makeEnv();
  await env.handshake();
  env.viewer.send("selection-changed", { fragment: MODEL_E(1) });
  assert.equal(env.bridge.state().selection, MODEL_E(1));
  env.viewer.send("selection-changed", { fragment: MODEL_E(2) }, { origin: "https://viewer.example.evil" });
  env.viewer.send("selection-changed", { fragment: MODEL_E(3) }, { origin: `${ORIGIN}/` });
  env.viewer.send("selection-changed", { fragment: MODEL_E(4) }, { source: env.otherWindow });
  assert.equal(env.bridge.state().selection, MODEL_E(1));
  counts.accepted += 1;
});

test("ready is answered once with hello, and nothing is posted before it", async () => {
  const env = makeEnv();
  assert.deepEqual(env.posted, []);
  env.viewer.send("selection-changed", { fragment: MODEL_E() });
  await env.settle();
  assert.deepEqual(env.posted, []);
  await env.handshake();
  assert.equal(env.posted.length, 1);
  const hello = env.posted[0];
  assert.equal(hello.target, ORIGIN); // never "*"
  assert.equal(hello.message.type, "hello");
  assert.equal(hello.message.id, "v-ready");
  assert.deepEqual(JSON.parse(hello.message.json), { version: 1, capabilities: [] });
  env.viewer.ready({}, { id: "v-ready-2" });
  await env.settle();
  assert.equal(env.posted.length, 1);
  counts.accepted += 1;
});

test("hello lists navigate only when navigation is on", async () => {
  const off = await makeEnv({ navigation: false }).handshake();
  const on = await makeEnv({ navigation: true }).handshake();
  assert.deepEqual(JSON.parse(off.posted[0].message.json).capabilities, []);
  assert.deepEqual(JSON.parse(on.posted[0].message.json).capabilities, ["navigate"]);
  counts.accepted += 2;
});

test("the canned open flow: one request with the CSRF header, then open, unchanged, to the origin", async () => {
  const env = makeEnv();
  await env.handshake();
  env.state.respond = async () => jsonResponse(PACKET);
  assert.equal(await env.bridge.openFragment(MODEL), true);
  assert.equal(env.fetches.length, 1);
  const { url, init } = env.fetches[0];
  assert.equal(url, `/web/p/${PROJECT}/viewer/open`);
  assert.equal(init.method, "POST");
  assert.equal(init.headers["X-CSRF-Token"], "csrf-token-1");
  assert.equal(new URLSearchParams(init.body).get("fragment"), MODEL);
  const open = env.posted.at(-1);
  assert.equal(open.message.type, "open");
  assert.equal(open.target, ORIGIN);
  assert.deepEqual(JSON.parse(open.message.json), PACKET);
  counts.accepted += 1;
});

test("an openFragment before ready waits: no request until the viewer is ready", async () => {
  const env = makeEnv();
  env.state.respond = async () => jsonResponse(PACKET);
  const waiting = env.bridge.openFragment(MODEL);
  await env.settle();
  assert.equal(env.fetches.length, 0);
  await env.handshake();
  assert.equal(await waiting, true);
  assert.equal(env.fetches.length, 1);
  assert.deepEqual(env.types(), ["hello", "open"]);
});

test("an open the server refuses posts close; a bad packet or a failure posts nothing", async () => {
  const env = await makeEnv().handshake();
  env.state.respond = async () => jsonResponse({}, 404);
  assert.equal(await env.bridge.openFragment(MODEL), false);
  assert.equal(env.types().at(-1), "close");
  const n = env.posted.length;
  env.state.respond = async () => jsonResponse({ ...PACKET, extra: 1 });
  assert.equal(await env.bridge.openFragment(MODEL), false);
  env.state.respond = async () => {
    throw new Error("network");
  };
  assert.equal(await env.bridge.openFragment(MODEL), false);
  assert.equal(await env.bridge.openFragment("not a fragment"), false);
  assert.equal(env.posted.length, n);
});

test("need-packet: only after an open; the page asks again for the place it last opened and answers with the same id", async () => {
  const env = await makeEnv().opened(MODEL_E(3));
  env.viewer.send("need-packet", {}, { id: "n-7" });
  await env.settle();
  assert.equal(env.fetches.length, 2);
  assert.equal(new URLSearchParams(env.fetches[1].init.body).get("fragment"), MODEL_E(3));
  const again = env.posted.at(-1);
  assert.equal(again.message.type, "open");
  assert.equal(again.message.id, "n-7");
  counts.accepted += 1;
});

test("need-packet refused or failed posts close", async () => {
  const env = await makeEnv().opened();
  env.state.respond = async () => jsonResponse({}, 404);
  env.viewer.send("need-packet", {}, { id: "n-1" });
  await env.settle();
  assert.equal(env.types().at(-1), "close");
  env.tick(11_000);
  env.state.respond = async () => {
    throw new Error("network");
  };
  env.viewer.send("need-packet", {}, { id: "n-2" });
  await env.settle();
  assert.equal(env.types().at(-1), "close");
  assert.equal(env.types().filter((t) => t === "close").length, 2);
});

test("a hand-over goes to handlers.handOver and its result is posted with the same id", async () => {
  const env = await makeEnv().handshake();
  env.viewer.send("create-from-selection", { fragment: MODEL_E(), viewpoint: VIEWPOINT }, { id: "h-1", blob: png() });
  env.viewer.send("attach-view", { fragment: MODEL_E(), viewpoint: { ...VIEWPOINT, perspective_camera: CAMERA } }, { id: "h-2", blob: jpeg() });
  await env.settle();
  assert.equal(env.handOvers.length, 2);
  assert.equal(env.handOvers[0].fragment, MODEL_E());
  assert.ok(env.handOvers[0].blob instanceof Blob);
  const results = env.posted.filter((p) => p.message.type === "result");
  assert.deepEqual(results.map((r) => [r.message.id, JSON.parse(r.message.json)]), [
    ["h-1", { ok: true, text: "Created." }],
    ["h-2", { ok: true, text: "Attached." }],
  ]);
  assert.equal(env.fetches.length, 0); // the bridge itself makes no server call for a hand-over
  counts.accepted += 2;
});

test("a hand-over with no handler, or one that throws, is answered 'That did not work.'", async () => {
  for (const handOver of ["none", "throw"]) {
    const env = await makeEnv({ handOver }).handshake();
    env.viewer.send("create-from-selection", { fragment: MODEL_E(), viewpoint: VIEWPOINT }, { id: "h-1" });
    await env.settle();
    const result = env.posted.at(-1);
    assert.equal(result.message.type, "result");
    assert.deepEqual(JSON.parse(result.message.json), { ok: false, text: "That did not work." });
  }
});

test("selection-changed makes no server call and no answer", async () => {
  const env = await makeEnv().handshake();
  const n = env.posted.length;
  env.viewer.send("selection-changed", { fragment: MODEL_E() });
  await env.settle();
  assert.equal(env.fetches.length, 0);
  assert.equal(env.posted.length, n);
});

test("a transferred port is ignored: never used, and the message is judged without it", async () => {
  const env = await makeEnv().handshake();
  let touched = 0;
  const port = new Proxy({}, { get: () => (touched += 1), set: () => (touched += 1) });
  env.viewer.send("selection-changed", { fragment: MODEL_E(1) }, { ports: [port] });
  assert.equal(env.bridge.state().selection, MODEL_E(1));
  const before = env.snapshot();
  env.viewer.send("selection-changed", { fragment: `${MODEL}?e=short` }, { ports: [port] });
  await env.settle();
  assert.equal(env.snapshot(), before);
  assert.equal(touched, 0);
});

test("viewer text that carries markup is never inserted anywhere", async () => {
  const env = makeEnv({ navigation: true });
  env.viewer.ready({ viewer_version: "<img src=x onerror=alert(1)>" });
  await env.settle();
  assert.equal(env.swaps.length, 0);
  assert.ok(!JSON.stringify(env.posted).includes("onerror"));
  counts.asserted += 1;
});

// --- navigation ----------------------------------------------------------------------------------

test("navigate (navigation on): one request, the server's list swapped in, result posted, nothing else moves", async () => {
  const env = makeEnv({ navigation: true });
  await env.handshake();
  env.state.respond = async () => htmlResponse(RECORDS_HTML);
  const before = { href: env.win.location.href, form: env.form.value };
  env.viewer.send("navigate", { fragment: MODEL_E() }, { id: "g-1" });
  await env.settle();
  assert.equal(env.fetches.length, 1);
  assert.equal(env.fetches[0].url, `/web/p/${PROJECT}/viewer/records`);
  assert.equal(env.fetches[0].init.headers["X-CSRF-Token"], "csrf-token-1");
  assert.deepEqual(env.swaps, [{ target: env.records, html: RECORDS_HTML }]);
  const result = env.posted.at(-1);
  assert.equal(result.message.id, "g-1");
  assert.deepEqual(JSON.parse(result.message.json), { ok: true, text: "Shown on the page." });
  assert.equal(result.target, ORIGIN);
  // asserted: the address, any link and any form are never touched
  assert.equal(env.win.location.href, before.href);
  assert.equal(env.win.location.assigned, 0);
  assert.equal(env.win.history.pushed, 0);
  assert.equal(env.form.value, before.form);
  counts.asserted += 1;
});

test("a single match is still a list: it is inserted and the page address does not change (r5)", async () => {
  const env = makeEnv({ navigation: true });
  await env.handshake();
  env.state.respond = async () => htmlResponse(RECORDS_HTML); // a list of exactly one row
  env.viewer.send("navigate", { fragment: MODEL_E() }, { id: "g-1" });
  await env.settle();
  assert.equal(env.swaps.length, 1);
  assert.equal(env.win.location.assigned, 0);
  assert.equal(env.win.location.href, "https://tl.example/web/p/P123/rfis");
  counts.asserted += 1;
});

test("no text from the viewer appears in the list: only the server's markup is inserted", async () => {
  const env = makeEnv({ navigation: true });
  env.viewer.ready({ viewer_version: "<script>alert(1)</script>" });
  await env.settle();
  env.state.respond = async () => htmlResponse(RECORDS_HTML);
  env.viewer.send("navigate", { fragment: MODEL_E() }, { id: "g-1" });
  await env.settle();
  assert.deepEqual(env.swaps.map((s) => s.html), [RECORDS_HTML]);
  assert.ok(!env.swaps[0].html.includes("alert"));
  counts.asserted += 1;
});

test("a navigate the server refuses is answered 'That did not work.' and inserts nothing", async () => {
  const env = makeEnv({ navigation: true });
  await env.handshake();
  env.state.respond = async () => htmlResponse("denied", 429);
  env.viewer.send("navigate", { fragment: MODEL_E() }, { id: "g-1" });
  await env.settle();
  assert.equal(env.swaps.length, 0);
  assert.deepEqual(JSON.parse(env.posted.at(-1).message.json), { ok: false, text: "That did not work." });
});

test("follow and clearFollow (navigation on): show for the same model and revision only, 4 a second", async () => {
  const env = makeEnv({ navigation: true });
  await env.opened(MODEL);
  assert.equal(env.bridge.follow(MODEL_E(1), "select"), true);
  const show = env.posted.at(-1).message;
  assert.equal(show.type, "show");
  assert.deepEqual(JSON.parse(show.json), { fragment: MODEL_E(1), label: PACKET.label, mode: "select" });
  assert.equal(env.bridge.follow(OTHER_MODEL, "select"), false); // another model: an open, not a show
  assert.equal(env.bridge.follow(DRAWING, "select"), false);
  assert.equal(env.bridge.follow(MODEL_E(2), "zoom"), false); // not a mode
  for (let n = 2; n <= 4; n += 1) assert.equal(env.bridge.follow(MODEL_E(n), "highlight"), true);
  assert.equal(env.bridge.follow(MODEL_E(5), "highlight"), false); // the fifth in a second
  env.tick(1001);
  assert.equal(env.bridge.follow(MODEL_E(5), "isolate"), true);
  assert.equal(env.bridge.clearFollow(), true);
  assert.equal(env.posted.at(-1).message.type, "clear");
});

test("Off-test (i): with navigation off a navigate is dropped with no fetch and show or clear is never posted", async () => {
  const env = makeEnv(); // the default: navigation off
  await env.opened(MODEL);
  const fetches = env.fetches.length;
  env.viewer.send("navigate", { fragment: MODEL_E() }, { id: "g-1" });
  await env.settle();
  assert.equal(env.fetches.length, fetches); // no request
  assert.equal(env.swaps.length, 0);
  assert.equal(env.bridge.follow(MODEL_E(1), "select"), false);
  assert.equal(env.bridge.clearFollow(), false);
  env.tick(5000);
  assert.equal(env.bridge.follow(MODEL_E(2), "isolate"), false);
  assert.ok(!env.types().some((t) => ["show", "clear", "result"].includes(t)));
  assert.deepEqual(env.types(), ["hello", "open"]);
});

// --- closing -------------------------------------------------------------------------------------

test("collapsing posts close once and every later message is dropped", async () => {
  const env = await makeEnv({ navigation: true }).opened();
  env.bridge.close();
  assert.equal(env.types().at(-1), "close");
  const n = env.posted.length;
  env.bridge.close();
  env.viewer.send("selection-changed", { fragment: MODEL_E() });
  env.viewer.send("need-packet", {}, { id: "n-1" });
  env.viewer.send("navigate", { fragment: MODEL_E() }, { id: "g-1" });
  await env.settle();
  assert.equal(env.posted.length, n);
  assert.equal(env.win.listeners.size, 0);
  assert.equal(await env.bridge.openFragment(MODEL), false);
  assert.equal(env.bridge.follow(MODEL_E(1), "select"), false);
  assert.equal(env.fetches.length, 1); // the one open before the collapse
});

test("the frame closing mid-open: a late packet is dropped and never posted", async () => {
  const env = await makeEnv().handshake();
  let release;
  env.state.respond = () => new Promise((resolve) => (release = () => resolve(jsonResponse(PACKET))));
  const pending = env.bridge.openFragment(MODEL);
  await env.settle();
  env.bridge.close();
  release();
  assert.equal(await pending, false);
  assert.ok(!env.types().includes("open"));
});

test("counts", () => {
  console.log(`accepted flows: ${counts.accepted}; asserted cases: ${counts.asserted} checks over the 3 asserted cases (address and link untouched, form untouched, no viewer text in the list); hostile: ${counts.hostile}`);
  assert.ok(counts.asserted >= 3);
  assert.ok(HOSTILE.length >= 24);
});
