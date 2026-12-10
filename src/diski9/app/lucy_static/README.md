# Lucy live text client (CP9.6-F)

Served by `diski9.lucy.web` at `/lucy/static/<file>` **only** when `LUCY_TRANSPORT=livekit`
(404 otherwise); never loaded by the demonstration or guests. Not under `app/assets`, so
Dash does not load it on every page.

* `livekit-client.umd.js` - livekit-client **2.26.2** (Apache-2.0), the same file the
  CP9.1 spike vendored from
  `https://cdn.jsdelivr.net/npm/livekit-client@2.26.2/dist/livekit-client.umd.js`.
  SHA-256 `98f28b9999472f45fb933b1ee566fefb6abed399f8154345642fce8de4aa2494`
  (checked by `tests/test_cp96f_worker.py`). Global: `LivekitClient`. No CDN at runtime.
* `lucy_live.js` - the workspace's text client: opens the owner's session
  (`POST /lucy/session`), joins the room with the short-lived token, sends each message
  on `lk.chat` and waits for Lucy's reply on `lucy.reply`. It never requests the
  microphone or camera and publishes no tracks (the token also forbids publishing).
