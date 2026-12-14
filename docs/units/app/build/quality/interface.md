+++
format_version = 1
id = "nai.app.build.quality"
parent = "nai.app.build"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.build.context"]
interface_source = "code"
hashes = { code = "sha256:12007b09ef720f958119feb4678ee2f630a61b8744619c802c122f251901b0af", doc = "sha256:8f4b2b21d57b410fd5faec43f88b34ed6b500e55375e558e807d0dfa989b3d77" }
+++

# Escalation and traceability: interface

`check_traceability` is called by the test-authoring and verification handlers with requirement rows and test sources; it returns a `TraceabilityResult`. `raise_change_request`, `resolve_escalation`, `build_escalation_packet` and `redact_escalation_packet` are called by the diagnose/review handlers and by the web/CLI paths that let an owner inspect or resolve a node.

Data flows in from the store (nodes, jobs, events, test records) and the workspace (stub and test files); change requests and events flow back to the store, and a packet's markdown is returned to the caller. `escalation` uses `node_stub_rel_path` from `build.context` for file locations.

```nai-interface kind="python-api"
# nai/build/escalation.py
@dataclass(frozen=True)
class EscalationPacket:
    project_id: str
    node_id: str
    node_name: str
    markdown: str
    included_files: list[str]

def raise_change_request(store: Any, project: dict[str, Any], node: dict[str, Any], reason: str, *, missing_package: str | None=None, details: dict[str, Any] | None=None) -> str: ...
    # Create a contract/environment change request, return parent to draft, mark dependents stale (BLD-8, TENV-1).

def resolve_escalation(store: Any, node_id: str, action: str='retry', *, note: str='') -> None: ...
    # Owner resolution of an escalated node (ESC-2, BLD-9).

def build_escalation_packet(store: Any, project_id: str, node_id: str, workspace_root: Path | None=None) -> EscalationPacket: ...
    # Build a local-only markdown escalation packet on explicit owner request (ESC-3, ESC-4).

def redact_escalation_packet(packet: EscalationPacket, *, remove_patterns: list[str] | None=None, remove_substrings: list[str] | None=None) -> EscalationPacket: ...
    # Apply owner-requested redactions for preview before saving locally (ESC-4).

# re-exports: Any, Path, dataclass, node_stub_rel_path

# nai/build/traceability.py
@dataclass(frozen=True)
class TraceabilityResult:
    passed: bool
    missing: list[str]
    covered: dict[str, list[str]]
    test_functions: list[str]
    syntax_errors: list[str]

def extract_test_functions(test_sources: dict[str, str]) -> tuple[list[str], list[str]]: ...
    # Parse Python test files with AST and return (test_function_names, syntax_errors).

def check_traceability(requirements: list[dict], test_sources: dict[str, str], extractor: Callable[[dict[str, str]], tuple[list[str], list[str]]] | None=None) -> TraceabilityResult: ...
    # Verify every testable requirement id appears in at least one test function name (BLD-4).

# re-exports: Callable, dataclass
```

