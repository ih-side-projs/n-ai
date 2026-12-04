+++
format_version = 1
id = "nai.app.langs.rust"
parent = "nai.app.langs"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:a2e5ccde55b2dc0687d17033825f213d5840a8c3dd35f447f0806de466b3fc0f", doc = "sha256:40765a54508e50c3a55cf406bbfcc121b8776c38b0c365945f2cf288e959a94d" }
+++

# Rust adapter: design

Layout: workspace `Cargo.toml`, per-crate `crates/<crate>/Cargo.toml` and `src/lib.rs`, integration tests at `crates/<crate>/tests/<crate>_test.rs`, shared entities in `crates/entities/src/lib.rs`. `prepare_workspace` regenerates every `Cargo.toml` from the directories and contract; `target/` is ignored and never committed. `needs_target_env` is false; setup runs `cargo metadata --no-deps`.

Stubs use `unimplemented!()`; a valid stub failure is the marker, or for integration a build failure naming the missing crate. `parse_result` reads `cargo` error lines (`--message-format=json` or short format) as build errors and libtest's `test <name> ... ok/FAILED` lines as cases; `running 0 tests` is `NO_TESTS`. Test functions are `#[test] fn …`; traceability extracts those names.

Commands: build `cargo build --workspace --message-format=json`; tests `cargo test -p <crate> --test <crate>_test -- --test-threads=1` (integration test binary only, to avoid doc-test zero runs); lint `cargo fmt --all --check`. `check_syntax` uses the structural check with Rust lifetimes treated as non-literals. `platform_lint` rejects `iced`, `egui`, `gtk`, `slint` and similar crates for `any`/`linux`. Remote recipes are `cargo-build` and `cargo-test`.
