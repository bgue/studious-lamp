// The place a link names in the PDF viewer (P2-MOD2 T14): ?page= and &box= (ADR-0033 decision 2).
import assert from "node:assert/strict";
import test from "node:test";
import { boxPixels, parsePlace } from "../../src/tl_web/static/pdfplace.js";

test("no query is page 1 and no box", () => {
  assert.deepEqual(parsePlace("", 5), { page: 1, box: null });
  assert.deepEqual(parsePlace("?x=1", 5), { page: 1, box: null });
});

test("page is a whole number from 1 to the page count, anything else is page 1, a high one is the last", () => {
  assert.equal(parsePlace("?page=3", 5).page, 3);
  assert.equal(parsePlace("?page=9", 5).page, 5);
  for (const bad of ["0", "-2", "1.5", "abc", "", "03", "99999", "1e2", "%00"]) {
    assert.equal(parsePlace(`?page=${bad}`, 5).page, 1, bad);
  }
});

test("box is four fractions of the page with x0<x1 and y0<y1, else no box", () => {
  assert.deepEqual(parsePlace("?page=2&box=0.41,0.22,0.47,0.28", 5), {
    page: 2,
    box: [0.41, 0.22, 0.47, 0.28],
  });
  for (const bad of ["0.5,0.2,0.4,0.3", "0.1,0.5,0.2,0.4", "0,0,1", "a,b,c,d", "-0.1,0,1,1", "0,0,1.1,1", "0,0,1,1,1", ""]) {
    assert.equal(parsePlace(`?box=${bad}`, 5).box, null, bad);
  }
  assert.deepEqual(parsePlace("?box=0,0,1,1", 1).box, [0, 0, 1, 1]);
});

test("the first value of a repeated parameter wins and unknown ones are ignored", () => {
  assert.equal(parsePlace("?page=2&page=4&z=1", 5).page, 2);
});

test("boxPixels maps the fractions onto the canvas, origin top left, whole pixels", () => {
  assert.deepEqual(boxPixels([0.25, 0.5, 0.75, 1], 400, 200), { x: 100, y: 100, width: 200, height: 100 });
  assert.deepEqual(boxPixels([0, 0, 1, 1], 333, 111), { x: 0, y: 0, width: 333, height: 111 });
});
