// The photo field of a create form: each chosen file is hashed, sent to the upload route and its
// answered id is kept as a hidden `upload_ids` input of the form (ADR-0033 decisions 7 and 7a).
// ES module, no dependency. Every name and message is set with textContent, never as markup.
// `fetch`, `crypto`, the document and the CSRF token are injectable so the functions run under
// `node --test` (packages/tl-web/tests/js/photoupload.test.mjs).
export const MAX_FILES = 10;
const WAIT_SHAPE = /^[0-9]{1,5}$/;
const FALLBACK = {
  403: "The page has expired. Reload it and try again.",
  404: "Photos cannot be added here.",
  413: "This photo is too large.",
};

// SHA-256 of a file as lower-case hex.
export async function sha256Hex(blob, cryptoApi = globalThis.crypto) {
  const digest = await cryptoApi.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

// The line shown for a refusal: the server's own text, and for a 429 the wait it asks for.
export function refusalText(status, body, retryAfter) {
  let text = body && typeof body.message === "string" && body.message ? body.message : "";
  if (!text) text = FALLBACK[status] || "This photo could not be added.";
  if (status === 429 && typeof retryAfter === "string" && WAIT_SHAPE.test(retryAfter)) {
    text += ` Try again in ${retryAfter} seconds.`;
  }
  return text;
}

// Send one file. `{ ok: true, uploadId }` or `{ ok: false, text }`; never throws.
export async function uploadFile(file, { url, token, fetchFn, cryptoApi, FormDataCtor }) {
  try {
    const form = new (FormDataCtor || globalThis.FormData)();
    form.append("file", file);
    form.append("sha256", await sha256Hex(file, cryptoApi));
    const response = await fetchFn(url, {
      method: "POST",
      headers: { "X-CSRF-Token": token() },
      body: form,
      credentials: "same-origin",
    });
    let body = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    if (response.status === 201 && body && typeof body.upload_id === "string") {
      return { ok: true, uploadId: body.upload_id };
    }
    return { ok: false, text: refusalText(response.status, body, response.headers.get("Retry-After")) };
  } catch {
    return { ok: false, text: "The upload did not go through. Try again." };
  }
}

function csrfToken(doc) {
  const meta = doc.querySelector('meta[name="csrf-token"]');
  return meta ? meta.content : "";
}

// Wire one `input[data-photo]`. Returns `{ run, busy }`: `run()` uploads the input's files now (the
// first change arrives before this is bound); later changes run by themselves.
export function bind(input, options = {}) {
  const doc = options.doc || globalThis.document;
  const deps = {
    url: input.dataset.uploadUrl,
    token: options.token || (() => csrfToken(doc)),
    fetchFn: options.fetchFn || ((...args) => globalThis.fetch(...args)),
    cryptoApi: options.cryptoApi || globalThis.crypto,
    FormDataCtor: options.FormDataCtor,
  };
  const max = Number(input.dataset.max) || MAX_FILES;
  const form = input.form;
  const files = options.files || input.parentElement.querySelector("[data-photo-files]");
  const ids = options.ids || input.parentElement.querySelector("[data-photo-ids]");
  const kept = new Set();
  let inFlight = 0;

  const line = (text) => {
    const item = doc.createElement("span");
    item.textContent = text;
    files.append(item, doc.createElement("br"));
    return item;
  };
  const lock = (on) => {
    inFlight += on ? 1 : -1;
    input.disabled = inFlight > 0;
    const button = form ? form.querySelector('button[type="submit"]') : null;
    if (button) button.disabled = inFlight > 0;
  };
  const keep = (uploadId) => {
    if (kept.has(uploadId)) return; // the same bytes again answer the same id
    kept.add(uploadId);
    const hidden = doc.createElement("input");
    hidden.setAttribute("type", "hidden");
    hidden.setAttribute("name", "upload_ids");
    hidden.setAttribute("value", uploadId);
    ids.append(hidden);
  };

  async function run() {
    const chosen = Array.from(input.files || []);
    input.value = "";
    lock(true);
    try {
      for (const file of chosen) {
        if (kept.size >= max) {
          line(`${file.name}: not added, at most ${max} photos.`);
          continue;
        }
        const item = line(`${file.name}: adding`);
        const result = await uploadFile(file, deps);
        if (result.ok) {
          keep(result.uploadId);
          item.textContent = `${file.name}: added`;
        } else {
          item.textContent = `${file.name}: ${result.text}`;
        }
      }
    } finally {
      lock(false);
    }
  }

  // No second submit while a file is in flight (htmx listens on the form as well).
  if (form) {
    form.addEventListener(
      "submit",
      (event) => {
        if (inFlight > 0) {
          event.preventDefault();
          event.stopImmediatePropagation();
        }
      },
      true,
    );
  }
  input.addEventListener("change", run);
  return { run, busy: () => inFlight > 0 };
}
