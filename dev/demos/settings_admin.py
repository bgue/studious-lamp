"""Demo setup: give a dev-token person an admin account, so the demo may write company settings.

Since P2-TOOLS-SW1 (owner ruling D5) the company and project settings layers are written by a
platform admin only, and the right is read from the ledger's account, never from a dev token. Run
``uv run python dev/demos/settings_admin.py DB NAME...`` (names as ``alice`` or ``user:alice``).
Idempotent. DB is a SQLite path or a postgresql:// URL. Dev ledgers only.
"""

from __future__ import annotations

import sys

from tl_adapters.db import as_target, make_uow_factory
from tl_core.auth import accounts, queries


def make_admins(db: str, names: list[str]) -> None:
    factory = make_uow_factory(as_target(db))
    with factory() as uow:
        for name in (n.removeprefix("user:") for n in names):
            if queries.find_account(uow.conn(), username=name) is None:
                accounts.create_account(
                    uow, username=name, display_name=name, kind="person", roles=["admin"],
                    password=None, by="svc:demo",
                )  # fmt: skip


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("usage: settings_admin.py DB NAME...")
    make_admins(sys.argv[1], sys.argv[2:])
