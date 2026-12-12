"""A stored Models record on the restricted document, for the generic confidentiality walks.

The walks (``tl_testkit.api.walk`` and the MCP walk) hold one model on the walk's restricted
document, so that the Models routes and tools are walked against a hidden record. The model is
hidden with its document (``SUBJECT_LINKS``). Seeding is not access-checked, as ``World.document``
is not: the walk's readers are what is under test, not the seed.
"""

from __future__ import annotations

from pathlib import Path

from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_models.commands import RegisterModel
from tl_mod_models.handlers import handle_register_model

MODEL_TOKEN = "MODELWALKTOKEN"
FIXTURES = Path(__file__).resolve().parents[5] / "schema" / "fixtures"


def seed_restricted_model(db: DbTarget, document_id: str, scope: str = "project:P123") -> str:
    """A stored model on ``document_id`` (a restricted document); returns the model id."""
    with (
        use_provider(DirectorySchemaProvider(FIXTURES)),
        cf.system_view(),
        open_uow(db) as uow,
    ):
        made = handle_register_model(
            uow,
            RegisterModel(
                actor="user:ctl",
                source="test",
                scope=scope,
                title=f"{MODEL_TOKEN} stored",
                storage="stored",
                document_id=document_id,
            ),
        )
    return str(made.stream_id)
