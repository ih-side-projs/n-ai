+++
format_version = 1
id = "nai.app.build.quality"
parent = "nai.app.build"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Escalation and traceability"
code_paths = ["nai/build/escalation.py", "nai/build/traceability.py"]
hashes = { code = "sha256:12007b09ef720f958119feb4678ee2f630a61b8744619c802c122f251901b0af", doc = "sha256:946c98cde81e939131b9d53d1ffa4920c03466624ceaa6051dc156718d1da682" }
+++

# Escalation and traceability

Requirement-to-test traceability, change requests, and local-only escalation packets and resolution.

It maps each testable requirement id to test function names, reports missing ids, files change requests as artifacts and events while staling the requesting node, its parent and its sibling dependents, and builds redactable markdown packets from a node's spec, contract, diagnosis, failing output and files.

## Requirements

- **BLD-4** Every testable requirement id must appear in at least one test function name; missing ids and test syntax errors are reported and fail verification.
- **BLD-8** A child that cannot be implemented against its contract files a change request; its node becomes `stale`, the parent returns to `draft` for owner approval, and sibling dependents become `stale`.
- **ESC-1** Escalation never sends content anywhere by itself; the escalated node and its local diagnosis, failing output and files stay in the store.
- **ESC-2** The owner resolves an escalation with `resolve_escalation`, choosing retry or test re-authoring; it records an approval and an event and moves the node to `ready`.
- **ESC-3** `build_escalation_packet` builds a single markdown file from the spec section, contract, latest diagnosis, failing output and relevant files.
- **ESC-4** A packet is built only on explicit request, can be redacted by substring or pattern before saving, and is never transmitted by nai.
