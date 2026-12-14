+++
format_version = 1
id = "nai.app.langs.rust"
parent = "nai.app.langs"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Rust adapter"
code_paths = ["nai/langs/rust.py", "nai/langs/knowledge/rust/*.md"]
hashes = { code = "sha256:a2e5ccde55b2dc0687d17033825f213d5840a8c3dd35f447f0806de466b3fc0f", doc = "sha256:89e79245a28b3b81a70125282bb1a39dfd6936868341aa7e302a12c65f059c32" }
+++

# Rust adapter

The Rust adapter for a generated Cargo workspace, one crate per component, tested with libtest.

It places each component in `crates/<crate>/src/lib.rs` with tests in `crates/<crate>/tests/`, shared entities in `crates/entities/`, regenerates every `Cargo.toml`, renders `unimplemented!()` stubs, and parses `cargo build --message-format=json` and libtest output. It checks formatting and rejects UI-crate dependencies in portable components.

## Requirements

None; Rust-specific behaviour lives in the adapter and is exercised by `tests/langs` and the Rust e2e fixture.
