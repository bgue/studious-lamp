# P2-UX2-FX6 report
Two release-candidate demo failures; neither is a product regression (trunk 522f9dc5 checked).
1. P2-TOOLS clause 2 encoded pre-G1 keys: a `test_a.py` edit re-ran every part. G1's header rule (a) (and report line
   "a test edit now skips the other parts") makes it re-run only tl-a. Demo clause 2 now expects tl-a re-run, tl-b and
   tests-c `skip (ok)`, then a conftest (helper) edit re-runs all three. dev/gate.sh untouched; G1 key tests already cover it.
2. P2-W0 clause 6: not a TH1 double load. The real awp module (on trunk too, `ReleaseCwp` in its command_words) collides
   with the demo's stand-in named awp; reproduced on trunk with the same `use_modules` call. Demo now drops the real awp
   from the override list before adding the stand-in (real awp has no company_roles). command_index left strict (a true
   duplicate must still fail).
Also clause 9 of P2-W0 (stale set): load_checks() now also holds constraints_cleared and documents_current; set updated.
Gate: just check, just gate dev/tests, both demos once.
