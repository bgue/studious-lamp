# A-S2: sign-in keeps the address of a linked page

Branch `p2/register-web-s2`, code at `b79b2b7e1`. Gate A-G2: **held unmerged for the owner.**

## Deviations
- `test_scan_page.py::test_signed_out_answers_the_sign_in_page_before_any_lookup` was outside *Allowed paths*; the
  orchestrator approved and made the change under *Blocked* (now closed) in `bc34684c8`.
- Pin updated: `test_web_traveler.py::test_signed_out_is_the_sign_in_bounce` (a traveler page now bounces with `next`).
- Gate run as directed by the caller: the `tl-web` files that touch sign-in, `next`, scan, headers or middleware,
  plus the imports and confidentiality walks; not `just gate`.

## Done
- `app.py`: `NEXT_PATTERNS` is the A-G2 list, unchanged; `safe_next` takes a full match of one; the bounce adds
  `next` (path, `?`, ASCII query). The scan rule is as before. No record is read; no logging added.
- `sign_in.html`: "Already signed in? Open the page" under the form when `next`.
- `test_web_deep_links.py`: new.

## Results
- `just check`: rc 0.
- Tests: 1189 passed, 2 failed (33 min). The two: the traveler pin (updated, then passed) and the scan pin above.
- `TL_DEMO_BACKENDS=sqlite just demo P2-QR`: clauses 1 to 8 PASS.
- `TL_DEMO_BACKENDS=sqlite CLAUSES=1 just demo P2-WEB-A`: clause 1 PASS.

## Mutation (new file and `test_sign_in_next.py`)
Sentinel (`safe_next` returns nothing) killed. 5/5 killed: `match` for `fullmatch`; `fill` of 19 to 21; record key
`[^?]+`; bounce echoes without `safe_next`; bounce rewrites any `Location`. No survivor.

## For the security review
- The path is the decoded one, so `/web/p/P1%2Ftoday` bounces with `next=/web/p/P1/today`: still a listed address.
- A `fill=` token now also appears in the sign-in page address, so in its access log line (README OQ1).

## Blocked (closed: approved by the orchestrator)
Q1. May `packages/tl-web/tests/test_scan_page.py` be updated? The pin wants signed-out sign-in pages equal once the
hidden `next` field is removed; the specified link echoes `next` a second time. Change that passes (tried, then
reverted; that file and the traveler file: 24 passed):
```diff
@@ -268,9 +268,13 @@ def test_signed_out_answers_the_sign_in_page_before_any_lookup(
     assert nexts[5] == [path("ABCDEFGH23456789")]
     assert nexts[2] == [path("ZZZZZZZZZZZZZZZZ")]  # well formed: echoed whether or not it exists
     assert [nexts[i] for i in (3, 4, 6, 7, 8)] == [[]] * 5  # malformed: nothing is echoed
-    base = re.sub(r'<input type="hidden" name="next" value="[^"]*">\n', "", pages[0][1])
+    echo = (
+        r'<input type="hidden" name="next" value="[^"]*">\n'
+        r'|<p><a href="[^"]*">Already signed in\? Open the page</a></p>\n'
+    )
+    base = re.sub(echo, "", pages[0][1])
     for _, body, headers in pages:
-        assert re.sub(r'<input type="hidden" name="next" value="[^"]*">\n', "", body) == base
+        assert re.sub(echo, "", body) == base
         quiet = {"content-length": "", "referrer-policy": ""}
         assert headers | quiet == pages[0][2] | quiet
     for (_, _body, headers), found in zip(pages, nexts, strict=True):
```

## Security review: pass (no HI, no MD, 3 LO), all three fixed by the orchestrator
- F1: the access log now hides a form link's one-use `fill=` code, in its own address and inside `next=`.
- F2: only a GET bounce gains `next`. F3: this report and the scan test's approval are recorded.
