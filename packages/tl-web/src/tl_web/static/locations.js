// The "View in model" buttons of the record page's Locations tab (P2-MOD2-T06b). A press hands the
// button's fragment to the open viewer pane through the bridge; the answer is one fixed line of text.
// One click listener on the document (delegation); the markup is never built from the page or from
// a message, and nothing is stored.

const SHOWN = "Shown in the viewer.";
const NOT_SHOWN = "Open the model (Show the model) first, then try again.";
const SELECTOR = "button[data-open-fragment]";

export function bind(doc, open) {
  doc.addEventListener("click", async (event) => {
    const target = event.target;
    const button = target && typeof target.closest === "function" ? target.closest(SELECTOR) : null;
    if (!button) return;
    const fragment = button.getAttribute("data-fragment");
    let shown = false;
    try {
      shown = (await open(fragment)) === true;
    } catch (error) {
      shown = false;
    }
    const status = doc.getElementById("loc-status");
    if (status) status.textContent = shown ? SHOWN : NOT_SHOWN;
  });
}

if (typeof document !== "undefined" && document.getElementById) {
  import("/web/static/viewerbridge.js").then((m) => bind(document, m.openFragment));
}
