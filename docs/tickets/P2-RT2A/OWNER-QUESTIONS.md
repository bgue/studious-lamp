# RT-2a: what you must decide before it starts

**Answered 2026-12-30: the owner accepts all 12 defaults.** ADR-0070 is accepted with them.

Each line: the question, the
recommended default, and what changes for users. (The web evidence piece, U5, does not wait for this.)

1. **Who forms and changes crews?** Default: controllers only, a new permission. Users: foremen and planners
   cannot add or remove crew members themselves; they ask a controller.
2. **Are crews per project or per company?** Default: per project. Users: a crew working on two projects is
   entered twice. Company rosters with hours come later.
3. **Who may mark an assignment Missed?** Default: the person who offered it, or a controller, not anyone in the
   crew, and only after its last day. Users: nothing is marked Missed automatically.
4. **Who may confirm crew work?** Default: nobody who was in the crew during the assignment, even if removed
   since. Users: a second person outside the crew must always be available to confirm.
5. **New assignment states** (declined, countered, on the way, on site, missed). Default: accept. Users: a
   foreman can say no or propose other dates; a step under an open assignment cannot be confirmed until the
   assignment is confirmed.
6. **May AI agents read travelers, assignments and crews, and propose entries?** Default: yes, seeing only
   unrestricted records; a person accepts each proposal; agents never confirm or accept. Users: agent drafts
   appear in the review queue. Today agents cannot read these.
7. **May any of these acts be delegated to run without a person?** Default: none for now.
8. **Who may reconfigure a traveler after a route or a value changes?** Default: controllers only, after a
   preview; work already done or assigned is never removed. Users: whoever creates travelers cannot do it.
9. **Must a project adopt a route package before using it?** Default: yes. This is a deliberate break: external
   scripts that send a route package version must stop sending it, and each project adopts once.
10. **Longer late window for a step recorded with a photo?** Default: 7 days instead of 3, only with a photo you
    uploaded in that time. Users: site work recorded late in the week is still accepted.
11. **Cuts.** Default: subcontractor (party) assignments move to the next increment; no web pages for crews, and
    none to waive or hold a step (command line only); no reliability score yet.
12. **Merge the quality groundwork to the main line on its own**, so RT-2a, quality and the register share it.
    Default: yes.

## New (2026-12-30, from the re-plan; the build takes the default unless you say otherwise)

13. **Work marked done is rejected. What then?** Today the assignment stays "done" until someone redoes the refused
    step, and nobody can take the work back or give it to others. Default: the confirmer may still refuse a single step, and the person who offered
    the work (or a controller) may cancel a done assignment with a reason, then offer it again. The crew still may not
    confirm those steps. (Built in piece S1.)
14. **Crew screens come free.** You cut web pages for crews (default 11) to save work. The module kit now makes a
    crew list, page and forms on the web and in the terminal by itself, and has no switch to leave them out.
    Default: keep them; we build no page of our own. (Built in piece S2.)

15. **Work is offered, then declined or taken back before anyone accepts it. May those people still sign it off?** For
    example, a foreman says no, another crew does the work, and the first foreman could be the second pair of eyes.
    Default (in force): no, being offered the work is enough to bar them. Saying yes is a one-line change.
16. **Should an open start blocker also stop "on site"?** The blocker stops "on the way". A crew that skips that step
    can still report "on site" or "done". Default: stop "on the way" only, as the decision record says; the blocker
    still shows on the assignment.
