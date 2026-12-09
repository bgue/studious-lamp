// The two browser storage keys of the viewer pane (P2-VP2-T07c; ADR-0033 decision 10). They hold
// no id, fragment, token or project, are never sent to the server, and sign-out removes them (tl.js).
// `open` only marks the rail (data-was-open); it never opens the pane: nothing here requests,
// clicks the rail or adds a node to the slot (owner default D38). viewerbridge.js is not edited.
// A blocked or failing storage is "absent" everywhere.

export const KEYS = { open: "tl.viewer.open", width: "tl.viewer.width" };
const DEFAULT_WIDTH = 40;
const MIN_WIDTH = 24;
const MAX_WIDTH = 48;
const STEP = 4;

const validWidth = (n) => n >= MIN_WIDTH && n <= MAX_WIDTH && (n - MIN_WIDTH) % STEP === 0;

// Absent, bad or unknown values read as the default (closed, 40 rem).
export function readPrefs(storage) {
  const prefs = { open: false, width: DEFAULT_WIDTH };
  try {
    const open = storage.getItem(KEYS.open);
    if (open === "1") prefs.open = true;
  } catch {
    // blocked storage: absent
  }
  try {
    const raw = storage.getItem(KEYS.width);
    const n = raw !== null && /^[0-9]+$/.test(raw) ? Number(raw) : NaN;
    if (validWidth(n)) prefs.width = n;
  } catch {
    // blocked storage: absent
  }
  return prefs;
}

// Writes only the fields given, and only values the reader accepts.
export function writePrefs(storage, prefs) {
  if (typeof prefs.open === "boolean") {
    try {
      storage.setItem(KEYS.open, prefs.open ? "1" : "0");
    } catch {
      // blocked storage: nothing is kept
    }
  }
  if (Number.isInteger(prefs.width) && validWidth(prefs.width)) {
    try {
      storage.setItem(KEYS.width, String(prefs.width));
    } catch {
      // blocked storage: nothing is kept
    }
  }
}

// Removes the two keys and nothing else.
export function clearPrefs(storage) {
  for (const key of [KEYS.open, KEYS.width]) {
    try {
      storage.removeItem(key);
    } catch {
      // blocked storage: nothing to clear
    }
  }
}

// One step narrower (dir -1) or wider (dir +1), clamped to 24..48 rem in steps of 4.
export function stepWidth(width, dir) {
  const next = width + (dir < 0 ? -STEP : STEP);
  return Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, next));
}

// The pane's start-up on the page: the stored width goes on the aside as a custom property, the
// stored open flag marks the rail, a change of the rail's aria-expanded is stored, and the two menu
// buttons step the width. Returns null when the pane is not on the page.
export function startPrefs(env) {
  const { document: doc, storage } = env;
  const aside = doc.getElementById("tl-viewer");
  const rail = doc.getElementById("tl-viewer-rail");
  if (!aside || !rail) return null;
  const prefs = readPrefs(storage);
  let width = prefs.width;
  aside.style.setProperty("--tl-viewer-width", `${width}rem`);
  if (prefs.open) aside.setAttribute("data-was-open", "1");

  if (typeof globalThis.MutationObserver === "function") {
    const observer = new globalThis.MutationObserver(() => {
      writePrefs(storage, { open: rail.getAttribute("aria-expanded") === "true" });
    });
    observer.observe(rail, { attributes: true, attributeFilter: ["aria-expanded"] });
  }

  const resize = (dir) => {
    width = stepWidth(width, dir);
    aside.style.setProperty("--tl-viewer-width", `${width}rem`);
    writePrefs(storage, { width });
  };
  const narrower = doc.getElementById("tl-viewer-narrower");
  const wider = doc.getElementById("tl-viewer-wider");
  if (narrower) narrower.addEventListener("click", () => resize(-1));
  if (wider) wider.addEventListener("click", () => resize(1));
  return { width: () => width };
}

// The page calls this on load, as viewerbridge.js does. Storage access can throw (blocked), so it
// is read inside the try.
if (typeof document !== "undefined" && typeof window !== "undefined" && document.getElementById) {
  let storage = null;
  try {
    storage = window.localStorage;
  } catch {
    storage = null;
  }
  startPrefs({ document, storage });
}
