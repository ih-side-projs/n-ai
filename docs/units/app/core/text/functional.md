+++
format_version = 1
id = "nai.app.core.text"
parent = "nai.app.core"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Terminal output and text helpers"
code_paths = ["nai/terminal.py", "nai/textutil.py"]
hashes = { code = "sha256:b7bb23913aba872395c7d5069c1da2a51456577b5a0f2b29c5e2348047b75094", doc = "sha256:b09efea9e3da98adbc8b272b7b3fda06d57389168fe13649243aa77133745bd4" }
+++

# Terminal output and text helpers

Terminal logging, live stream rendering and the pure text helpers used by agents.

`terminal.log` prints coloured `[tag] text`, appends to an optional transcript, tags lines with the current
thread's log context and fans out to registered sinks; `Streamer` renders thinking, text and tool-call
progress. `textutil` holds the pure helpers for stripping thinking, truncating output, parsing tool
arguments, previewing calls and converting replies to assistant messages.

## Requirements

None at this level; the helpers implement no requirement ID of their own.
