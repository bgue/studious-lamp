"""Generate tests/pins/manifest.json from the schema and the workspace (`just gen`, `--check`).

The manifest is committed and never typed by hand. A test reads it through `tests.pins.pin(name)`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MANIFEST = REPO / "tests" / "pins" / "manifest.json"


def _workspace_members() -> int:
    script = REPO / "dev" / "release" / "check_wheels.py"
    spec = importlib.util.spec_from_file_location("check_wheels", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_wheels"] = module
    spec.loader.exec_module(module)
    return len(module.workspace_members(REPO))


def live_counts() -> dict[str, int]:
    # read from the YAML, not the registry: the tests compare the registry with this count
    from tl_testkit import schema_facts

    return {
        "settings_keys": len(schema_facts.setting_keys()),
        "workspace_members": _workspace_members(),
    }


def render() -> str:
    return json.dumps(live_counts(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        if not MANIFEST.is_file() or MANIFEST.read_text(encoding="utf-8") != text:
            print("tests/pins/manifest.json is stale: run `just gen`", file=sys.stderr)
            return 1
        return 0
    MANIFEST.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
