+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.cli", "nai.app.core.layout", "nai.app.exec", "nai.app.langs.base", "nai.app.store"]
interface_source = "code"
hashes = { code = "sha256:413755bc24af79e840c6487cbc4390950e6cb772430c7095e3a8cc65556311d1", doc = "sha256:f6b84dfeb4a91733a1a1b3d8331670e9712f9a100673ed8e38a0be24a9797fc8" }
+++

# Unit docs tooling: interface

Exposes the `nai docs` command and the `nai.docs` API: `load`/`DocTree`, `check`, `pack.build`,
`ops.sync_unit`/`ack_unit`/`scaffold`, and pointer helpers. It reads repository files only; trusted
extractors import `nai.*` callables and create a temporary store for schema extraction. Writes are atomic
inside the repository; checks return `Finding`s and packs flow to pipeline prompts.

```nai-interface kind="cli" target="nai.docs.cli:build_parser"
nai docs
  --repo REPO
  --root ROOT
  nai docs ack
    units  [nargs=*]
    --all
  nai docs check
    --json
    --strict
    --fast
    --verbose/-v
  nai docs index
    --check
  nai docs pack
    unit
    --changing-interface
    --with-code
    --job-kind JOB_KIND
    --full-neighbours
    --json
    --table
  nai docs scaffold
    id
    --level LEVEL  [required, choices=project|application|component]
    --parent PARENT
    --title TITLE  [required]
    --code POINTER
    --test POINTER
    --language LANGUAGE
  nai docs show
    target
  nai docs stale
    --json
  nai docs sync
    units  [nargs=*]
```

```nai-interface kind="python-api" target="nai/docs/__init__.py,nai/docs/tree.py,nai/docs/check.py::check,nai/docs/pack.py::build,nai/docs/ops.py::sync_unit,nai/docs/ops.py::ack_unit,nai/docs/ops.py::scaffold,nai/docs/cli.py::build_parser,nai/docs/extract.py::generate,nai/docs/ingest.py::import_repo"
# nai/docs/__init__.py
# re-exports: DocTree, DocsConfig, DocsError, Finding, Unit, find_docs_root, load, repo_root_for

# nai/docs/tree.py
@dataclass(frozen=True)
class Finding:
    level: str
    where: str
    message: str
    def to_dict(self) -> dict[str, str]: ...

@dataclass
class DocTree:
    repo_root: Path
    docs_root: Path
    config: DocsConfig
    units: dict[str, Unit]
    root_id: str | None
    findings: list[Finding]
    def rel(self, path: Path) -> str: ...
    def ancestors(self, unit_id: str) -> list[Unit]: ...
        # Root first, excluding the unit itself.
    def subtree(self, unit_id: str) -> set[str]: ...
    def walk(self) -> list[Unit]: ...
        # Units in tree order (depth first, children sorted by id); orphans are not included.
    def depth(self, unit_id: str) -> int: ...
    def callers(self, unit_id: str) -> list[str]: ...

def repo_root_for(start: Path) -> Path: ...
    # The git top-level containing *start*, or *start* itself.

def find_docs_root(repo_root: Path, explicit: str | Path | None=None) -> Path | None: ...

def load(repo_root: Path, docs_root: Path) -> DocTree: ...

# re-exports: CONFIG_FILE, DEFAULT_ROOTS, DOC_TYPES, Doc, DocsConfig, DocsError, ID_RE, INDEX_FILE, Path, REQUIRED_DOCS, Unit, dataclass, field, frontmatter

# nai/docs/check.py::check
def check(tree: DocTree, *, regenerate: bool=True, trusted_extractors: bool=True) -> list[Finding]: ...
    # Every finding for *tree*. ``regenerate=False`` skips interface-block extraction (faster).

# nai/docs/pack.py::build
def build(tree: DocTree, unit_id: str, *, changing_interface: bool=False, with_code: bool=False, job_kind: str | None='implement', full_neighbours: bool=False) -> Pack: ...

# nai/docs/ops.py::sync_unit
def sync_unit(tree: DocTree, unit: Unit) -> bool: ...
    # Regenerate the generated blocks of one unit's interface.md. Returns True if the file changed.

# nai/docs/ops.py::ack_unit
def ack_unit(tree: DocTree, unit: Unit) -> list[Path]: ...
    # Record each doc's normalised hash and the code hash, after checking the interface is in sync.

# nai/docs/ops.py::scaffold
def scaffold(repo_root: Path, docs_root: Path, unit_id: str, *, level: str, title: str, parent: str='', parent_dir: Path | None=None, code_paths: list[str] | None=None, test_paths: list[str] | None=None, language: str | None=None) -> Path: ...
    # Create a unit directory with unreviewed skeleton docs. Fails if the unit already exists.

# nai/docs/cli.py::build_parser
def build_parser() -> argparse.ArgumentParser: ...

# nai/docs/extract.py::generate
def generate(block: MachineBlock, unit: Unit, root: Path) -> str: ...
    # The content a block should have now (raises DocsError with a reason when it cannot be produced).

# nai/docs/ingest.py::import_repo
def import_repo(store: Any, path: str | Path, *, docs_root: str | None=None, name: str | None=None, output_root: str | Path | None=None, dry_run: bool=False, today: str | None=None) -> ImportReport: ...
    # Validate and ingest a repository's unit docs into *store* (see the module docstring).
```
