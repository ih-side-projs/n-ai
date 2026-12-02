+++
format_version = 1
id = "nai.app.core.text"
parent = "nai.app.core"
level = "component"
doc = "interface"
status = "unreviewed"
interface_source = "code"
hashes = { code = "sha256:b7bb23913aba872395c7d5069c1da2a51456577b5a0f2b29c5e2348047b75094", doc = "sha256:18fc81189f4a3820ae04eb8d00871660f53a203267a3011a2e96cfa1c4e2c768" }
+++

# Terminal output and text helpers: interface

Exposes `log`/`log_context`, transcript and sink registration, the `Streamer`, and the pure helpers
`strip_think`, `truncate`, `parse_args`, `preview` and `msg_to_dict`. It imports nothing from the package:
callers pass text and callbacks in, and get formatted lines, streamed output or normalised dicts back.

```nai-interface kind="python-api"
# nai/terminal.py
@contextmanager
def log_context(value: str | None): ...
    # Tag log lines written by the current thread (scheduler uses the job id).

def set_transcript(path: Path | None) -> None: ...

def add_sink(sink: Callable[[str, str, str, str | None], None]) -> None: ...
    # Register a sink callback: sink(tag, text, color, ctx) -> None.

def remove_sink(sink: Callable[[str, str, str, str | None], None]) -> None: ...
    # Unregister a sink callback.

def log(tag: str, text: str, color: str='dim', ctx: str | None=None) -> None: ...
    # R1/R2: print `[tag] text` in color (KeyError for unknown colors) and append to the transcript if set.

class Streamer:
    # Live rendering of a streaming completion: thinking (dim), text (green), tool-call progress.
    def __init__(self, tag: str, show_thinking: bool): ...
    def think(self, s: str): ...
    def text(self, s: str): ...
    def tool(self, name: str, nchars: int): ...
    def end(self): ...

# re-exports: Callable, Path, contextmanager

# nai/textutil.py
def strip_think(s: str | None) -> str: ...
    # R1: remove <think> blocks, keep text after a stray </think>, drop an unfinished <think>.

def truncate(s: str, limit: int=12000) -> str: ...
    # R2: keep the first limit//4 and last limit-limit//4 characters, noting how many were cut.

def parse_args(raw) -> dict | None: ...
    # R3: {} for blank, the dict for a JSON object, None for anything else.

def preview(name: str, args: dict) -> str: ...
    # R4: short single-line description of a tool call for logs.

def msg_to_dict(msg) -> dict: ...
    # R5: convert a reply object into an assistant Message dict.
```
