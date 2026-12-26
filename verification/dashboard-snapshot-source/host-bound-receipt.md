# Snapshot source hostname cap (L3)

The function parses a locally supplied operator configuration; do not read actual
environment variables or use a real database. The accepted ASCII hostname grammar
has label length <=63 and now an explicit total presentation length <=253 before
the regex. DNS wire length includes one length byte per label and the root byte;
see RFC 1035 section 2.3.4 (https://www.rfc-editor.org/rfc/rfc1035.html#section-2.3.4).
For the accepted ASCII labels, wire length = presentation length + 2.
This does not bound the whole URL parser, prove all regex-engine complexity,
validate real credentials or establish production database authorization.

Run from the isolated checkout:

```sh
node verification/dashboard-snapshot-source/host-bound-check.mjs
node --import tsx verification/dashboard-snapshot-source/listener-check.mjs
```

The first checker extracts the exact source function, strips its TypeScript syntax
using Node 24, and invokes it with synthetic URL strings only; no module-level
listener, keyring or connection is started. It checks exact source SHA, reconstructs
the baseline by inverse single-line projection and independently derives expected
results from DNS label and wire-length arithmetic, not the implementation regex.
The synthetic cases include successful 253-character and refused 254-character
hostnames; removing the guard reproduces the prior accepted over-limit input.
Explicit runtime TLS/connection limit fields of admitted configurations are checked.
Node 24.22.3 network-none container: 1406/1406 cases, 654 accepted and 752 rejected;
baseline accepts 21 over-limit cases, no other oracle difference. This is bounded
behavioral evidence plus the arithmetic proof of the accepted hostname cap.
Original listener integration uses fake adapters and synthetic data only.

Native Windows 24.22.3 regression: two exact isolated source projections, 67 locked
cache archives (2,123 archived files), fresh process directories and no real
configuration. Existing listener before/after exit 0, byte-identical stdout
(SHA-256 eeb775f120ba30f354af1ea783c3d7bf579087fa1199dbe4b989581d0dba26e5)
and empty stderr. 3,744 route cases, 6 rejected route/admission mutants, 7
independent mock transaction traces; the added 253/254 case is in the ordinary
listener test. See host-bound-native-regression.json. No actual listener or
database connection was started.
