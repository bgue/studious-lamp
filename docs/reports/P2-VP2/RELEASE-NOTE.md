# P2-VP2 release note: the viewer pane, Models (lite) and photo upload

What this release adds, and what it does not. Written for the owner and for whoever demos it.

## Added
- The web shell has a collapsed rail for a model and image pane. Nothing loads until a person opens it. It is off for the company until an admin sets a viewer origin and allows it, and any person can turn it off for themselves on "My preferences".
- The viewer contract kit (grammar, message schema, sample packets, a fake host page, the constraints sheet) for the viewer the owner builds. The bridge handles all twelve message types; navigation by model is built and off by default.
- A Models module (lite): models (stored or external), scopes, saved views; `tl model`, `tl scope`; a Models list page. An external model always carries "external, access not enforced by the platform".
- A `photo` slot, a safe web upload route and photo fields on the punch create form and on the RFI create form ("Raise an RFI"; the access word `correspondence.view` was added as a read word). Held photos leave after 24 hours when `tl file sweep-held` runs (an hourly cron or timer; the server has no scheduler for it).
- A create delivered late with a photo is accepted up to 168 hours after its Submit time (setting `forms.late_accept_hours_with_photo`, bounds 72 to 335); this covers the punch, RFI and requisition creates. An RFI is not on the 72 hour window. A create without a photo keeps 72 hours.

## What it does not do
1. **The phone outbox is Phase 3 (SF-CREATE).** Only the server half of "created offline, delivered days later" is built: a create with a photo delivered after its Submit time is accepted inside the window, refused whole as `too_late` past it, or as `upload_missing` when its photo is gone; a repeat with the same key writes once. Nothing on a phone queues a create yet.
2. **The demo cannot show restricted models or class refusal until MOD-2.** No command writes a class on a Models record and no single-model page exists. Tests T10, T11 and S5 prove hidden-equals-missing and the class rules; demo clause 6 shows the list, the external notice and the 404 only.
3. **The inspection create form with photos (T14c) is dropped** and comes back as its own ticket in a later wave (a result needs its own route). The RFI create form with photos is built (T14b).
4. A real viewer run is the owner's separate sign-off; the release proof is the fake viewer. The fake host's "Navigation on" tick box stays editable after `hello`: check it in a browser against the viewer.
5. Open items of the wave review are in `docs/build-spec/DEFERRED.md` (upload hardening, two viewer LOs, off-tests (c) and (d) for MOD-2).
