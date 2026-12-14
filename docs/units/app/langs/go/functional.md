+++
format_version = 1
id = "nai.app.langs.go"
parent = "nai.app.langs"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Go adapter"
code_paths = ["nai/langs/golang.py", "nai/langs/knowledge/go/*.md"]
hashes = { code = "sha256:e367c7a24522a37b2a91c562b5397cb767799f587ece1d550dc3badc7b918e81", doc = "sha256:187233ab91e3099e4517a5913241ca4ebfcf631b9407859a807504cfdf2c000e" }
+++

# Go adapter

The Go adapter for modules built with `go build`/`go vet` and tested with `go test`, including the generated `go.mod` it owns.

It places components in `internal/<package>/` with tests alongside, shared entities in `internal/entities/`, regenerates `go.mod`, renders panicking stubs, and parses `go test -json` and compiler output. It formats through `gofmt` and rejects UI-toolkit imports in portable components.

## Requirements

None; Go-specific behaviour lives in the adapter and is exercised by `tests/langs` and the Go e2e fixture.
