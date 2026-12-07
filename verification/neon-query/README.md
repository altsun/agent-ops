# Neon query adapter contract

Run from the repository root on the Node version in `package.json`:

```sh
npm ci
node verification/neon-query/check.mjs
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

**Result.** The adapter satisfies the structural contract and all five
negative controls are rejected. The separate regression test uses the
pinned Neon driver with a stubbed HTTP transport to check query/body separation
and that the response is returned as rows.

**Limits.** This covers adapter forwarding, not the safety or correctness of
the SQL produced by its callers, serialization for every possible parameter
type, driver internals, or a real Neon endpoint. The structural result assumes
TypeScript compilation and the documented Neon `query` contract. No
production or live Neon traffic is required.
