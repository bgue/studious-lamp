"""People by name on a screen (P2-UX1-U1a): the labels a screen passes to its text builders.

A screen that shows a person mixes in :class:`PeopleLabelled` and passes ``self.people_labels`` to
every builder that names an actor. The labels are the client's kept ``Labels`` (``load_labels``,
20 s, one client per signed-in person), so a screen opened after another reads no more. A screen
whose rows load off the UI thread calls ``warm_people`` first, so the read is not on the UI thread.
"""

from __future__ import annotations

from typing import ClassVar

from tl_tui.client import ClientInterface
from tl_tui.display import Labels
from tl_tui.labels_load import load_labels


class PeopleLabelled:
    """Mixin: ``people_labels`` for a screen with ``client`` and a ``scope`` or ``project``."""

    client: ClientInterface
    #: Record types whose code lists the screen also needs (``("awp.IWP",)``); none by default.
    LABEL_TYPES: ClassVar[tuple[str, ...]] = ()

    def _people_scope(self) -> str:
        scope = getattr(self, "scope", None)
        if isinstance(scope, str) and scope:
            return scope
        project = getattr(self, "project", None)
        return f"project:{project}" if project else "company"

    @property
    def people_labels(self) -> Labels:
        return load_labels(self.client, self._people_scope(), self.LABEL_TYPES)

    def warm_people(self) -> None:
        """Read the labels now (call from a worker); a refused or failed read leaves them bare."""
        _ = self.people_labels
