# Deployment boundary

`compose.yaml` starts only a dedicated local PostgreSQL 17.4 test service on
127.0.0.1:55432. Its password is public synthetic development configuration.

The Worker entrypoint is services/api/src/index.ts and wrangler.jsonc is a template.
No production deployment, resource creation, secret upload, global hook or Windows
scheduled task was performed. Build uses esbuild and precompiled schema validators;
Neon HTTP conformance is unverified without an authorized staging database.

Before authorized M3 staging: provision one Neon database, apply tested migrations
using a migration role, create a restricted runtime role, configure DATABASE_URL
and TOKEN_REGISTRY as Worker secrets, verify actual Neon HTTP commit/replay/conflict
and scope behavior, then document the tested frontend/adapter versions. Import only
verified prices; never use the synthetic registry or test seed outside isolated tests.
Before native use complete M2 trust and token-mapping gates. Production deploy and
machine-wide installation still require explicit user permission.
