+++
format_version = 1
id = "nai.app.langs.swift"
parent = "nai.app.langs"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:9d44222c7d7ec7513cdfdfb96079f5af728d22f4f9a33b5ae40ead5489012835", doc = "sha256:ed205bb4f040a87e4f1580d7b1c1878303e98e6f25c5aef81791c3f78ffde174" }
+++

# Swift adapter: design

Layout: `Sources/<Target>/<Target>.swift`, `Tests/<Target>Tests/<Target>Tests.swift`, and shared entities in `Sources/<Package>Core/Entities.swift`. `prepare_workspace` regenerates `Package.swift` from the contract and the existing targets; the model never edits it. The owner may supply an Xcode project under `external/` via `settings.swift.xcode_project`; it is snapshotted and never generated.

Stubs trap with `fatalError("not implemented")`, so `swift build` succeeds and `swift test` aborts with `Fatal error: not implemented`; `stub_failure_is_valid` accepts only that crash after a successful build. `parse_result` reads `error:` lines as build errors, extracts `Test Case '…' passed/failed`, and treats `Executed 0 tests` as `NO_TESTS`. `needs_target_env` is false; commands are `swift build` and `swift test --filter <Target>Tests`.

`platform_lint` rejects `SwiftUI`, `UIKit` and `AppKit` imports in `any`/`linux` components. `check_syntax` runs `swiftc -parse` only when a Swift toolchain is installed. Remote recipes are `swift-build` and `swift-test`, with `xcodebuild-test` on a macOS worker when an Xcode project is configured.
