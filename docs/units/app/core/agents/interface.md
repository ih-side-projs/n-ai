+++
format_version = 1
id = "nai.app.core.agents"
parent = "nai.app.core"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.llm", "nai.app.core.text", "nai.app.core.workspace"]
interface_source = "code"
hashes = { code = "sha256:a9d9a072620b5fb1bfabddf786479377b55926ac4471990191820f4beb482d5f", doc = "sha256:0d3edef6bb6eca2a9b26137aa1f05694b1831e0da8b0edb30adcbc812b192202" }
+++

# Coder, consult and v1 orchestrator agents: interface

Exposes `Coder` (task plus context files to a summary), `ConsultThreads` (named conversation), `Orchestrator`
(start/save/load/run to a `FinalResult`), the `session` helpers and the `toolspec` schemas. Uses the model
client and prompts from `nai.app.core.llm`, logging/text helpers from `nai.app.core.text`, and file/command
tools from `nai.app.core.workspace`. The orchestrator calls the coder and consult threads; all model traffic
flows through `ModelClient`.

```nai-interface kind="python-api"
# nai/coder.py
class Coder:
    def __init__(self, client: ModelClient, ws: Workspace, max_steps: int, allow_bash: bool=False, extra_tools: list[dict] | None=None, tool_runner: Callable[[str, dict], str] | None=None): ...
        # `extra_tools` (OpenAI schemas) are offered too; calls to them go to `tool_runner(name, args)` (TLS-3 allowlists).
    def run(self, task: str, context_files: list[str]) -> str: ...

# re-exports: CODER_TOOLS_BASE, Callable, ModelClient, RUN_COMMAND, Workspace, log, msg_to_dict, parse_args, preview, promptstore, truncate

# nai/consult.py
class ConsultThreads:
    def __init__(self, client: ModelClient, ws: Workspace, convos: dict | None=None): ...
    def files_block(self, files: list[str] | None) -> str: ...
    def consult(self, conversation_id: str, message: str, context_files: list[str] | None=None, reset: bool=False) -> str: ...

# re-exports: ModelClient, Workspace, log, promptstore, strip_think

# nai/orchestrator.py
class Orchestrator:
    def __init__(self, client: ModelClient, ws: Workspace, coder: Coder, max_steps: int=200, state_path: Path | None=None): ...
    def start(self, spec: str) -> None: ...
    def save(self) -> None: ...
    def load(self) -> None: ...
    def delegate(self, task, context_files=None): ...
    def finish(self, status='success', summary=''): ...
    def handle(self, tc: dict) -> str: ...
    def run(self) -> FinalResult: ...

# re-exports: Coder, ConsultThreads, ModelClient, ORCH_TOOLS, Path, Workspace, log, msg_to_dict, parse_args, preview, promptstore, session, truncate

# nai/session.py
def spec_message(spec: str, test_cmds: list[str]) -> str: ...

def initial_messages(spec: str, test_cmds: list[str]) -> list[dict]: ...

def save(path: Path, spec: str, messages: list[dict], convos: dict, step: int) -> None: ...

def load(path: Path) -> tuple[str, list[dict], dict, int]: ...

def write_plan(root: Path, content: str) -> str: ...

def compact(client: ModelClient, messages: list[dict], spec: str, ws: Workspace, last_tokens: int) -> list[dict]: ...

# re-exports: ModelClient, Path, Workspace, log, promptstore, strip_think

# nai/toolspec.py
def fn(name: str, desc: str, props: dict, required=()) -> dict: ...

def S(desc: str) -> dict: ...
```
