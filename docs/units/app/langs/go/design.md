+++
format_version = 1
id = "nai.app.langs.go"
parent = "nai.app.langs"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:e367c7a24522a37b2a91c562b5397cb767799f587ece1d550dc3badc7b918e81", doc = "sha256:39e1e7266b6a5ed693eaedecdae2f9bed3e88db0517ff554945faad05baa37d2" }
+++

# Go adapter: design

Layout: `internal/<package>/<package>.go`, tests in `<package>_test.go`, shared entities in `internal/entities/entities.go`. `prepare_workspace` regenerates `go.mod` from `settings.go.module` or the project name; `go.mod`, `go.sum`, entity files and tests are protected. `needs_target_env` is false; `setup_commands` runs `go mod tidy` without network.

Stubs panic with `panic("not implemented")`. `validate_stub` runs `go build ./...`. `parse_result` reads `go test -json` cases and error lines; only a test run can be `NO_TESTS`; `stub_failure_is_valid` accepts the panic marker after a successful build, or for integration a build failure naming the missing package.

Commands: build `go build ./...` plus `go vet ./...`; tests `go test -json -count=1 <package>`; lint `gofmt -l <targets>`. `env_overrides` sets `GOFLAGS=-mod=mod`, `GO111MODULE=on`, `CGO_ENABLED=0`. Tests are `Test<R1>_…` functions. `platform_lint` rejects Fyne, Qt and similar UI toolkits for `any`/`linux`. Remote recipes are `go-build` and `go-test`.
