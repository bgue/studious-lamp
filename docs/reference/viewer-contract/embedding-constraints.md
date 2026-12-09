# Embedding constraints for the viewer frame

Status: v1, accepted by the owner for v1 on 2026-12-09. Source: ADR-0033 decisions 4 and 5. The byte route in the
last section is MOD-2 and is not built yet. Where this sheet and the ADR differ, the ADR wins.

## The frame

Our page embeds the viewer in one frame with these attributes, and no others that change its power:

```html
<iframe
  src="<viewer.origin><viewer.entry_path>"
  sandbox="allow-scripts allow-same-origin allow-downloads"
  allow=""
  referrerpolicy="no-referrer">
</iframe>
```

- `src` is always the fixed viewer entry address: the origin from the company setting `viewer.origin`, and the path
  `viewer.entry_path` (default `/`). A fragment, a token or a place is never put in that address. The packet travels
  by message to the one origin named in the setting.
- `allow-same-origin` is needed so the frame keeps its real origin. Without it `event.origin` is `null` and no exact
  target origin can be used. It is safe only because the viewer origin is never ours, which the setting check
  enforces.
- The viewer origin must be a host only the owner serves; shared storage or CDN hosts that serve many tenants by path
  are refused.
- The frame has no `allowfullscreen`, and `allow=""` stays empty.
- The page's Content Security Policy gets `frame-src <viewer.origin>` when the setting is set, and `frame-src 'none'`
  when it is not. The setting is read once at mount (effect `restart`). Nothing else in the policy changes:
  `frame-ancestors 'none'` and `script-src 'self'` stay as they are.

## What the sandbox refuses

The sandbox allows scripts, same-origin access for the frame's own origin, and downloads. It refuses everything else
the frame could use to leave or widen its power:

- top navigation (the frame cannot move the page);
- popups, and popups that escape the sandbox;
- forms;
- modals;
- pointer lock.

## Accepted v1 limits

The owner accepted these limits for v1 on 2026-12-09. The viewer build must work inside them.

- **Single-threaded web-ifc.** No cross-origin isolation headers are sent on `/web`, so there is no
  `SharedArrayBuffer`, and web-ifc runs single-threaded.
- **No popups, so no interactive sign-in for external files.** An external locator is in practice a public or a
  pre-signed link. No credential passes through us or the bridge.
- **No fullscreen.** The frame has no `allowfullscreen` and `allow=""` stays. The pane at its widest is the largest
  view.

## A fragment is never in the viewer host's URL

The frame loads the fixed entry address. A fragment, a place or a token is never put in a URL that reaches the
viewer's host, so it does not reach that host's logs, the browser history or referrers. `referrerpolicy="no-referrer"`
keeps the page address out of the viewer's requests as well.

## The byte route (MOD-2, not built yet)

The viewer fetches stored model bytes from `GET /viewer-bytes/{token}`, outside `/web`, so the session cookie is never
sent and none is set. The rules the viewer builds against are these.

- **CORS.** `Access-Control-Allow-Origin` is exactly the viewer origin. Credentials are never allowed
  (no `Access-Control-Allow-Credentials`). `Vary: Origin` is sent. `Access-Control-Expose-Headers` is
  `Accept-Ranges, Content-Length, Content-Range`.
- **Preflight for ranges.** A `Range` request header needs a preflight. `OPTIONS` answers `GET, HEAD` and the one
  header `Range`, with a max age of 600 seconds. The answer is the same for every token, valid or not, and the token is
  not read.
- **Ranges.** `Accept-Ranges: bytes` is sent. One range per request answers 206 with `Content-Range`. Several ranges,
  or one that is unsatisfiable, answer 416. `HEAD` gives the length.
- **Lifetime.** A source URL lives 300 seconds by default, within the bounds 60 to 900 (`viewer.bytes_ttl_seconds`).
- **Failure.** Any failure is one 404 with one body, and the 404 carries the same CORS headers. The viewer reads the
  status and asks for a new packet.
- **Fresh packets.** The viewer asks for a fresh packet with `need-packet` when a source answers 404 or when
  `ttl_seconds` has passed since the packet arrived. The page then asks the server again, and the viewer keeps its
  camera and loads what it still needs.
- **Size.** A file over `viewer.bytes_max_size` is refused, never truncated.
