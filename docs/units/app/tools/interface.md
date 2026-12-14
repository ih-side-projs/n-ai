+++
format_version = 1
id = "nai.app.tools"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
interface_source = "code"
hashes = { code = "sha256:e30f262dc0579f0c727de3bcbebb94153d9e0d678cb5c42f55c5984352636828", doc = "sha256:fadb0cff119aebea417e1f403dc0006ec93abe334538dfc299035d49e22b1a98" }
+++

# Tool registry and MCP server: interface

`register_tool` is the extension point: a family module decorates its functions and imports them so registration happens at import time. `get_registry` returns the singleton whose `get_openai_schemas`, `get_mcp_schemas` and `call_tool` serve the coder, the MCP server and the web tools page. `MCPServer.handle_request`/`run_stdio` implement the stdio protocol; `mcp_main` is the `nai mcp` entry point.

Data flows in as JSON-schema arguments and an optional allowlist or sandbox; tools run against the workspace and return strings, with `ERROR:` marking failures. The package re-exports the registry, sandbox, server and CLI registration.

```nai-interface kind="python-api" target="nai/tools/registry.py::ToolRegistry,nai/tools/registry.py::register_tool,nai/tools/registry.py::get_registry,nai/tools/mcp_server.py::MCPServer,nai/tools/mcp_server.py::run_mcp_server,nai/tools/sandbox.py::Sandbox"
# nai/tools/registry.py::ToolRegistry
class ToolRegistry:
    # Central registry for all tools.
    def __init__(self): ...
    def register(self, spec: ToolSpec) -> None: ...
        # Register a tool specification.
    def get(self, name: str) -> ToolSpec | None: ...
        # Get a tool by name.
    def get_all(self) -> dict[str, ToolSpec]: ...
        # Get all registered tools.
    def get_by_family(self, family: str) -> dict[str, ToolSpec]: ...
        # Get all tools in a family.
    def get_families(self) -> list[str]: ...
        # Get list of all families.
    def get_openai_schemas(self, allowlist: list[str] | None=None) -> list[dict]: ...
        # Get OpenAI-style function schemas for tools in the allowlist.
    def get_mcp_schemas(self, allowlist: list[str] | None=None) -> list[dict]: ...
        # Get MCP tool definitions for tools in the allowlist.
    def call_tool(self, name: str, args: dict, sandbox: Sandbox | None=None) -> str: ...
        # Call a tool with per-call sandbox, timeout, output limit and validation.

# nai/tools/registry.py::register_tool
def register_tool(name: str, family: str, description: str, side_effects: bool=False, timeout_seconds: float=30.0, returns_description: str='') -> Callable[[Callable], Callable]: ...
    # Decorator to register a tool.

# nai/tools/registry.py::get_registry
def get_registry() -> ToolRegistry: ...
    # Get the global tool registry instance.

# nai/tools/mcp_server.py::MCPServer
class MCPServer:
    # Model Context Protocol (MCP) server.
    def __init__(self, registry: ToolRegistry | None=None, sandbox: Sandbox | None=None): ...
    async def handle_request(self, request: dict) -> dict: ...
        # Handle an incoming MCP request.
    async def run_stdio(self) -> None: ...
        # Run the MCP server over stdio.

# nai/tools/mcp_server.py::run_mcp_server
async def run_mcp_server(workspace: Path | None=None) -> None: ...
    # Run the MCP server.

# nai/tools/sandbox.py::Sandbox
class Sandbox:
    # Execution sandbox for tools.
    def __init__(self, workspace_root: Path, writable_dirs: list[Path] | None=None, readonly_dirs: list[Path] | None=None, default_timeout: float=30.0, max_output_bytes: int=1024 * 1024): ...
    def validate_path(self, path: str | Path, write: bool=False) -> Path: ...
        # Validate and resolve a path.
    def read_file(self, path: str | Path, max_bytes: int | None=None) -> str: ...
        # Read a file with size limit.
    def write_file(self, path: str | Path, content: str) -> str: ...
        # Write a file, ensuring parent directories exist.
    def run_with_timeout(self, fn: callable, args: tuple=(), kwargs: dict | None=None, timeout: float | None=None) -> Any: ...
        # Run a function with a timeout.
    def limit_output(self, output: str) -> str: ...
        # Limit output size, truncate if necessary (total stays within the limit).
```
