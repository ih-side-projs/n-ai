+++
format_version = 1
id = "nai.app.langs.cfamily"
parent = "nai.app.langs"
level = "component"
doc = "functional"
status = "unreviewed"
title = "C and C++ adapters"
code_paths = ["nai/langs/_c_family.py", "nai/langs/knowledge/c/*.md", "nai/langs/knowledge/cpp/*.md", "nai/langs/vendor/*.h"]
hashes = { code = "sha256:41a07c0423ec8b2bd2772eacdb52d328344756adff32676b933136a57860d301", doc = "sha256:0adf395d377c865d7d66fbf114c32ce795d2e991bf3dd7c21f7fe9e770119a43" }
+++

# C and C++ adapters

The shared C and C++ adapter for CMake projects, including the vendored C/C++ test headers.

It places the public header in `include/<component>/`, the implementation in `src/<component>/`, tests in `tests/<component>/`, generates `CMakeLists.txt` and the vendored harness files, renders stubs that fail with "not implemented", and parses CMake/CTest/JUnit output. C++ uses the vendored doctest; C uses the vendored assertion harness. A mixed C/C++ workspace is rejected.

## Requirements

None; C and C++ behaviour lives in the adapter and is exercised by `tests/langs` and the C/C++ e2e fixtures.
