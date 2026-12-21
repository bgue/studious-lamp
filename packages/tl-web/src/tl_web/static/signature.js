// The signature question of the fill page (P2-SITEFORMS S9; Sec-18): a canvas the person draws on
// (mouse, touch and pen through pointer events), Clear and Use buttons. Use turns the drawing into
// a PNG, sends it through the shared `uploadFile` (the held upload of `POST /web/uploads/p/<id>`)
// and keeps the answered upload id in a hidden `input[data-signature-q]` that `forms.js` sends as
// the answer; the server turns the held upload into a file at submit. ES module, no dependency.
// Every name and message is set with textContent, never as markup; the canvas is sized by its
// attributes and `touch-action` is the stylesheet's (`forms.css`), so no inline style is written.
// The document, `fetch`, `crypto` and the CSRF token are injectable so the functions run under
// `node --test` (packages/tl-web/tests/js/signature.test.mjs).
import { uploadFile } from "./photoupload.js";

export const WIDTH = 480;
export const HEIGHT = 160;
export const MIN_SEGMENTS = 4; // fewer moves than this is a tap, not a signature
export const MIN_SPAN = 12; // the drawing must cover this many pixels either way
export const NO_INK = "Draw your signature first.";
export const NOT_MADE = "The signature could not be made. Try again.";
export const USED = "Signature kept.";
export const KEPT = "A signature from your draft is kept. Draw again to replace it.";
export const CHANGED = "Press Use to keep this signature.";

// The ink on one canvas: strokes of points, drawn through the 2d context as they arrive.
export class Pad {
  constructor(ctx) {
    this.ctx = ctx;
    this.strokes = [];
    this.pen = null; // the stroke being drawn
    this.segments = 0;
    this.box = null; // [minX, minY, maxX, maxY] of every point
  }

  down(x, y) {
    this.pen = [[x, y]];
    this.strokes.push(this.pen);
    this._grow(x, y);
  }

  move(x, y) {
    if (!this.pen) return false;
    const [fromX, fromY] = this.pen[this.pen.length - 1];
    this.pen.push([x, y]);
    this.segments += 1;
    this._grow(x, y);
    this.ctx.beginPath();
    this.ctx.moveTo(fromX, fromY);
    this.ctx.lineTo(x, y);
    this.ctx.stroke();
    return true;
  }

  up() {
    this.pen = null;
  }

  clear(width, height) {
    this.strokes = [];
    this.pen = null;
    this.segments = 0;
    this.box = null;
    this.ctx.clearRect(0, 0, width, height);
  }

  // True once there is a drawing and not a tap: enough moves over enough ground.
  inked() {
    if (this.segments < MIN_SEGMENTS || !this.box) return false;
    const [x0, y0, x1, y1] = this.box;
    return x1 - x0 >= MIN_SPAN || y1 - y0 >= MIN_SPAN;
  }

  _grow(x, y) {
    if (!this.box) this.box = [x, y, x, y];
    else this.box = [Math.min(this.box[0], x), Math.min(this.box[1], y), Math.max(this.box[2], x), Math.max(this.box[3], y)];
  }
}

function toBlob(canvas) {
  return new Promise((resolve) => {
    try {
      canvas.toBlob((blob) => resolve(blob || null), "image/png");
    } catch {
      resolve(null);
    }
  });
}

// Use: nothing drawn is not accepted; otherwise the PNG is uploaded. `{ ok, uploadId }` or
// `{ ok: false, text }` where text is the server's own line for a refusal. Never throws.
export async function useSignature(pad, canvas, deps) {
  if (!pad.inked()) return { ok: false, text: NO_INK };
  const blob = await toBlob(canvas);
  if (!blob) return { ok: false, text: NOT_MADE };
  return uploadFile(blob, deps);
}

function csrfToken(doc) {
  const meta = doc.querySelector('meta[name="csrf-token"]');
  return meta ? meta.content : "";
}

function button(doc, label) {
  const b = doc.createElement("button");
  b.setAttribute("type", "button");
  b.setAttribute("class", "tl-btn");
  b.textContent = label;
  return b;
}

// One signature question: label, canvas, buttons, status and the hidden answer. Returns the parts
// so a test can drive them.
export function mountOne(root, question, options = {}) {
  const doc = options.doc || globalThis.document;
  const deps = {
    url: options.url,
    token: options.token || (() => csrfToken(doc)),
    fetchFn: options.fetchFn || ((...args) => globalThis.fetch(...args)),
    cryptoApi: options.cryptoApi || globalThis.crypto,
    FormDataCtor: options.FormDataCtor,
  };
  const box = doc.createElement("div");
  box.setAttribute("class", "tl-signature");
  const label = doc.createElement("p");
  label.setAttribute("class", "tl-signature-label");
  label.textContent = question.required ? `${question.text} (required)` : question.text;
  const canvas = doc.createElement("canvas");
  canvas.setAttribute("class", "tl-signature-pad");
  canvas.setAttribute("width", String(WIDTH));
  canvas.setAttribute("height", String(HEIGHT));
  const ctx = canvas.getContext("2d");
  ctx.lineWidth = 2;
  ctx.lineCap = "round";
  ctx.strokeStyle = "#000";
  const clear = button(doc, "Clear");
  const use = button(doc, "Use");
  const status = doc.createElement("span");
  status.setAttribute("class", "tl-status");
  status.setAttribute("role", "status");
  const hidden = doc.createElement("input");
  hidden.setAttribute("type", "hidden");
  hidden.setAttribute("data-signature-q", question.id);
  hidden.setAttribute("data-required", question.required ? "1" : "0");
  hidden.value = options.saved || "";
  if (hidden.value) status.textContent = KEPT;
  const pad = new Pad(ctx);
  let busy = false;

  const point = (event) => {
    const rect = canvas.getBoundingClientRect();
    const sx = rect.width ? canvas.width / rect.width : 1;
    const sy = rect.height ? canvas.height / rect.height : 1;
    return [(event.clientX - rect.left) * sx, (event.clientY - rect.top) * sy];
  };
  const changed = () => {
    if (hidden.value) {
      hidden.value = ""; // the drawing is no longer the one that was kept
      status.textContent = CHANGED;
    }
  };
  canvas.addEventListener("pointerdown", (event) => {
    if (busy) return;
    event.preventDefault();
    if (canvas.setPointerCapture) canvas.setPointerCapture(event.pointerId);
    changed();
    pad.down(...point(event));
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!pad.pen) return;
    event.preventDefault();
    pad.move(...point(event));
  });
  for (const type of ["pointerup", "pointercancel", "pointerleave"]) canvas.addEventListener(type, () => pad.up());
  clear.addEventListener("click", () => {
    if (busy) return;
    pad.clear(canvas.width, canvas.height);
    hidden.value = "";
    status.textContent = "";
  });
  async function press() {
    if (busy) return { ok: false, text: "" };
    busy = true;
    use.disabled = true;
    status.textContent = "Sending";
    try {
      const result = await useSignature(pad, canvas, deps);
      if (result.ok) {
        hidden.value = result.uploadId;
        status.textContent = USED;
      } else {
        hidden.value = "";
        status.textContent = result.text;
      }
      return result;
    } finally {
      busy = false;
      use.disabled = false;
    }
  }
  use.addEventListener("click", press);
  box.append(label, canvas, clear, use, status, hidden);
  root.append(box);
  return { box, canvas, pad, clear, use, status, hidden, press };
}

// The fill page: `#signatures` carries the questions (`data-signature`, a JSON list of
// `{id, text, required}`) and the upload route (`data-upload-url`). Saved answers of a draft
// (`#answers_json`) fill in the kept upload ids.
export function mount(root, options = {}) {
  const doc = options.doc || globalThis.document;
  let questions = [];
  try {
    questions = JSON.parse(root.dataset.signature || "[]");
  } catch {
    questions = [];
  }
  const saved = {};
  const answers = doc.getElementById ? doc.getElementById("answers_json") : null;
  try {
    for (const a of JSON.parse((answers && answers.value) || "[]")) {
      if (a && typeof a.q === "string" && typeof a.value === "string") saved[a.q] = a.value;
    }
  } catch {
    /* an unreadable draft block keeps nothing */
  }
  return questions
    .filter((q) => q && typeof q.id === "string" && typeof q.text === "string")
    .map((q) => mountOne(root, q, { ...options, doc, url: root.dataset.uploadUrl, saved: saved[q.id] }));
}

const root = globalThis.document ? globalThis.document.getElementById("signatures") : null;
if (root) mount(root);
