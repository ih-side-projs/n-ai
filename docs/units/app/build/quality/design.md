+++
format_version = 1
id = "nai.app.build.quality"
parent = "nai.app.build"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:12007b09ef720f958119feb4678ee2f630a61b8744619c802c122f251901b0af", doc = "sha256:aab9601caa2b6bb6be9de7591c7318163ad337041da7a0cf7a480d96eeb385bd" }
+++

# Escalation and traceability: design

`check_traceability` (`nai/build/traceability.py`) takes requirements and a map of test-file sources and an adapter extractor (default: Python `ast`, only `test_*` functions). `_id_in_test_name` matches an id as a whole underscore-delimited token case-insensitively, so `R1` does not match `R10`. The result carries `missing`, `covered`, `test_functions` and `syntax_errors`; verification fails on either missing ids or syntax errors.

`raise_change_request` writes a report artifact and a `build.contract_change_requested` event, moves the requesting node to `stale` when it is not already, then drives the parent `stale -> draft` through the legal STO-4 edges. Siblings whose `depends_on` names the requesting node are marked stale.

`resolve_escalation` requires an `escalated` node, records an `escalation` approval and either `build.test_reauthor_approved` or `build.escalation_resolved`, then moves the node to `ready`; the planner's ladder counts jobs after that event. `build_escalation_packet` reads the parent contract, the node's stub and frozen test files, the latest failed `verify` output and latest successful `diagnose` result. `redact_escalation_packet` replaces substrings and regex matches with `[REDACTED]` and returns a new packet; nothing here performs I/O outside the workspace or the store.
