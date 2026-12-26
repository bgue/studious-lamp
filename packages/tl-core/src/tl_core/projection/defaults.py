"""The projectors every ledger gets by default."""

from __future__ import annotations

import threading
from collections.abc import Sequence

from tl_core.auth.projector import AccountProjector, AuthStateTables
from tl_core.constraints.projector import ConstraintProjector
from tl_core.files.pending import PendingUploadTables
from tl_core.integration.projectors import IntegrationStateTables, integration_projectors
from tl_core.jobs.state import JobQueueTables
from tl_core.modules import ModuleSpec, load_modules, module_projectors
from tl_core.projection.agent_stop import AgentStopProjector
from tl_core.projection.extypes import (
    BodyQuarantineTable,
    RecordBodyProjector,
    TypeRegistrationProjector,
)
from tl_core.projection.feed import FeedProjector
from tl_core.projection.files import FileProjector
from tl_core.projection.links import LinkProjector
from tl_core.projection.numbering import NumberingProjector
from tl_core.projection.proposals import ProposalProjector
from tl_core.projection.pset import PsetProjector
from tl_core.projection.record import RecordProjector
from tl_core.projection.registry import InMemoryRegistry
from tl_core.projection.settings import SettingProjector
from tl_core.projection.subject import RecordSubjectProjector
from tl_core.projection.types import Projector
from tl_core.projection.workflow import WorkflowProjector
from tl_core.services.idempotency import IdempotencyTables
from tl_core.telemetry import TelemetryStateTables
from tl_core.threads.projector import ThreadProjector
from tl_core.webhooks.outbox import OutboxProjector
from tl_core.webhooks.state import WebhookStateTables
from tl_core.webhooks.subscription_projector import WebhookSubscriptionProjector


def _build(specs: Sequence[ModuleSpec]) -> list[Projector]:
    """New instances of the built-in projectors and those of ``specs``, in registration order."""
    registry = InMemoryRegistry()
    registry.register(RecordProjector())
    registry.register(PsetProjector())  # after RecordProjector: it updates the rows that creates
    registry.register(LinkProjector())  # after RecordProjector: counts read the record's scope
    registry.register(NumberingProjector())
    registry.register(WorkflowProjector())  # after RecordProjector: it updates that row
    registry.register(FileProjector())  # independent of the record row: files carry their scope
    registry.register(
        WebhookSubscriptionProjector()
    )  # independent: subscriptions are their own streams
    registry.register(WebhookStateTables())  # operational tables; never reset by a rebuild
    registry.register(AccountProjector())  # independent: accounts are their own streams
    registry.register(AgentStopProjector())  # after AccountProjector: it bumps the account version
    registry.register(AuthStateTables())  # operational tables; never reset by a rebuild
    registry.register(TelemetryStateTables())  # telemetry_need; never reset by a rebuild
    registry.register(ProposalProjector())  # independent: proposals are their own streams
    registry.register(
        TypeRegistrationProjector()
    )  # independent: registrations are their own streams
    registry.register(RecordBodyProjector())  # after RecordProjector: it reads the record's type
    registry.register(BodyQuarantineTable())  # operational; never reset by a rebuild
    registry.register(SettingProjector())  # independent: settings are their own streams
    registry.register(FeedProjector())  # sees every event; reads only its own tables
    registry.register(ThreadProjector())  # P1-I7 WS-B: threads are their own streams
    registry.register(JobQueueTables())  # operational table; never reset by a rebuild
    registry.register(IdempotencyTables())  # operational table (P2-X1); never reset by a rebuild
    registry.register(PendingUploadTables())  # operational table (P2-VP2-S6); never reset
    # P1-I7 WS-A: the integration records are streams of their own, independent of the rows above.
    for projector in integration_projectors():
        registry.register(projector)
    registry.register(IntegrationStateTables())  # operational tables; never reset by a rebuild
    registry.register(ConstraintProjector())  # ADR-0024: core constraints, after RecordProjector
    # Module projectors (ADR-0010) read and update the rows of the projectors above, so they come
    # after them; the outbox stays last.
    for projector in module_projectors(specs):
        registry.register(projector)
    registry.register(RecordSubjectProjector(specs))  # copies the columns those wrote
    # Last, on purpose: it reads the rows the projectors above wrote for the same event.
    registry.register(OutboxProjector())
    return registry.all()


_MAX_SETS = 4
_lock = threading.Lock()
# The specs are held, so matching them by identity is safe: a held object's id is not reused.
_sets: list[tuple[tuple[ModuleSpec, ...], list[Projector]]] = []


def default_registry() -> InMemoryRegistry:
    """A fresh registry over shared projectors. Later tickets register theirs in ``_build``.

    The instances are built once per tuple of loaded modules and used by every unit of work and
    thread, so a projector keeps no state after ``__init__`` beyond a cache that depends only on
    its own declaration (``packages/tl-core/tests/test_projector_state.py``). Registering in the
    returned registry changes that registry only.
    """
    return InMemoryRegistry(_shared(load_modules()))


def _shared(specs: tuple[ModuleSpec, ...]) -> list[Projector]:
    """The instances of ``specs``: those built before for these very objects, or new ones."""
    with _lock:
        for i, (held, projectors) in enumerate(_sets):
            if len(held) == len(specs) and all(a is b for a, b in zip(held, specs, strict=True)):
                _sets.append(_sets.pop(i))  # the least recently used is dropped first
                return projectors
        made = _build(specs)
        _sets.append((specs, made))
        del _sets[:-_MAX_SETS]
        return made
