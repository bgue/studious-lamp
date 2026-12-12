"""Check one open packet of P2-MOD2 (the ``viewer/open`` answer): ``p2_mod2_packet.py FILE``.

The packet must validate against the ``body_open`` shape of bridge-messages.schema.json (the way
``p2_vp2_demo.py kit`` checks its samples). Every signed source starts with the public address
``https://tl.demo.example/viewer-bytes/``; ``ttl_seconds`` is 60 to 900 (required when a source is
signed); ``capabilities`` is ``["navigate"]``. Prints one line; exits 1 with the reason on stderr.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "docs/reference/viewer-contract/bridge-messages.schema.json"
PREFIX = "https://tl.demo.example/viewer-bytes/"


def fail(what: str) -> None:
    print(f"packet check not met: {what}", file=sys.stderr)
    raise SystemExit(1)


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        fail("usage: p2_mod2_packet.py FILE")
    packet = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(
        {"$ref": "#/$defs/body_open", "$defs": schema["$defs"]}
    )
    errors = sorted(validator.iter_errors(packet), key=str)
    if errors:
        fail(errors[0].message)
    signed = [s["url"] for s in packet["sources"] if s["mode"] == "signed"]
    if any(not url.startswith(PREFIX) for url in signed):
        fail(f"a signed source does not start with {PREFIX}")
    ttl = packet.get("ttl_seconds")
    if (signed or ttl is not None) and not (ttl is not None and 60 <= ttl <= 900):
        fail(f"ttl_seconds is {ttl}, not 60 to 900")
    if packet["capabilities"] != ["navigate"]:
        fail(f'capabilities are {packet["capabilities"]}, not ["navigate"]')
    external = len(packet["sources"]) - len(signed)
    print(
        f"packet ok: {len(signed)} signed and {external} external sources, "
        f'ttl_seconds {ttl}, capabilities ["navigate"], validates body_open'
    )


if __name__ == "__main__":
    main(sys.argv)
