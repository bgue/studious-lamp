# P2-VP2 release note: the viewer pane, Models (lite) and photo upload

What this release adds, and what it does not. Written for the owner and for whoever demos it.

## Added
- The web shell has a collapsed rail for a model and image pane. Nothing loads until a person opens it. It is off for the company until an admin sets a viewer origin and allows it, and any person can turn it off for themselves on "My preferences".
- The viewer contract kit (grammar, message schema, sample packets, a fake host page, the constraints sheet) for the viewer the owner builds. The bridge handles all twelve message types; navigation by model is built and off by default.
- A Models module (lite): models (stored or external), scopes, saved views; `tl model`, `tl scope`; a Models list page. An external model always carries "external, access not enforced by the platform".
- A `photo` slot, a safe web upload route and photo fields on the punch create form. Held photos leave after 24 hours when `tl file sweep-held` runs (an hourly cron or timer; the server has no scheduler for it).

## What it does not do
1. **The phone outbox is Phase 3 (SF-CREATE).** Only the server half of "created offline, delivered days later" is built: a create with a photo delivered after its Submit time is accepted inside the window, refused whole as `too_late` past it, or as `upload_missing` when its photo is gone; a repeat with the same key writes once. Nothing on a phone queues a create yet.
2. **The demo cannot show restricted models or class refusal until MOD-2.** No command writes a class on a Models record and no single-model page exists. Tests T10, T11 and S5 prove hidden-equals-missing and the class rules; demo clause 6 shows the list, the external notice and the 404 only.
3. **The RFI create form with photos (T14b) waits on owner question Q16**; **the inspection form with photos (T14c) is dropped** and comes back as its own ticket in a later wave.
4. A real viewer run is the owner's separate sign-off; the release proof is the fake viewer. The fake host's "Navigation on" tick box stays editable after `hello`: check it in a browser against the viewer.
5. Open items of the wave review are in `docs/build-spec/DEFERRED.md` (upload hardening, two viewer LOs, off-tests (c) and (d) for MOD-2).
