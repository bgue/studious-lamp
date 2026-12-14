"""models section: two stored Models records and three punch items with an ``xref`` (P2-MOD2-T11a),
and two scopes on the public model (P2-MOD3-T7a).

The demo of the P2-MOD2 viewer reads these. Two documents (general arrangements, ``DOC_PUBLIC``
and ``DOC_HIDDEN``), each with one issued revision A, and one stored model on each. Two punch items
point at the models through the ``xref`` pset, the third names no place. ``DOC_HIDDEN`` is
restricted last, after the punch item was pointed at its model: a hit that the writer's users may
not read, and a controller may. The public model gets two scopes: ``SCOPE_LINKED`` links the first
``awp.IWP`` by key (the constraints section creates the IWPs; without them it has no link) and
``SCOPE_PLAIN`` links nothing. The hidden model gets no scope. Draws no random numbers; the
constants below are copied by the demo driver.
"""

from __future__ import annotations

import random
from datetime import timedelta

from tl_core import confidentiality as cf
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_mod_documents.handlers.documents import (
    RegisterDocument,
    SetDocumentConfidentiality,
    handle_register_document,
    handle_set_document_confidentiality,
)
from tl_mod_models.commands import AddScope, RegisterModel
from tl_mod_models.handlers import handle_add_scope, handle_register_model
from tl_mod_quality.commands import RaisePunchItem
from tl_mod_quality.handlers.punch import handle_raise_punch_item

from dev.seed.demo_project.documents import CONTROLLER, DESIGNER, ENGINEER, anchor_revision
from dev.seed.demo_project.registry import register
from dev.seed.demo_project.world import START, World

DOC_PUBLIC = "P200-300-GA-0901"
DOC_HIDDEN = "P200-300-GA-0902"
DOC_PUBLIC_TITLE = "Tank farm unit model"
DOC_HIDDEN_TITLE = "Crude transfer model"
MODEL_PUBLIC = "MDL-0001 Tank farm unit model"
MODEL_HIDDEN = "MDL-0002 Crude transfer model"
SUBJECT_PUBLIC = "MDL demo: valve on the unit model"
SUBJECT_HIDDEN = "MDL demo: line on the crude transfer model"
SUBJECT_NONE = "MDL demo: no place recorded"
LABEL_PUBLIC = "Valve V-1027 on the unit model"
LABEL_HIDDEN = "Line L-301 on the crude transfer model"
RESTRICT_REASON = "Crude transfer model: restricted to the project team"
SCOPE_LINKED = "Pump house, level 1"
SCOPE_PLAIN = "Pump house, level 2"


def build(world: World, rng: random.Random) -> None:
    """Documents and models, then the punch items, then the restriction of the hidden document."""
    del rng  # this section draws no random numbers
    day = START + timedelta(days=20)
    with world.on(day):
        public = world.run(
            handle_register_document,
            RegisterDocument,
            by=ENGINEER,
            number=DOC_PUBLIC,
            title=DOC_PUBLIC_TITLE,
            doc_type="GA",
            discipline="CIV",
            originator=DESIGNER,
            revision_scheme="alpha",
        )
        hidden = world.run(
            handle_register_document,
            RegisterDocument,
            by=ENGINEER,
            number=DOC_HIDDEN,
            title=DOC_HIDDEN_TITLE,
            doc_type="GA",
            discipline="CIV",
            originator=DESIGNER,
            revision_scheme="alpha",
        )
    public_id = str(public.stream_id)
    hidden_id = str(hidden.stream_id)
    anchor_revision(world, day, public_id, DOC_PUBLIC, DOC_PUBLIC_TITLE, "A", 1, None)
    anchor_revision(world, day, hidden_id, DOC_HIDDEN, DOC_HIDDEN_TITLE, "A", 1, None)

    with world.on(day), cf.system_view():
        model_public = world.run(
            handle_register_model,
            RegisterModel,
            by=ENGINEER,
            storage="stored",
            title=MODEL_PUBLIC,
            document_id=public_id,
        )
        model_hidden = world.run(
            handle_register_model,
            RegisterModel,
            by=ENGINEER,
            storage="stored",
            title=MODEL_HIDDEN,
            document_id=hidden_id,
        )
    public_model_id = str(model_public.stream_id)
    hidden_model_id = str(model_hidden.stream_id)

    # the scopes of the public model: SCOPE_LINKED links the first IWP by key (none without awp)
    iwps = world.rows(
        "SELECT r.id AS id, r.key AS key FROM cur_core_record r "
        "WHERE r.type = 'awp.IWP' ORDER BY r.key"
    )
    with world.on(day), cf.system_view():
        if iwps:
            world.run(
                handle_add_scope,
                AddScope,
                by=ENGINEER,
                storage="stored",
                document_id=public_id,
                model_id=public_model_id,
                title=SCOPE_LINKED,
                link_id=str(iwps[0]["id"]),
            )
        world.run(
            handle_add_scope,
            AddScope,
            by=ENGINEER,
            storage="stored",
            document_id=public_id,
            model_id=public_model_id,
            title=SCOPE_PLAIN,
        )

    with world.on(day):
        punch_public = world.run(
            handle_raise_punch_item,
            RaisePunchItem,
            by=ENGINEER,
            subject=SUBJECT_PUBLIC,
            category="B",
        )
        punch_hidden = world.run(
            handle_raise_punch_item,
            RaisePunchItem,
            by=ENGINEER,
            subject=SUBJECT_HIDDEN,
            category="B",
        )
        world.run(
            handle_raise_punch_item,
            RaisePunchItem,
            by=ENGINEER,
            subject=SUBJECT_NONE,
            category="B",
        )
    for punch, model_id, label in (
        (punch_public, public_model_id, LABEL_PUBLIC),
        (punch_hidden, hidden_model_id, LABEL_HIDDEN),
    ):
        punch_id = str(punch.stream_id)
        world.run(
            handle_set_pset_values,
            SetPsetValues,
            by=ENGINEER,
            stream_id=punch_id,
            expected_version=world.version(punch_id),
            pset="xref",
            layer="standard",
            values={"kind": "model", "document_id": model_id, "location_text": label},
        )

    # restricted last: the punch item already points at the model, which is hidden with it
    with world.on(day):
        world.run(
            handle_set_document_confidentiality,
            SetDocumentConfidentiality,
            by=CONTROLLER,
            stream_id=hidden_id,
            confidentiality="restricted",
            reason=RESTRICT_REASON,
        )


register("models", build, needs=("models.Model", "quality.PunchItem", "documents.Document"))
