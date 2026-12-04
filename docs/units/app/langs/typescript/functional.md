+++
format_version = 1
id = "nai.app.langs.typescript"
parent = "nai.app.langs"
level = "component"
doc = "functional"
status = "unreviewed"
title = "TypeScript adapter"
code_paths = ["nai/langs/typescript.py", "nai/langs/knowledge/typescript/*.md"]
hashes = { code = "sha256:2780fdf2cd093594ef8c329451849d9bf1902d7b9ee52516ac63cf2f9c67ffc0", doc = "sha256:55b9e1fc311015d8abb524c5c08450efcc6d8c0a4a20ef06dbcb4a07b40f48e6" }
+++

# TypeScript adapter

The TypeScript adapter: Node projects built with `tsc`, tested with vitest, with the manifests it generates.

It places components in `src/<component>/index.ts` and tests in `tests/<component>.test.ts`, regenerates `package.json` and `tsconfig.json`, renders stubs that throw `new Error("not implemented")`, installs dependencies in the setup phase, and parses `tsc` and vitest JSON output. It rejects UI-framework imports in portable components.

## Requirements

None; TypeScript-specific behaviour lives in the adapter and is exercised by `tests/langs` and the TypeScript e2e fixture.
