+++
format_version = 1
id = "nai.app.langs.typescript"
parent = "nai.app.langs"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:2780fdf2cd093594ef8c329451849d9bf1902d7b9ee52516ac63cf2f9c67ffc0", doc = "sha256:3f682b7f91576b1a4e36222a7ead4091c38670fa0a72edc0f08a8bad64b8754f" }
+++

# TypeScript adapter: design

Layout: `src/<component>/index.ts`, `tests/<component>.test.ts`, shared entities in `src/entities.ts`. `prepare_workspace` regenerates `package.json` and `tsconfig.json`; both are protected, as are lockfiles and `src/entities.ts`. `needs_target_env` is false; dependencies come from `npm` in the setup phase (`npm ci` with a lockfile, else `npm install`). `validate_stub` installs when `node_modules` is absent, then runs `npx --no-install tsc --noEmit`.

Stubs throw `new Error("not implemented")`; a valid stub failure is the marker throw, or for integration a build failure naming the missing wiring module (`_common.integration_build_failure`). `parse_result` extracts vitest's JSON payload, counts zero tests only for test runs, and treats `tsc` diagnostics without cases as build errors. Test functions are `it("R1_…")`/`test("R1_…")` names; traceability reads those.

Commands are `npx --no-install tsc --noEmit` for build, `npx --no-install vitest run --reporter=json` for tests, and no separate linter. `platform_lint` rejects `react`, `react-dom`, `react-native` and `expo` imports in `any`/`linux` components. Remote recipes are `npm-build` and `npm-test`. `extract_signatures` returns only exported declarations.
