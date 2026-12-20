"""The testkit door to ``receive`` (P2-FIELD-T12a): dev only, the one caller of ``receive``
outside core.

A demo driver texts the fakes through these four functions and reads the answer back, without
importing ``tl_core.channels.inbound`` itself (the fence, ``test_channels_inbound_fence.py``, allows
``packages/tl-testkit/`` and nothing else). Every function is a call to merged code and adds no
behaviour of its own. ``receive_env`` takes the notice environment the caller built (clock and
sleep) and hands it on as the ``notice`` field of ``ReceiveEnv``, which types it.
"""

from __future__ import annotations

from typing import Any

from tl_api.commands import TableCommandRunner
from tl_core.channels.inbound import Received, ReceiveEnv, receive
from tl_core.channels.stopwork import handle_confirm, handle_decline, handle_halt
from tl_core.channels.types import Address, ChannelRequest
from tl_core.webhooks.base import UowFactory
from tl_mod_channel.optout import apply_opt_in, apply_opt_out

from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms

__all__ = ["deliver", "message_request", "press_request", "receive_env"]


def receive_env(open_uow: UowFactory, notice: Any, *, stopwork: bool = True) -> ReceiveEnv:
    """The environment of ``receive``; the three stop-work handlers are set when ``stopwork``."""
    return ReceiveEnv(
        open_uow=open_uow,
        notice=notice,
        runner=TableCommandRunner(),
        opt_out=apply_opt_out,
        opt_in=apply_opt_in,
        halt=handle_halt if stopwork else None,
        confirm=handle_confirm if stopwork else None,
        decline=handle_decline if stopwork else None,
    )


def deliver(env: ReceiveEnv, adapter_name: str, request: ChannelRequest) -> Received:
    """Hand one request of ``adapter_name`` to ``receive`` and return its answer."""
    return receive(env, adapter_name, request)


def message_request(
    fake: FakeSms | FakeChat, sender: str, text: str, *, provider_message_id: str | None = None
) -> ChannelRequest:
    """A text message from ``sender``; the address kind comes from the fake."""
    kind = "phone_e164" if isinstance(fake, FakeSms) else "chat_user_id"
    address = Address(kind=kind, value=sender)  # type: ignore[arg-type]
    return fake.request_for_message(address, text, provider_message_id=provider_message_id)


def press_request(fake: FakeChat, sender: str, ref: str, action_id: str) -> ChannelRequest:
    """A button press by ``sender`` on the message ``ref``."""
    return fake.request_for_press(Address(kind="chat_user_id", value=sender), ref, action_id)
