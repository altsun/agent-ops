# DSH owner-origin admission (L3 bounded verification)

Property: the token-bearing URL advertised by the launched DSH process is admitted only for the selected literal IP or the two literal loopback addresses, with the requested fixed port (or a valid advertised port for `--port 0`), one nonempty token and no fragment or embedded credentials. Prepared owner-login URL must preserve its parsed origin; only same-scheme, same-address, same-port redirects are followed (up to five). RPC redirects are refused. Raw HTTP(S) URL spans (including encoded query-key spellings and rejected URLs) are removed from diagnostic tails before truncation. Mock requests prove the request boundary; they never contact a server.

## Reproduce (repository root)

Obtain the exact prior source as raw bytes (example in Bash):
```sh
git show edba19be4de5a952579f4004f98d87ca7433aa60:src/agentops/dsh_connect.py > /tmp/dsh-owner-origin-before.py
python -B verification/dsh-owner-origin/check.py /tmp/dsh-owner-origin-before.py
python -B -O verification/dsh-owner-origin/check.py /tmp/dsh-owner-origin-before.py
python -m pytest -p no:cacheprovider -q tests/test_dsh_qr.py
```
On Windows use a temporary file via Python subprocess stdout bytes or a byte-preserving shell. The verifier requires the exact prior and candidate source SHA256; refuses wrong inputs and checks that the two launch-construction functions' ASTs remain identical. The earlier shell-wrapper proof is intentionally historical and reproducible against its originally bound source; its receipt is not changed.

Independent oracle: finite product of preclassified fixture labels, not a repetition of the parser; HTTPX MockTransport records attempted requests and cookie continuity. 4,800 URL admission cases (48 accepted, 4,752 refused), 159 redirect routes (16 successful, 143 refused), zero mismatches. RPC refusal observed using a redirect-enabled client. Two prepared-origin mismatch controls, one malformed redirect control, and 32 diagnostic admission/redaction states execute the actual source. Eight source mutations (host, port, token, redirect, redirect budget, RPC redirect, initial normalization, log redaction) detected. Normal and optimized runs match; the verifier uses explicit exceptions, not Python asserts. Targeted Linux tests 61/61 passed. Native Windows Python 3.12.0/httpx 0.28.1 and Linux Python 3.12.16/httpx 0.29.0 both passed the formal verifier; native full regression was not run because local typer is missing. Hosted Windows CI is still required on the exact patch.

Limits: synthetic URL grammar and mock transport, no real DSH process, key, token, account, DNS, sockets or production. Selected IP is operator-supplied, not proven to belong to the machine. Dynamic port admission does not prove socket ownership. HTTP/plain local transport and local service authentication remain separate concerns; this does not prove endpoint trust or every URL syntax. Arbitrary non-URL secret text is outside the redaction claim. No blanket security gate claim.
