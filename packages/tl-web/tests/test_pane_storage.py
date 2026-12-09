"""The two browser storage keys of the viewer pane (P2-VP2-T07c; ADR-0033 decision 10).

The keys live in the browser only: the names are the same in ``viewerprefs.js`` and ``tl.js``,
sign-out clears them, the page carries the menu buttons and the module only with the pane on, and
no server answer names a key. The helpers come from ``test_pane.py`` (loaded by path, as in
``test_pane_menu.py``).
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)
PAGE, PROJECT, OFF_REASONS = _h.PAGE, _h.PROJECT, _h.OFF_REASONS
configure, signed_in = _h.configure, _h.signed_in

STATIC = Path(__file__).resolve().parents[1] / "src" / "tl_web" / "static"
PREFS = STATIC / "viewerprefs.js"
TLJS = STATIC / "tl.js"
PREFS_TAG = '<script type="module" src="/web/static/viewerprefs.js"></script>'
ASIDE = 'id="tl-viewer"'
NARROW = 'id="tl-viewer-narrower"'
WIDE = 'id="tl-viewer-wider"'
KEY_NAMES = ("tl.viewer.open", "tl.viewer.width")


def test_the_two_key_names_are_the_same_in_viewerprefs_and_tl_js() -> None:
    prefs_keys = set(re.findall(r'"(tl\.viewer\.(?:open|width))"', PREFS.read_text()))
    tl_keys = set(re.findall(r'"(tl\.viewer\.(?:open|width))"', TLJS.read_text()))
    assert prefs_keys == tl_keys == set(KEY_NAMES)


def test_the_module_names_the_keys_once_each_in_its_key_table() -> None:
    table = re.search(r"export const KEYS = \{([^}]*)\}", PREFS.read_text())
    assert table is not None
    assert re.findall(r'"(tl\.viewer\.(?:open|width))"', table.group(1)) == list(KEY_NAMES)


def run_node(script: str, *args: str) -> dict[str, Any]:
    node = shutil.which("node")
    assert node is not None, "node is required to run the JS tests (just test-js)"
    done = subprocess.run(
        [node, "-e", script, *args],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]
    return dict(json.loads(done.stdout.strip().splitlines()[-1]))


# A fake browser for tl.js: it loads with the document, window and element classes it names at
# top level, then a submit of a form is dispatched to the handler tl.js registered.
SIGN_OUT_SCRIPT = r"""
const [tlPath, mode] = process.argv.slice(1);
const handlers = {};
const body = { addEventListener() {} };
const store = new Map([["tl.viewer.open", "1"], ["tl.viewer.width", "32"], ["other.key", "keep"]]);
const storage = mode === "blocked"
  ? { removeItem() { throw new Error("blocked"); } }
  : { removeItem: (k) => store.delete(k) };
globalThis.document = {
  addEventListener: (type, fn) => (handlers[type] ||= []).push(fn),
  body,
  querySelector: () => null,
  querySelectorAll: () => [],
};
globalThis.window = {
  localStorage: storage,
  location: { href: "https://tl.example/web/p/P123/rfis" },
  history: { length: 1 },
};
class HTMLElement {}
class HTMLFormElement extends HTMLElement {}
class HTMLInputElement extends HTMLElement {}
class HTMLMetaElement extends HTMLElement {}
Object.assign(globalThis, { HTMLElement, HTMLFormElement, HTMLInputElement, HTMLMetaElement });
const form = (action) => {
  const el = Object.create(HTMLFormElement.prototype);
  el.getAttribute = (n) => (n === "action" ? action : null);
  return el;
};
import(tlPath).then(() => {
  const submit = (action) => {
    let threw = false;
    try {
      for (const fn of handlers.submit || []) fn({ target: form(action) });
    } catch {
      threw = true;
    }
    return threw;
  };
  const before = [...store.keys()].sort();
  const preferences = submit("/web/me/preferences");
  const afterOther = [...store.keys()].sort();
  const threw = submit("/web/sign-out");
  console.log(JSON.stringify({
    before,
    afterOther,
    after: [...store.keys()].sort(),
    threw,
    otherThrew: preferences,
  }));
});
"""


def test_tl_js_clears_both_keys_on_a_sign_out_form_and_only_that() -> None:
    got = run_node(SIGN_OUT_SCRIPT, TLJS.as_uri(), "ok")
    assert got["before"] == ["other.key", "tl.viewer.open", "tl.viewer.width"]
    assert got["afterOther"] == got["before"]  # a form to the preferences page clears nothing
    assert got["after"] == ["other.key"]  # sign-out clears the two keys and not the third
    assert got["threw"] is False and got["otherThrew"] is False


def test_tl_js_survives_a_blocked_storage_at_sign_out() -> None:
    got = run_node(SIGN_OUT_SCRIPT, TLJS.as_uri(), "blocked")
    assert got["threw"] is False


def test_tl_js_names_the_keys_inline_and_does_not_import_the_module() -> None:
    text = TLJS.read_text()
    assert "viewerprefs" not in text
    assert "/web/sign-out" in text
    for name in KEY_NAMES:
        assert f'"{name}"' in text


# --- the page ------------------------------------------------------------------------------------


def test_with_the_pane_on_the_page_has_the_aside_the_buttons_and_the_module(world: Any) -> None:
    html = signed_in(world, configure(world)).get(PAGE).text
    assert html.count(ASIDE) == 1
    assert html.count(NARROW) == 1 and html.count(WIDE) == 1
    assert html.count(PREFS_TAG) == 1
    assert ">Narrower</button>" in html and ">Wider</button>" in html
    assert html.index(ASIDE) < html.index(NARROW) < html.index(PREFS_TAG)


def test_with_the_pane_off_no_storage_control_or_module_is_in_the_page_bytes(world: Any) -> None:
    for reason, options in OFF_REASONS.items():
        html = signed_in(world, configure(world, **options)).get(PAGE).text
        for needle in (ASIDE, NARROW, WIDE, "viewerprefs", "tl-viewer-slot"):
            assert needle not in html, (reason, needle)


def test_no_storage_key_name_appears_in_a_page_or_a_pane_answer(world: Any) -> None:
    client = signed_in(world, configure(world))
    page = client.get(PAGE).text
    answer = client.get(f"/web/p/{PROJECT}/pane").text
    for name in KEY_NAMES:
        assert name not in page, name
        assert name not in answer, name
    assert "tl.viewer." not in page and "tl.viewer." not in answer
