# Neon query adapter contract

Run from the repository root on the Node version in `package.json`:

```sh
npm ci
npm run verify:neon-query
npm run build
npx vitest run services/api/tests/neon-adapter.test.ts
```

**Property.** For arbitrary runtime inputs `U` (URL), `T` (SQL text), and
`P` (parameter array), the adapter creates the Neon client with `U` and
invokes `query` exactly once per adapter call, preserving both arguments
by identity and in order. The adapter neither interpolates parameters into
SQL nor catches a driver failure.

**Method.** The checker reads the production adapter, checks its parsed return
shape, and accepts only the import and straight-line function specified by
the checked token sequence (ignoring comments and whitespace). Substituting
symbolic inputs reduces the accepted function to
`const q = neon(U); … await q.query(T, P)`; type annotations and the result
cast erase at runtime. Any different term is rejected rather than evaluated.
The verifier deliberately rejects even equivalent refactors outside this
small accepted grammar.

**Toolchain.** The build uses the TypeScript 7 CLI. The proof uses the separately
pinned `@typescript/typescript6` compatibility API: TypeScript 7.0 does not
provide the legacy JavaScript compiler API. Because the compatibility dependency can also place a TypeScript 6 binary
on npm's executable path, `npm run typecheck` invokes
`./node_modules/typescript/bin/tsc` directly; `npm run build` uses that script.
Confirm the pinned CLI with `node ./node_modules/typescript/bin/tsc --version`.
`npm test` runs the checker before
Vitest, so the existing CI catches parser or forwarding-contract regressions.

The routing check rejects a bare `tsc` in either `typecheck` or `build`.
Under standard npm script and Node path-resolution semantics, a different
`tsc` shim on PATH therefore cannot change the compiler selected by these
scripts (the lockfile and `npm ci` determine the installed package).

**Result.** The adapter satisfies the structural contract. All five forwarding
and two compiler-routing negative controls are rejected with TypeScript 7.0.2
installed for the build.
Using the TypeScript 7.0 package directly as the parser instead fails before
checking the source. The separate regression test uses the
pinned Neon driver with a stubbed HTTP transport to check query/body separation
and that the response is returned as rows.

**Limits.** This covers adapter forwarding, not the safety or correctness of
the SQL produced by its callers, serialization for every possible parameter
type, driver internals, or a real Neon endpoint. The structural result assumes
TypeScript compilation and the documented Neon `query` contract. No
production or live Neon traffic is required.
