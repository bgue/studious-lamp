// fragmentOk against the vector file of the contract kit (P2-VP2 S1 froze it): every accepted vector
// is accepted and every refused vector is refused, so the JS mirror cannot drift from the parser.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fragmentOk, navigateFragmentOk, parseFragment } from "../../src/tl_web/static/viewerbridge.js";

const vectors = JSON.parse(readFileSync(new URL("../../../../docs/reference/viewer-contract/fragment-vectors.json", import.meta.url), "utf8"));

test("every accepted vector is accepted", () => {
  for (const v of vectors.accept) {
    assert.equal(fragmentOk(v.input), true, `${v.id}: ${v.note}`);
    assert.equal(v.input, v.canonical); // an accepted input is its own canonical form
  }
  console.log(`fragmentOk: ${vectors.accept.length} accepted vectors accepted`);
});

test("every refused vector is refused", () => {
  for (const v of vectors.refuse) assert.equal(fragmentOk(v.input), false, `${v.id}: ${v.reason}`);
  console.log(`fragmentOk: ${vectors.refuse.length} refused vectors refused`);
});

test("anything that is not a string is refused, and a trailing zero is refused", () => {
  for (const x of [undefined, null, 1, {}, [], true]) assert.equal(fragmentOk(x), false);
  const base = "tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@~";
  assert.equal(fragmentOk(`${base}?b=1.5,0,0,10,10,10`), true);
  assert.equal(fragmentOk(`${base}?b=1.50,0,0,10,10,10`), false);
  assert.equal(fragmentOk(`${base}?b=2.0,0,0,10,10,10`), false);
  assert.equal(fragmentOk(`${base}?b=-0,0,0,10,10,10`), false);
  assert.equal(fragmentOk(`${base}\n`), false);
  assert.equal(parseFragment(base).place, "m/01ARZ3NDEKTSV4RRFFQ69G5FAV@~");
});

test("navigate takes a model with s or e of at most 20 ids, nothing else", () => {
  const doc = "tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@~";
  const gid = (n) => `2O2Fr$t4X7Zf8NOew3FL${String(n).padStart(2, "0")}`;
  const ids = (n) => Array.from({ length: n }, (_, i) => gid(i)).join(".");
  assert.equal(navigateFragmentOk(`${doc}?e=${ids(20)}`), true);
  assert.equal(navigateFragmentOk(`${doc}?e=${ids(21)}`), false);
  assert.equal(navigateFragmentOk(`${doc}?s=01ARZ3NDEKTSV4RRFFQ69G5FAX`), true);
  assert.equal(navigateFragmentOk(`${doc}?s=01ARZ3NDEKTSV4RRFFQ69G5FAX&e=${gid(1)}`), true);
  assert.equal(navigateFragmentOk(doc), false);
  assert.equal(navigateFragmentOk(`${doc}?b=0,0,0,1,1,1`), false);
  assert.equal(navigateFragmentOk("tlf:1/d/01ARZ3NDEKTSV4RRFFQ69G5FAV@~?p=1"), false);
});
