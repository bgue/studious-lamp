# P2-FIELD-T04b: the Discord- and Revolt-shaped fixtures and their dialect parsers

Status: ready (r2 2026-12-19; dispatch after T04a merges)
Tier: haiku
Kind: ticket
Review: lite (fixtures from the table below and two pure mapping functions with a specified test)
Labels: tests, testkit
Depends on: T04a merged (`FakeChat`, the `DIALECTS` registry in `dialects.py`)
Branch: `p2/field-t04b-chat-fixtures`
Worktree: `/home/user/wt/field-t04b`

## Haiku-ability check (`01-tiers.md` section 6), run r2
1 reads: dialects.py, fake_chat.py (the parse hook), the inbound models, this ticket: yes. 2 the hook and registry are in the tree after T04a: yes. 3 the test is specified with the expected table: yes. 4 about 170 lines of code, 150 of test and 12 JSON files of 8 to 15 lines pasted from the table: item 4 is met by code files (3); the 12 files are data from a table and carry no logic (skill rule 2, "fixtures from tables"): yes. 5 no Sonnet-table row (a mapping of unverified sample payloads into bounded types, never a provider parser; the real adapter is a later piece): yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
Two sets of six JSON payloads, one Discord-shaped and one Revolt-shaped (message, button press, reaction, attachment, user leaves, rate-limit reply), and one parser per dialect registered in `DIALECTS`, so `FakeChat.parse_inbound` on `/fake-chat/discord` and `/fake-chat/revolt` yields contract types. This proves the frozen contract fits two different platform shapes before either is chosen (ADR-0035 d13). All twelve are written from public knowledge and are **unverified** (ADR-0039); a captured real payload replaces each when a real adapter is built.

## Interfaces (fixed here)
In `packages/tl-testkit/src/tl_testkit/channels/dialects.py` (T04a made it; keep `Parser` and `DIALECTS`):
```python
FIXTURE_KINDS = ("message", "press", "reaction", "attachment", "leave", "rate_limit")
def fixture_path(dialect: str, kind: str) -> Path        # .../channels/fixtures/<dialect>/<kind>.json
def load_fixture(dialect: str, kind: str) -> dict[str, Any]
def parse_discord(payload: dict[str, Any], received_at: datetime) -> InboundMessage | InboundInteraction | None
def parse_revolt(payload: dict[str, Any], received_at: datetime) -> InboundMessage | InboundInteraction | None
def rate_limit_seconds(dialect: str, payload: dict[str, Any]) -> int   # ceil, clamped to 1..3600
DIALECTS["discord"] = parse_discord; DIALECTS["revolt"] = parse_revolt
```
`received_at` is the fake's clock (the payloads carry no usable time). A parser returns `None`, never raises, for an unknown event type or a field the models refuse. Sender `Address(kind="chat_user_id", value=<id>)`. Each fixture is the payload dict exactly as parsed and also carries `"_unverified": "<one sentence: written from public knowledge, replace by a captured payload>"` (ignored by the parsers). No fixture holds a token, secret, URL with credentials or a phone number.
Ids (fixed; use these strings): Discord user `330000000000000001`, channel `220000000000000001`, message `110000000000000001`, message acted on `110000000000000009`, guild `550000000000000001`, custom emoji `440000000000000001`, attachment `660000000000000001`. Revolt (26 characters): prefix `01HQ` + 20 zeros + suffix: user `20`, channel `10`, message `01`, message acted on `09`, server `60`, emoji `50`, bot owner `30`, attachment `70`.

## Fixture and expected-result table (the test pins every row)
| Dialect, file | Payload | Parses to |
|---|---|---|
| discord `message` | `{"t":"MESSAGE_CREATE","d":{"id":<msg>,"channel_id":<chan>,"author":{"id":<user>,"bot":false},"content":"PI-311 handrail fixed","type":0}}` (no `guild_id`) | `InboundMessage`: id `<msg>`, text, sender `<user>`, direct, no room id, not bot, no attachments |
| discord `press` | `{"t":"INTERACTION_CREATE","d":{"id":<msg>,"type":3,"channel_id":<chan>,"user":{"id":<user>},"message":{"id":<acted on>},"data":{"custom_id":"halt-confirm","component_type":2}}}` | `InboundInteraction` button: action `halt-confirm`, `message_ref` `<acted on>`, id `<msg>` |
| discord `reaction` | `{"t":"MESSAGE_REACTION_ADD","d":{"user_id":<user>,"channel_id":<chan>,"message_id":<acted on>,"emoji":{"id":<emoji>,"name":"approve"}}}` | reaction: action `<emoji>`, `message_ref` `<acted on>`, id `r-<acted on>-<user>-<emoji>` |
| discord `attachment` | message as above plus `"attachments":[{"id":<att>,"filename":"photo.jpg","size":482113,"content_type":"image/jpeg","url":"https://files.fake-chat.invalid/attachments/<att>/photo.jpg"}]` | one attachment: kind `image`, ref = the url, size 482113, media type `image/jpeg` (a non-`image/` type is kind `file`) |
| discord `leave` | `{"t":"GUILD_MEMBER_REMOVE","d":{"guild_id":<guild>,"user":{"id":<user>}}}` | kind `left`: no action id, no message ref, room kind `room`, room id `<guild>`, id `left-<guild>-<user>` |
| discord `rate_limit` | `{"message":"You are being rate limited.","retry_after":1.5,"global":false}` | `rate_limit_seconds` is 2 |
| revolt `message` | `{"type":"Message","_id":<msg>,"channel":<chan>,"author":<user>,"content":"PI-311 handrail fixed","user":{"_id":<user>,"bot":null},"_channel_type":"DirectMessage"}` | as discord `message` |
| revolt `press` | `{"type":"MessageReact","id":<acted on>,"channel_id":<chan>,"user_id":<user>,"emoji_id":<emoji>,"_restricted":true}` (Revolt has no buttons; a reaction on a prompt that allows only its choices is the press) | button: action `<emoji>`, `message_ref` `<acted on>`, id `r-<acted on>-<user>-<emoji>` |
| revolt `reaction` | the same with `"_restricted":false` | reaction, same fields |
| revolt `attachment` | message as above plus `"attachments":[{"_id":<att>,"tag":"attachments","filename":"photo.jpg","content_type":"image/jpeg","size":482113,"metadata":{"type":"Image"}}]` | one attachment: kind `image` (`metadata.type` Image) else `file`, ref `https://files.fake-chat.invalid/attachments/<att>`, size, media type |
| revolt `leave` | `{"type":"ServerMemberLeave","id":<server>,"user":<user>,"reason":"Leave"}` | left, room kind `room`, room id `<server>`, id `left-<server>-<user>` |
| revolt `rate_limit` | `{"retry_after":1500,"_unit":"ms"}` | `rate_limit_seconds` is 2 |
Rules both parsers share: `bot` true (Discord `author.bot`; Revolt `user.bot` an object) gives `sender_is_bot`; a message with `guild_id` (Discord) or `_channel_type` `TextChannel` (Revolt) is `room` with room id = the channel id, else `direct`; a message with `message_reference` or `thread` keys is not special (thread ids are not modelled here).

## Context (read these, nothing else)
`packages/tl-testkit/src/tl_testkit/channels/dialects.py`, `fake_chat.py` (the dialect hook only), `packages/tl-core/src/tl_core/channels/types.py` (`InboundMessage`, `InboundInteraction`, `InboundAttachment`; read, do not copy), `docs/tickets/P2-FIELD/T04a-fake-chat.md` (request shapes), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-testkit/src/tl_testkit/channels/dialects.py` (edit: fill, keep names); `packages/tl-testkit/src/tl_testkit/channels/fixtures/discord/{message,press,reaction,attachment,leave,rate_limit}.json` and `.../fixtures/revolt/<same six>.json` (create, 12 files); `packages/tl-core/tests/test_channels_chat_dialects.py` (create); `docs/reports/P2-FIELD/T04b.md`. Not allowed: `fake_chat.py` (a defect there is Blocked), `scripted.py`, `harness.py`, any pyproject, `uv.lock`.

## Tests to add (`packages/tl-core/tests/test_channels_chat_dialects.py`)
- Every cell of the table: load the fixture, wrap `json.dumps(payload).encode()` in a `ChannelRequest(path="/fake-chat/<dialect>", method="POST", headers=(), body=...)`, call `FakeChat().parse_inbound`, compare every listed field; `received_at` equals the fake's clock reading.
- Variants made in the test from the `message` fixtures: bot flag true gives `sender_is_bot`; `guild_id` added (Discord) and `_channel_type` `TextChannel` (Revolt) give a `room` with the channel id; a non-image `content_type` and `metadata.type` `File` give kind `file`.
- `rate_limit_seconds` for both rows, plus 0.2 (gives 1), 9999 (gives 3600) and `FakeChat().rate_limit(rate_limit_seconds("discord", payload))` then `send` raises `RateLimited` with `retry_after_s == 2`.
- Garbage: unknown `t` or `type`, an empty object, a Discord press without `data`, a Revolt message without `author` all give `None` and do not raise; `/fake-chat/unknown` gives `None`.
- Hygiene: all 12 files exist (`FIXTURE_KINDS` times two dialects), parse as JSON objects, each holds a non-empty `_unverified`; no key (any depth) named `token`, `secret` or `authorization` in any case; no string matches `\+\d{8,}`.
- `DIALECTS` keys are exactly `discord` and `revolt`.

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_chat_dialects.py packages/tl-core/tests/test_channels_fake_chat.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T04b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T04b.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the `_`-prefixed hints (`_channel_type`, `_restricted`) are fixture-only stand-ins for lookups a real adapter would make, default yes. D? the Revolt press is a restricted reaction, default yes.

## Escalation triggers
Stop and report *Blocked* if: the dialect hook in `fake_chat.py` does not pass the decoded body and the time as T04a defines; a contract model refuses a table result; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
