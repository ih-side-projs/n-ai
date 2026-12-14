+++
format_version = 1
id = "nai.app.langs.cfamily"
parent = "nai.app.langs"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:41a07c0423ec8b2bd2772eacdb52d328344756adff32676b933136a57860d301", doc = "sha256:20d127c037a9ff37917a60bcb5bbb0e9242c1b482153df0a2026f8168d209af5" }
+++

# C and C++ adapters: design

`CFamilyAdapter` holds all shared logic; `CAdapter` and `CppAdapter` set the extension, standard, CMake language and test framework. Layout: `include/<component>/<component>.h`, `include/entities/entities.h`, `src/<component>/<component>.c|cpp`, `tests/<component>/<component>_test.c|cpp`. `prepare_workspace` copies `nai_assert.h`, `nai_runtime.h` and `doctest.h` from `nai/langs/vendor`, writes the doctest main for C++, generates integration headers and rewrites `CMakeLists.txt` from the files on disk; it rejects a workspace that mixes C and C++.

Stubs return/abort with "not implemented"; a valid stub failure is the marker after a successful build, or for integration a build failure naming the missing header. `parse_result` prefers JUnit XML (`<testcase>`), then CTest's `Test #N: name ... Passed`, and reports compiler/linker errors and sanitizer output.

Commands: setup configures an out-of-tree `build/` with the host generator (Ninja preferred); build is `cmake --build build`; tests are `ctest --build-and-test` running the component test binary directly so JUnit XML reaches stdout; lint is `clang-format --dry-run --Werror` when installed. Tests are `TEST_CASE("…")` or `nai_case("…")`. `platform_lint` rejects Apple-only framework includes in `any`/`linux` components. Remote recipes are `cmake-build` and `ctest`.
