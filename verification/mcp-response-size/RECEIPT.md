# Corrected native execution receipt
Date: 2026-12-28 local Vietnam time.
Exact audit source: Agent Ops main 3881e4dda8e16dbbb170b177ffebbab5d755b4e4 tree e4f39a7125197bfd407186b39deb32a1a75df267.
Prior candidate 5312e9b9c5095e285c8699dc808802ef2466dfee retained its original receipt in Git history. Independent review found Python rejected integral floating representations admitted by JS. This correction defines the exact canonical post-parse integral-number contract, not lexical JSON precision. No production code or provider integration.

Native Windows, Node v26.13.0, Python 3.12.0. Commands run from isolated verification directory with these exact script bytes:

node .\check-mcp-size.cjs
{"syntheticOnly":true,"scalarWorlds":87,"sharedJSONWorlds":42,"known":18,"fp":0,"fn":0,"wrong":0,"scalarMutants":8,"unicodeCases":8,"loneSurrogateRefused":true,"aggregateBatches":6,"aggregateMutants":5,"providerCalls":0}
node_exit=0

python -I -B .\check-mcp-size.py
{"synthetic_scalar_worlds": 84, "shared_json_worlds": 42, "legacy_representation_control": true, "canonical_integer_controls": 2, "exact_mismatches": 0, "known": 18, "aggregate_batches": 6, "utf8_literal_cases": 8, "lone_surrogate_refused": true, "actual_provider_calls": 0, "filesystem_writes": 0}
python_exit=0

python -I -B -O .\check-mcp-size.py
Verification requires assertions (no -O)
optimized_exit=1

SHA-256:
F869E7F17DA49A6333717B167C499B34A0B4ED4FAC46D29BDC99F5EE24E7C708  check-mcp-size.cjs
E9071E98CF94DA4B42A0C63C13576BDA2FCC8C66E5F5941B5F3B17D0C4A79D14  check-mcp-size.py
ECD1F6AF2FF5EF6058635F0E93D715D75A2E26165CDFE9686BCE4925EF9532AB  README.md
8B1494044AB839DC06A2137AEFD2D38B6A96398C9A0831561B5593B3B02E367D  SPEC.md

These are bounded synthetic model checks, not actual provider integration proof. The shared JSON boundary tests corroborate matching post-parse expectations across both runtimes in the stated literal cases only. Already-rounded parsed scalars cannot prove original wire precision. No actual MCP/Codex/Vercel telemetry, transport, token or billing attribution, raw user/provider data, production changes, scan, CI dispatch or deployment. Scripts did not write files. Existing #151 and application files remain untouched.
