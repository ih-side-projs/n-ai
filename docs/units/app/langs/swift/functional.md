+++
format_version = 1
id = "nai.app.langs.swift"
parent = "nai.app.langs"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Swift adapter"
code_paths = ["nai/langs/swift.py", "nai/langs/knowledge/swift/*.md"]
hashes = { code = "sha256:9d44222c7d7ec7513cdfdfb96079f5af728d22f4f9a33b5ae40ead5489012835", doc = "sha256:9c95cc2d111b0bdbffd9478b633347e44efa85ddfc94f272637322d5d4657edb" }
+++

# Swift adapter

The Swift adapter for SwiftPM packages tested with XCTest, including the deterministic `Package.swift` it regenerates.

It places each component in `Sources/<Target>/` and its tests in `Tests/<Target>Tests/`, renders stubs that trap with `fatalError("not implemented")`, generates `Package.swift` from the frozen contract and the targets on disk, and parses `swift build`/`swift test` output. It uses the host toolchain rather than a pinned virtualenv and rejects UI-framework imports in portable components.

## Requirements

None; Swift-specific behaviour lives in the adapter and is exercised by `tests/langs` and the Swift e2e fixture.
