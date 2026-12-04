+++
format_version = 1
id = "nai.app.core.llm"
parent = "nai.app.core"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.text"]
interface_source = "code"
hashes = { code = "sha256:5d102bac6335839e230dae31f3d9a5df3b3b234a2453bbb0373cf499648e2bf4", doc = "sha256:6690af643613d98cdfaa29e166a477df74ff22d69a7a6098bc46919eec73c3b6" }
+++

# Model client and structured output: interface

Exposes `LLM` (raw call), `ModelClient`/`ModelProfile`/`RoleConfig` (role selection), `load_config`/`Config`,
`call_structured_json`/`StructuredOutputError` and `promptstore.get`. Callers send messages and receive a
`ChatResult`; observers receive `CallRecord`s; structured calls return a validated dict. Uses
`nai.app.core.text` for logging and the `Streamer`.

```nai-interface kind="python-api" target="nai/llm.py::LLM,nai/llm.py::ChatResult,nai/models.py::ModelClient,nai/models.py::ModelProfile,nai/models.py::RoleConfig,nai/models.py::default_profile,nai/models.py::with_overrides,nai/config.py::Config,nai/config.py::load_config,nai/structured.py::call_structured_json,nai/structured.py::StructuredOutputError,nai/promptstore.py::get"
# nai/llm.py::LLM
class LLM:
    def __init__(self, base_url: str, api_key: str, timeout: float=3600, stream: bool=True, show_thinking: bool=True, swap_threshold: float=10.0, probe_running: bool=True, prefill_tokens_per_second: float=2000.0): ...
    def running_models(self) -> list[str] | None: ...
        # Models llama-swap reports as loaded (GET <root>/running), or None if it can't tell.
    def chat(self, model, messages, sampling, tools=None, max_tokens=None, tag='llm', response_format: dict | None=None, grammar: str | None=None, meta: dict | None=None, cancel_event=None) -> ChatResult: ...

# nai/llm.py::ChatResult
@dataclass
class ChatResult:
    message: Any
    usage: Usage
    seconds: float
    swapped: bool
    swap_method: str
    first_token_seconds: float | None
    finish_reason: str | None

# nai/models.py::ModelClient
class ModelClient:
    # An LLM plus a ModelProfile: callers say `chat("coder", ...)`, not which model or sampling.
    def __init__(self, llm: LLM, profile: ModelProfile): ...
    def model_id(self, role: str) -> str: ...
    def ctx(self, role: str) -> int: ...
    def max_tokens(self, role: str) -> int: ...
    def sampling(self, role: str, **overrides) -> dict: ...
        # Role sampling with per-call overrides (e.g. higher temperature for candidate generation, D8).
    def chat(self, role: str, messages, tools=None, max_tokens: int | None=None, tag: str | None=None, response_format: dict | None=None, grammar: str | None=None, sampling: dict | None=None, meta: dict | None=None, cancel_event=None) -> ChatResult: ...

# nai/models.py::ModelProfile
@dataclass
class ModelProfile:
    name: str
    reasoner: RoleConfig
    coder: RoleConfig
    swap_cost_seconds: float | None
    def role(self, role: str) -> RoleConfig: ...
    @classmethod
    def from_dict(cls, name: str, d: dict) -> ModelProfile: ...
    def to_dict(self) -> dict: ...

# nai/models.py::RoleConfig
@dataclass
class RoleConfig:
    model_id: str
    ctx: int
    max_tokens: int
    temperature: float
    top_p: float
    top_k: int | None
    extras: dict[str, Any]
    def sampling(self) -> dict: ...
    @classmethod
    def from_dict(cls, d: dict) -> RoleConfig: ...
    def to_dict(self) -> dict: ...

# nai/models.py::default_profile
def default_profile() -> ModelProfile: ...
    # The built-in profile: v1's models and Qwen-recommended sampling.

# nai/models.py::with_overrides
def with_overrides(profile: ModelProfile, *, reasoner: str | None=None, coder: str | None=None, ctx: int | None=None, coder_ctx: int | None=None, max_tokens: int | None=None) -> ModelProfile: ...
    # A copy of `profile` with the given values replaced (None = keep).

# nai/config.py::Config
@dataclass
class Config:
    server: ServerConfig
    profiles: dict[str, ModelProfile]
    default_profile: str
    limits: SizeLimits
    def get_profile(self, name: str | None=None, *, reasoner: str | None=None, coder: str | None=None, ctx: int | None=None, coder_ctx: int | None=None, max_tokens: int | None=None, env=os.environ) -> ModelProfile: ...
        # Named profile with overrides applied. Explicit arguments beat REASONER_MODEL / CODER_MODEL.

# nai/config.py::load_config
def load_config(path: str | Path | None=None, env=os.environ, cwd: Path | None=None) -> Config: ...

# nai/structured.py::call_structured_json
def call_structured_json(client: Any, role: str, messages: list[dict[str, Any]], schema: dict[str, Any], *, tag: str | None=None, meta: dict[str, Any] | None=None, max_tokens: int | None=None, sampling: dict[str, Any] | None=None, max_repairs: int=3, validator=None) -> dict[str, Any]: ...
    # Call a model with constrained JSON, D9 fallback chain and repair loop.

# nai/structured.py::StructuredOutputError
class StructuredOutputError(RuntimeError):
    # Raised when a model fails structured output after all repairs.
    ...

# nai/promptstore.py::get
def get(name: str) -> Prompt: ...
```
