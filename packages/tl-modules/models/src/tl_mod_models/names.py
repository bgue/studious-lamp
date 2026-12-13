"""Names the Models module shares: record types, tables, event types, access words."""

from __future__ import annotations

from typing import Final

MODEL: Final = "models.Model"
REVISION: Final = "models.ModelRevision"
SCOPE: Final = "models.Scope"
VIEWPOINT: Final = "models.Viewpoint"
RECORD_TYPES: Final = frozenset({MODEL, REVISION, SCOPE, VIEWPOINT})

DOCUMENT: Final = "documents.Document"
DOCUMENT_REVISION: Final = "documents.Revision"

MODEL_TABLE: Final = "cur_models_model"
REVISION_TABLE: Final = "cur_models_model_revision"
SCOPE_TABLE: Final = "cur_models_scope"
VIEWPOINT_TABLE: Final = "cur_models_viewpoint"
TABLES: Final = {
    MODEL: MODEL_TABLE,
    REVISION: REVISION_TABLE,
    SCOPE: SCOPE_TABLE,
    VIEWPOINT: VIEWPOINT_TABLE,
}

MODEL_REGISTERED: Final = "Model.Registered"
MODEL_RETIRED: Final = "Model.Retired"
REVISION_ADDED: Final = "ModelRevision.Added"
SCOPE_ADDED: Final = "Scope.Added"
SCOPE_RETIRED: Final = "Scope.Retired"
VIEWPOINT_RECORDED: Final = "Viewpoint.Recorded"

STORED: Final = "stored"
EXTERNAL: Final = "external"
ACTIVE: Final = "active"
RETIRED: Final = "retired"
FEED_NONE: Final = "none"

#: Access words (``schema/settings/access-words.yaml``). ``models.view`` is an agent action
#: (a read, decided by the word and the viewer filter); no write word is.
VIEW: Final = "models.view"
REGISTER: Final = "models.register"
RETIRE: Final = "models.retire"
#: The wrapper word of ``CreateFromFragment`` and ``AttachView`` (P2-MOD3 S1; level ``user``, no
#: agent word: an agent proposes and the accepting person runs the command).
ANNOTATE: Final = "models.annotate"

MAX_TITLE: Final = 120
