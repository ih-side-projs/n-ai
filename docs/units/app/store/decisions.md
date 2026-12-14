+++
format_version = 1
id = "nai.app.store"
parent = "nai.app"
level = "component"
doc = "decisions"
status = "unreviewed"
hashes = { code = "sha256:b082573e7e9a8f436921eefe3390b4ada51c5e78386e2e816a619d024c271d0e", doc = "sha256:20846da55f260ef0330d24d4144e80396716ce6d9ee37be68d5e2f2521d1a26a" }
+++

# Store: decisions

- **DEC-store-1** (2026-11-29) `content_hash` mixes only each dependency's contract (interface) hash, so a dependency spec or code edit does not stale dependents whose interface is unchanged.
- **DEC-store-2** (2026-11-29) The worker API is the only second writer: it touches `workers` and `remote_tasks` only and claims a task with one `BEGIN IMMEDIATE` transaction.
- **DEC-store-3** (2026-11-29) A read-only `Store` may still append to `commands` through a short-lived writable connection; every other operation stays query-only (STO-3).
