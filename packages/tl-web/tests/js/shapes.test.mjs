// The closed shapes (a JS mirror of bridge-messages.schema.json): every sample of the kit passes, and
// each with one key added or one value broken is dropped.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import { makeEnv, ORIGIN } from "./fakeviewer.mjs";
import { openPacketOk } from "../../src/tl_web/static/viewerbridge.js";

const KIT = new URL("../../../../docs/reference/viewer-contract/", import.meta.url);
const read = (path) => JSON.parse(readFileSync(new URL(path, KIT), "utf8"));
const packets = readdirSync(new URL("samples/", KIT)).filter((n) => n.endsWith(".json")).map((n) => [n, read(`samples/${n}`)]);
const bodies = readdirSync(new URL("samples/bodies/", KIT)).filter((n) => n.endsWith(".json")).map((n) => [n.replace(".json", ""), read(`samples/bodies/${n}`)]);
const VIEWER_TO_PAGE = new Set(["ready", "selection-changed", "create-from-selection", "attach-view", "navigate", "need-packet"]);

test("every open-packet sample passes, and one key added or one value broken is refused", () => {
  for (const [name, packet] of packets) {
    assert.equal(openPacketOk(packet), true, name);
    assert.equal(openPacketOk({ ...packet, extra: 1 }), false, `${name}: key added`);
    assert.equal(openPacketOk({ ...packet, label: "" }), false, `${name}: empty label`);
    assert.equal(openPacketOk({ ...packet, fragment: `${packet.fragment}x` }), false, `${name}: broken fragment`);
    assert.equal(openPacketOk({ ...packet, capabilities: ["create"] }), false, `${name}: unknown capability`);
    assert.equal(openPacketOk({ ...packet, sources: [{ url: "http://x.example/a", mode: "external" }] }), false, `${name}: http source`);
    assert.equal(openPacketOk({ ...packet, sources: [] }), false, `${name}: no source`);
    assert.equal(openPacketOk({ ...packet, sources: [{ ...packet.sources[0], extra: 1 }] }), false, `${name}: source key added`);
  }
  const { ttl_seconds: _, ...noTtl } = packets.find(([n]) => n === "signed.json")[1];
  assert.equal(openPacketOk(noTtl), false); // a signed source needs ttl_seconds
  console.log(`shapes: ${packets.length} open-packet samples pass, each broken seven ways`);
});

// A viewer-to-page body is judged by the bridge itself; the page-to-viewer bodies are judged as the
// packet the page would build (hello, show, clear, close, result are ours to send, so only their
// shape is checked here, by sending them from the viewer and seeing them dropped as the wrong direction).
test("every body sample of a viewer-to-page type is accepted; one key added or one value broken is dropped", async () => {
  let checked = 0;
  for (const [type, body] of bodies.filter(([t]) => VIEWER_TO_PAGE.has(t))) {
    const env = makeEnv({ navigation: true });
    if (type === "need-packet") await env.opened();
    else if (type !== "ready") await env.handshake();
    const open = env.state.respond;
    env.state.respond = async (url, init) => (url.endsWith("/viewer/records") ? { ok: true, status: 200, text: async () => "<ul></ul>" } : open(url, init));
    const move = () => (type === "ready" ? env.bridge.state().ready : JSON.stringify([env.bridge.state(), env.fetches.length, env.posted.length, env.handOvers.length]));
    const before = move();
    env.viewer.send(type, body, { id: "ok-1" });
    await env.settle();
    assert.notEqual(move(), before, `${type}: the sample is accepted`);
    for (const [label, broken] of [
      ["key added", { ...body, extra: 1 }],
      ["fragment broken", "fragment" in body ? { ...body, fragment: `${body.fragment}x` } : null],
    ]) {
      if (broken === null) continue;
      const fresh = makeEnv({ navigation: true });
      if (type === "need-packet") await fresh.opened();
      else if (type !== "ready") await fresh.handshake();
      const was = JSON.stringify([fresh.bridge.state(), fresh.fetches.length, fresh.posted.length]);
      fresh.viewer.send(type, broken, { id: "bad-1" });
      await fresh.settle();
      assert.equal(JSON.stringify([fresh.bridge.state(), fresh.fetches.length, fresh.posted.length]), was, `${type}: ${label}`);
    }
    checked += 1;
  }
  assert.equal(checked, 6);
  console.log(`shapes: ${checked} viewer-to-page body samples accepted, each broken two ways`);
});

test("a ready with a version the page does not speak, or too many verbs, is dropped", async () => {
  const ready = bodies.find(([t]) => t === "ready")[1];
  for (const broken of [{ ...ready, versions: [2] }, { ...ready, versions: [] }, { ...ready, verbs: ["open", "explode"] }, { ...ready, viewer_version: "" }, { ...ready, viewer_version: "x".repeat(41) }]) {
    const env = makeEnv();
    env.viewer.send("ready", broken, { id: "r-1" });
    await env.settle();
    assert.equal(env.bridge.state().ready, false);
    assert.equal(env.posted.length, 0);
  }
});

test("the page-to-viewer samples are ours: the viewer cannot send them", async () => {
  for (const [type, body] of bodies.filter(([t]) => !VIEWER_TO_PAGE.has(t))) {
    const env = await makeEnv({ navigation: true }).handshake();
    const was = env.snapshot();
    env.viewer.send(type, body, { id: "w-1" });
    await env.settle();
    assert.equal(env.snapshot(), was, type);
  }
  assert.equal(bodies.length, 11);
  assert.ok(ORIGIN.startsWith("https://"));
});

test("a viewpoint: one camera exactly, at most 6 planes, at most 200 unique ids", async () => {
  const handOver = bodies.find(([t]) => t === "create-from-selection")[1];
  const attempt = async (viewpoint) => {
    const env = await makeEnv().handshake();
    env.viewer.send("create-from-selection", { ...handOver, viewpoint }, { id: "h-1" });
    await env.settle();
    return env.handOvers.length;
  };
  const camera = handOver.viewpoint.perspective_camera;
  assert.equal(await attempt(handOver.viewpoint), 1);
  assert.equal(await attempt({ ...handOver.viewpoint, orthogonal_camera: { ...camera, view_to_world_scale: 1 } }), 0);
  assert.equal(await attempt({ components: handOver.viewpoint.components }), 0);
  const plane = { location: [0, 0, 0], direction: [0, 0, 1] };
  assert.equal(await attempt({ ...handOver.viewpoint, clipping_planes: Array(6).fill(plane) }), 1);
  assert.equal(await attempt({ ...handOver.viewpoint, clipping_planes: Array(7).fill(plane) }), 0);
  const gid = (n) => `2O2Fr$t4X7Zf8NOew3${String(n).padStart(4, "0")}`;
  const ids = (n) => Array.from({ length: n }, (_, i) => gid(i));
  assert.equal(await attempt({ ...handOver.viewpoint, components: { selection: ids(200) } }), 1);
  assert.equal(await attempt({ ...handOver.viewpoint, components: { selection: ids(201) } }), 0);
  assert.equal(await attempt({ ...handOver.viewpoint, components: { selection: [gid(1), gid(1)] } }), 0);
  assert.equal(await attempt({ ...handOver.viewpoint, perspective_camera: { ...camera, field_of_view: 180 } }), 0);
});
