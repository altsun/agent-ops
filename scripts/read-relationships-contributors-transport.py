"""Fixed Relationships-only bounded read adapter; no generic selector or CLI."""
import ast
import hashlib
import re
from urllib.parse import parse_qsl

REPO = "altsun/relationships"
RID = 1234370048
PREFIX = "/repos/" + REPO + "/compare/"
OID = r"[0-9a-f]{40}"


class Hold(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Hold(reason)


def fixed_scope(transport, ns, scope):
    repo, rid, base, fork, files, sha = transport.validated_scope(ns, scope)
    need(repo == REPO and rid == RID and base == "main" and fork is False
         and files == ("README.md",) and scope["event"] == "workflow_dispatch",
         "fixed_scope")
    return sha


CLOSED_QUERY = {"state": "closed", "base": "main", "sort": "created", "direction": "asc"}
CLOSED_PREFIX = "/repos/" + REPO + "/pulls?state=closed&base=main&sort=created&direction=asc&per_page=50&page="
PINNED_PAGER_SOURCE = "a36d264a58cfb8f33610bed376a641c63ffcecb1789e3692036e12f7f6b16799"


def closed_route(route):
    """Recognize only the fixed closed-listing family, refuse its old width."""
    prefix = "/repos/" + REPO + "/pulls?"
    if type(route) is not str or not route.startswith(prefix):
        return False
    # Preserve the original transport's pre-parse lexical and size guard.
    need(0 < len(route) <= 2048 and route.isascii()
         and all(32 <= ord(c) < 127 for c in route)
         and not any(c in route for c in ("%", chr(92), "#", " ")), "closed_route")
    try:
        pairs = parse_qsl(route[len(prefix):], keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise Hold("closed_route") from None
    if ("state", "closed") not in pairs:
        return False
    need(re.fullmatch(re.escape(CLOSED_PREFIX) + r"(?:[1-9]|1[0-9]|20)", route) is not None,
         "closed_route")
    return True


def relationships_pages(ns, raw):
    """Specialize only the existing exact pinned pager's three width literals.

    Keep the canonical pure namespace and source unchanged. A future pager
    revision must be explicitly reviewed; never infer a replacement from
    unknown source or translate a provider's raw pagination links.
    """
    need(type(raw) is bytes and hashlib.sha256(raw).hexdigest() == PINNED_PAGER_SOURCE,
         "closed_pager_pin")
    marker = "          python3 - <<'PY'\n"
    text = raw.decode("utf-8")
    need(text.count(marker) == 1, "closed_pager_shape")
    lines = text.split(marker)[1].splitlines()
    need(lines[-1] == "          PY" and all(not line or line.startswith("          ")
                                            for line in lines[:-1]), "closed_pager_shape")
    body = "\n".join(line[10:] if line else "" for line in lines[:-1])
    parsed = ast.parse(body)
    matches = [node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name == "pages"]
    need(len(matches) == 1, "closed_pager_shape")
    source = ast.get_source_segment(body, matches[0])
    need(type(source) is str, "closed_pager_shape")
    for old, new in (('"per_page": "100"', '"per_page": "50"'),
                     ('len(values) <= 100', 'len(values) <= 50'),
                     ('len(values) < 100', 'len(values) < 50')):
        need(source.count(old) == 1, "closed_pager_shape")
        source = source.replace(old, new, 1)
    # All other pinned pager logic (including raw Link relations, terminal
    # checks and page cap) executes unchanged in a separate pure namespace.
    specialized = dict(ns)
    exec(compile(source, "<fixed Relationships closed pager>", "exec"), specialized)
    closed, original = specialized["pages"], ns["pages"]

    def pages(api, repo, identity, suffix, params):
        need(repo == REPO and type(identity) is int and identity == RID,
             "closed_pager_scope")
        if suffix == "pulls" and type(params) is dict and params.get("state") == "closed":
            need(params == CLOSED_QUERY, "closed_pager_scope")
            return closed(api, repo, identity, suffix, params)
        return original(api, repo, identity, suffix, params)

    result = dict(ns)
    result["pages"] = pages
    return result

class CompareGate:
    """Only the fixed verified-open-scope routine may arm a single exact GET.

    Trusted local code boundary, not an external plugin/caller sandbox.
    Separate reader and HTTPS checks consume the two ordered stages.
    """

    def __init__(self, current):
        self.current = current
        self.pending = None
        self.used = set()
        self.phase = 0

    def arm(self, expected, route):
        need(type(expected) is tuple and len(expected) == 8
             and type(expected[5]) is int and expected[5] == RID
             and expected[6] == "main"
             and type(expected[4]) is str and re.fullmatch(OID, expected[4])
             and type(expected[7]) is str and re.fullmatch(OID, expected[7])
             and expected[7] not in (self.current, expected[4])
             and expected[4] != self.current, "compare_binding")
        exact = PREFIX + self.current + "..." + expected[4] + "?per_page=100&page=1"
        need(self.pending is None and self.phase == 0 and route == exact
             and exact not in self.used, "compare_once")
        self.pending = exact
        self.used.add(exact)

    def consume(self, route, phase):
        need(self.pending == route and self.phase == phase, "compare_route")
        self.phase += 1

    def clear(self):
        self.pending = None
        self.phase = 0


def https(transport, token, ns, scope):
    current = fixed_scope(transport, ns, scope)

    class FixedHttps(transport.HttpsGet):
        def __init__(self):
            super().__init__(token, ns, scope)
            self.gate = CompareGate(current)

        def _validate_route(self, route):
            if type(route) is str and route.startswith(PREFIX):
                self.gate.consume(route, 1)
            elif not closed_route(route):
                super()._validate_route(route)

    return FixedHttps()


def reader(transport, ns, scope, exchange, open_scope, *, synthetic):
    current = fixed_scope(transport, ns, scope)
    # A synthetic exchange has its own gate for the reader stage; the actual
    # worker uses the fixed HTTPS adapter, whose wire gate is also mandatory.
    if synthetic:
        gate = CompareGate(current)
    else:
        need(isinstance(exchange, transport.HttpsGet)
             and type(getattr(exchange, "gate", None)) is CompareGate
             and exchange.gate.current == current, "fixed_exchange")
        gate = exchange.gate

    class FixedReads(transport.BoundedReads):
        detail = None

        def request(self, route, method="GET", body=None, missing=False):
            value, link = super().request(route, method, body, missing)
            if re.fullmatch(r"/repos/altsun/relationships/pulls/[1-9][0-9]{0,8}", route):
                self.detail = (route, value, link)
            return value, link

        def _validate_route(self, route):
            if type(route) is str and route.startswith(PREFIX):
                gate.consume(route, 0)
            elif not closed_route(route):
                super()._validate_route(route)

        def compare_verified(self, expected, route):
            # The fixed open-scope module calls only after list/detail identity
            # and separate fully paginated PR path count/scope validation.
            try:
                need(self.detail is not None and type(expected) is tuple
                     and len(expected) == 8, "compare_detail")
                detail_route, detail, detail_link = self.detail
                need(not detail_link and detail_route == "/repos/" + REPO + "/pulls/" + str(expected[1])
                     and open_scope.stable_identity(ns, detail) == expected,
                     "compare_detail")
                self.detail = None
                gate.arm(expected, route)
                value, link = self.request(route)
                need(gate.phase == (1 if synthetic else 2) and not link,
                     "compare_complete")
                return value, link
            except Exception:
                self._failed = True
                raise Hold("compare_hold") from None
            finally:
                gate.clear()

    return FixedReads(ns, scope, exchange, synthetic=synthetic)
