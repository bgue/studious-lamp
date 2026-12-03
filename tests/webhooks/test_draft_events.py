"""D44: a submission's draft events are recorded but never delivered, to anyone."""

from __future__ import annotations

import json
from typing import Any

import pytest
from tl_core.webhooks.subscriptions import CreateWebhookSubscription, create_subscription
from tl_testkit.webhooks.scenario import payload_of
from tl_testkit.webhooks.world import World

OWNERS = {"alice": "user:alice", "bob": "user:bob", "ci": "agent:ci"}
SID = "01J9Z6Q4W3X2Y1V0T9S8R7Q6M1"


def _delivered_types(
    world: World, kinds: tuple[str, ...], *, replay: bool = False
) -> dict[str, list[str]]:
    subs: list[str] = []
    for name, owner in OWNERS.items():
        with world.factory() as uow:
            made = create_subscription(
                uow,
                CreateWebhookSubscription(
                    actor="user:alice",
                    source="test",
                    scope="project:P1",
                    name=name,
                    target_url=f"https://{name}.test/in",
                    payload_mode="full",
                    owner=owner,
                ),
                clock=world.clock,
            )
            subs.append(made.subscription_id)
    world.append(
        "Record.Created",
        {
            "record_type": "forms.Submission",
            "key": "S-1",
            "title": "s",
            "description": None,
            "psets": {},
        },
        stream_id=SID,
        stream_type="forms.Submission",
    )
    for kind in kinds:
        world.append(
            kind, payload_of(kind, record_id=SID), stream_id=SID, stream_type="forms.Submission"
        )
    # a draft that was submitted is readable by everyone, so only D44 keeps its events back
    world.append(
        "Submission.Submitted",
        payload_of("Submission.Submitted", record_id=SID),
        stream_id=SID,
        stream_type="forms.Submission",
    )
    dispatcher = world.dispatcher()
    dispatcher.run_until_idle()
    if replay:
        for sub_id in subs:
            dispatcher.replay(sub_id, 1, 1000)
    engine = world.engine()
    for _ in range(50):
        if engine.run_cycle(limit=50).claimed == 0:
            break
    out: dict[str, list[str]] = {name: [] for name in OWNERS}
    for sent in world.transport.sent:
        body: dict[str, Any] = json.loads(sent.body)
        if "Submission." in body["type"]:  # a subscription's own Created is also delivered
            out[sent.target.host.split(".")[0]].append(body["type"])
    return out


SUBMITTED = "tl.core.Submission.Submitted.v1"


@pytest.mark.parametrize("replay", [False, True])
@pytest.mark.parametrize("last", ["Submission.DraftSaved", "Submission.DraftDiscarded"])
def test_a_draft_event_is_delivered_to_nobody(world: World, last: str, replay: bool) -> None:
    got = _delivered_types(world, ("Submission.DraftSaved", last), replay=replay)
    sent = [SUBMITTED, SUBMITTED] if replay else [SUBMITTED]  # a replay re-sends Submitted
    assert got == {"alice": sent, "bob": sent, "ci": sent}
    drafts = world.query(
        "SELECT COUNT(*) AS n FROM wh_delivery d JOIN events e ON e.event_id = d.event_id "
        "WHERE e.event_type LIKE 'Submission.Draft%'"
    )
    assert drafts[0]["n"] == 0
