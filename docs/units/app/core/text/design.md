+++
format_version = 1
id = "nai.app.core.text"
parent = "nai.app.core"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:b7bb23913aba872395c7d5069c1da2a51456577b5a0f2b29c5e2348047b75094", doc = "sha256:bb9e43df59e7d51ef414f80243629c76847b32581f5cb53b630fb45986f5adc7" }
+++

# Terminal output and text helpers: design

`terminal.py` keeps process-wide transcript, sink and thread-local context state. `log_context` saves and
restores the previous value, so nesting is safe. `log` raises `KeyError` for an unknown colour, writes the
transcript with a local timestamp, and calls every sink; sink exceptions are swallowed so logging never
breaks a job. `Streamer` renders thinking dim, text green and tool-call progress on a TTY, rate-limits
progress lines to one per 0.2 s, and suppresses progress when stdout is not a TTY.

`textutil.py` is pure. `strip_think` removes balanced thinking blocks, keeps text after a stray closing tag
(the chat template may have opened it) and drops an unfinished block. `truncate` keeps the first quarter and
the rest of its limit with a cut-length note. `parse_args` returns `{}` for blank input, the dict for a JSON
object and `None` otherwise. `preview` gives a one-line tool-call description. `msg_to_dict` strips thinking
from content and synthesises a call id when the server omits one.
