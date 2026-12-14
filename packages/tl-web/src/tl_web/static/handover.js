// The hand-over of the viewer's Create and Attach presses (P2-MOD3-T5, ADR-0033 decision 3 (b)).
// It sets `handlers.handOver` of viewerbridge.js: the snapshot picture goes to the upload route, then
// either the next "New <label>" form request carries the fragment, the viewpoint and the snapshot id,
// or the record page's attach-view route is posted to. The record page's "Attach a model view" button
// only opens the pane and writes one fixed line. Every text is fixed and set with textContent; nothing
// from the viewer or the page is ever put in markup. All browser objects are injected (node --test).
// Self-start only in a browser on a project page: `/web/p/<project>/...`.

const RESULT_CREATED = "Shown on the page.";
const RESULT_ATTACHED = "Attached.";
const RESULT_FAILED = "That did not work.";
const PRESS_TEXT = "Choose the view in the model, then press Attach there.";
const ARM_MS = 5 * 60 * 1000;
const FORM_PATH = /^\/web\/p\/([^/]+)\/new\/[A-Za-z0-9]+\/form$/;
const PROJECT_PATH = /^\/web\/p\/([^/]+)\//;
const NEW_BUTTONS = "button[data-new]";
const ATTACH_ID = "rec-attach-view";
const STATUS_ID = "rec-attach-status";
const RAIL_SELECTOR = "#tl-viewer-rail";

function csrfToken(env) {
  const meta = env.document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") || "" : "";
}

// The upload route: `{ uploadId }` on 201 with a string id, else null. Never throws.
async function uploadSnapshot(env, blob) {
  const form = new env.FormData();
  form.append("file", blob);
  form.append("sha256", await sha256(env, blob));
  form.append("kind", "snapshot");
  const response = await env.fetch(`/web/uploads/p/${env.project}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRF-Token": csrfToken(env) },
    body: form,
  });
  if (!response || response.status !== 201) return null;
  const body = await response.json();
  return body && typeof body.upload_id === "string" ? body.upload_id : null;
}

async function sha256(env, blob) {
  const digest = await env.crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

function validMessage(message) {
  return (
    message &&
    typeof message.fragment === "string" &&
    message.viewpoint !== null &&
    typeof message.viewpoint === "object"
  );
}

// `makeHandOver(env)` returns `handOver(message)`; the same function carries `onConfigRequest`, the
// htmx listener that gives the armed hand-over to the next matching form request.
export function makeHandOver(env) {
  let pending = null;

  function arm(message, snapshotUploadId) {
    pending = {
      project: env.project,
      fragment: message.fragment,
      viewpoint: JSON.stringify(message.viewpoint),
      snapshot_upload_id: snapshotUploadId,
      expires: env.clock() + ARM_MS,
    };
  }

  async function create(message) {
    const buttons = Array.from(env.document.querySelectorAll(NEW_BUTTONS));
    if (buttons.length === 0) return { ok: false, text: RESULT_FAILED };
    const snapshotId = message.blob ? await uploadSnapshot(env, message.blob) : null;
    if (message.blob && snapshotId === null) return { ok: false, text: RESULT_FAILED };
    arm(message, snapshotId);
    if (buttons.length === 1) buttons[0].click();
    return { ok: true, text: RESULT_CREATED };
  }

  async function attach(message) {
    const button = env.document.getElementById(ATTACH_ID);
    const url = button ? button.getAttribute("data-attach-url") : null;
    if (typeof url !== "string" || url === "") return { ok: false, text: RESULT_FAILED };
    const snapshotId = message.blob ? await uploadSnapshot(env, message.blob) : null;
    if (message.blob && snapshotId === null) return { ok: false, text: RESULT_FAILED };
    const fields = { fragment: message.fragment, viewpoint: JSON.stringify(message.viewpoint) };
    if (snapshotId !== null) fields.snapshot_upload_id = snapshotId;
    const response = await env.fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "X-CSRF-Token": csrfToken(env),
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: new URLSearchParams(fields).toString(),
    });
    if (!response || !response.ok) return { ok: false, text: RESULT_FAILED };
    env.reload();
    return { ok: true, text: RESULT_ATTACHED };
  }

  async function handOver(message) {
    try {
      if (!validMessage(message)) return { ok: false, text: RESULT_FAILED };
      if (message.type === "create-from-selection") return await create(message);
      if (message.type === "attach-view") return await attach(message);
      return { ok: false, text: RESULT_FAILED };
    } catch (error) {
      return { ok: false, text: RESULT_FAILED };
    }
  }

  handOver.onConfigRequest = function onConfigRequest(event) {
    const detail = event && event.detail;
    if (!detail || !pending) return;
    if (env.clock() >= pending.expires) {
      pending = null;
      return;
    }
    const path = typeof detail.path === "string" ? detail.path : "";
    const match = path.match(FORM_PATH);
    if (!match || match[1] !== env.project) return;
    if (String(detail.verb || "").toLowerCase() !== "post") return;
    const parameters = detail.parameters;
    if (!parameters) return;
    parameters.fragment = pending.fragment;
    parameters.viewpoint = pending.viewpoint;
    if (pending.snapshot_upload_id) parameters.snapshot_upload_id = pending.snapshot_upload_id;
    pending = null;
  };

  return handOver;
}

// The press of "Attach a model view" (D23): open the pane when it is closed, then one fixed line.
function onAttachPress(env) {
  return function (event) {
    const target = event && event.target;
    const button =
      target && typeof target.closest === "function" ? target.closest(`#${ATTACH_ID}`) : null;
    if (!button) return;
    const rail = env.document.querySelector(RAIL_SELECTOR);
    if (rail && rail.getAttribute("aria-expanded") !== "true") rail.click();
    const status = env.document.getElementById(STATUS_ID);
    if (status) status.textContent = PRESS_TEXT;
  };
}

// Sets the bridge's hand-over and the two listeners: one htmx:configRequest, one click on the body.
export function install(handlers, env) {
  const handOver = makeHandOver(env);
  handlers.handOver = handOver;
  env.document.body.addEventListener("htmx:configRequest", handOver.onConfigRequest);
  env.document.body.addEventListener("click", onAttachPress(env));
}

function browserEnv(project) {
  return {
    document,
    fetch: (...args) => globalThis.fetch(...args),
    crypto: globalThis.crypto,
    FormData: globalThis.FormData,
    clock: () => Date.now(),
    reload: () => location.reload(),
    project,
  };
}

if (typeof document !== "undefined" && typeof location !== "undefined") {
  const match = location.pathname.match(PROJECT_PATH);
  if (match) {
    import("/web/static/viewerbridge.js").then((m) => install(m.handlers, browserEnv(match[1])));
  }
}
