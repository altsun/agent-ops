# ADR 001: local cost slice and integration gates

Accepted 2026-11-08.

1. Python desktop client, TypeScript Worker API, PostgreSQL server-owned cost.
   Local development uses `pg` TCP; production uses `@neondatabase/serverless`
   HTTP. Both execute the same parameterized SQL function. A single SQL function
   makes each ingest batch atomic and fits Neon non-interactive transactions.
   [Neon driver docs](https://neon.com/docs/serverless/serverless-driver) were fetched
   on 2026-11-08. No second Python backend or SQLite central reporting substitute.
2. Canonical wire authority is the committed JSON Schemas. AJV standalone CommonJS
   validators are generated before TypeScript build and bundled into the Worker;
   no runtime code generation. Python uses the same schemas with format checking.
   Cross-field token subset constraints are mirrored semantic checks and tested.
   No generated independent DTO definitions exist to drift. The authoring helper
   `scripts/define-contract.py` reproduces the initial schemas/fixture only.
3. Native payload common fields have documentation, but inner token_usage fields
   have no verified fixture here. Preserve null usage; keep M2 gate open rather
   than fabricate an adapter mapping. Canonical test capture is test-only.
4. Use SQLite rollback journal, not WAL, until patched runtimes are allowlisted.
   [SQLite WAL docs](https://www.sqlite.org/wal.html), fetched 2026-11-08, describe
   same-host requirements and WAL-reset patch concerns. FULL sync, short lock
   timeout and fsynced same-directory spool rename preserve durable events.
   Atomic rename/fsync cannot promise survival of every hardware/power failure.
5. Price selection is exact provider/model, text/default tier and half-open effective
   interval. Synthetic example prices are usable only when the API is configured
   with ENVIRONMENT=test. Production requires verified versions and explicit
   equivalent_verified for subscription API-equivalent mapping. No automatic seed
   or price scrape. Service tiers, modalities/tool fees and alias mapping need
   supported contracts before inclusion; M1 does not claim coverage of them.
6. Initial evaluations are stored revisions, not dynamic price views; current view
   selects one revision. Audited reprice operations/import administration are M5,
   not an unimplemented CLI command advertised as available.
7. Device-bound hashed opaque token registry authenticates before DB access.
   Only projects:register can bootstrap a project. Local test registry contains
   deliberately public synthetic tokens; production provisioning is M3.
8. No global hooks/tasks/production deploy occur in M0/M1. A separate fail-open
   receiver and leased sync entrypoint preserve automatic collection architecture;
   manual daily collection is not introduced. Future scheduler invokes the worker.
