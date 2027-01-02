"""Uninstalled bounded GitHub GET transport seam; no CLI, token lookup or scheduler."""
import http.client
import re
import ssl
import time
from urllib.parse import parse_qsl, urlsplit

HOST = "api.github.com"
VERSION = "2026-03-10"
MAX_RESPONSE = 2 * 1024 * 1024
MAX_TOTAL = 8 * 1024 * 1024
MAX_READS = 180
TIMEOUT = 10.0
TOTAL_TIME = 120.0
OID = r"[0-9a-f]{40}"
POS = r"[1-9][0-9]{0,8}"
BRANCH = "automation/contributors-readme"


class Hold(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Hold(reason)


def allowed_route(route, repo, base, files, sha):
    """Exact produced endpoint families and query keys, no arbitrary URL or encoded path."""
    need(type(route) is str and 0 < len(route) <= 2048 and route.isascii()
         and all(32 <= ord(c) < 127 for c in route)
         and not any(c in route for c in ("%","\\","#"," ","\r","\n","\t")), "route")
    u = urlsplit(route)
    need(not u.scheme and not u.netloc and not u.fragment, "route")
    root = "/repos/" + repo
    need(u.path == root or u.path.startswith(root + "/"), "route")
    tail = u.path[len(root):]
    if tail in ("", "/git/ref/heads/"+base, "/git/ref/heads/"+BRANCH,
                "/git/matching-refs/heads/"+base, "/git/matching-refs/heads/"+BRANCH):
        need(not u.query, "route_query")
        return
    if re.fullmatch(r"/git/(?:commits|trees)/"+OID, tail):
        need(not u.query and (not tail.startswith("/git/commits/") or tail.endswith("/"+sha)), "route_query")
        return
    if tail in ("/contents/"+f for f in files):
        need(u.query == "ref="+sha, "route_query")
        return
    if re.fullmatch(r"/pulls/"+POS, tail):
        need(not u.query, "route_query")
        return
    pairs = parse_qsl(u.query, keep_blank_values=True, strict_parsing=True)
    q = dict(pairs)
    need(len(q)==len(pairs) and q.get("per_page")=="100"
         and re.fullmatch(POS,q.get("page","")) is not None and int(q["page"])<=20, "route_query")
    if tail == "/pulls":
        need(set(q)=={"state","base","sort","direction","per_page","page"} and q["state"] in ("open","closed")
             and q["base"]==base and q["sort"]=="created" and q["direction"]=="asc","route_query")
    else:
        need(re.fullmatch(r"/pulls/"+POS+r"/files",tail) is not None and set(q)=={"per_page","page"},
             "route_query")


def header(headers, name, limit, required=False):
    values = [v for k,v in headers if k.lower()==name]
    need(len(values)<=1 and (not required or bool(values)), "header")
    if not values:
        return ""
    v=values[0]
    need(type(v) is str and len(v)<=limit and v.isascii() and "\r" not in v and "\n" not in v, "header")
    return v


def tls_context():
    # create_default_context honors ambient SSLKEYLOGFILE and may create a
    # key log before a caller can reset it. Construct explicitly instead.
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    need(context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname
         and context.keylog_filename is None,"tls_context")
    return context


class HttpsGet:
    """Fixed-origin HTTPS only; explicit external token, no ambient auth or redirects.

    No live entry point. Standard-library socket/DNS timeouts are not a hard
    process deadline; an independently enforced future runner timeout is required.
    """
    def __init__(self, token, ns, scope):
        need(type(token) is str and re.fullmatch(r"[A-Za-z0-9_.-]{1,4096}",token) is not None, "token")
        repo,rid,base,fork,files,sha=validated_scope(ns,scope)
        need(repo != "altsun/phi-calculator", "phi_live_disabled")
        self._token=token
        self._scope=(repo,base,files,sha)

    def _validate_route(self, route):
        allowed_route(route,*self._scope)

    def __call__(self, route, timeout, cap):
        self._validate_route(route)
        need(type(timeout) is float and 0 < timeout <= TIMEOUT and type(cap) is int and 0 < cap <= MAX_RESPONSE, "wire_budget")
        deadline=time.monotonic()+timeout
        conn=http.client.HTTPSConnection(HOST,443,timeout=timeout,context=tls_context())
        try:
            conn.request("GET",route,headers={"Authorization":"Bearer "+self._token,
                "Accept":"application/vnd.github+json","X-GitHub-Api-Version":VERSION,
                "User-Agent":"agent-ops-contributors-reader","Accept-Encoding":"identity",
                "Connection":"close"})
            response=conn.getresponse()
            # Never follow Location, switch origin, or retry any status.
            headers=response.getheaders()
            raw=bytearray()
            while True:
                left=deadline-time.monotonic()
                need(left>0,"timeout")
                # read1 avoids a sequence of many blocking reads on chunked input.
                if conn.sock is not None:
                    conn.sock.settimeout(left)
                chunk=response.read1(min(65536,cap+1-len(raw)))
                if not chunk:
                    break
                raw.extend(chunk)
                need(len(raw)<=cap,"response_size")
            need(time.monotonic()<=deadline,"timeout")
            return response.status,headers,bytes(raw)
        finally:
            conn.close()


def validated_scope(ns,scope):
    repo=scope.get("repository") if type(scope) is dict else None
    need(type(repo) is str and repo in ("altsun/forklens","altsun/manga-reader","altsun/relationships","altsun/dependency-updater","altsun/phi-calculator"),
         "scope")
    rid,base,fork,files=ns["REPOS"][repo]
    need(set(scope)=={"repository","repository_id","owner_id","ref","sha","event"}
         and type(scope["repository_id"]) is int and scope["repository_id"]==rid
         and type(scope["owner_id"]) is int and scope["owner_id"]==ns["OWNER_ID"]
         and scope["ref"]=="refs/heads/"+base and ns["oid"](scope["sha"])
         and scope["event"] in ("schedule","workflow_dispatch")
         and (repo != "altsun/phi-calculator" or scope["event"] == "workflow_dispatch"), "scope")
    return repo,rid,base,fork,files,scope["sha"]


class BoundedReads:
    """Reader over explicit exchange seam; never logs or retains raw transcript."""
    def __init__(self, ns, scope, exchange, *, synthetic=False, clock=time.monotonic):
        repo,rid,base,fork,files,sha=validated_scope(ns,scope)
        need(type(synthetic) is bool,"scope")
        need(repo != "altsun/phi-calculator" or synthetic, "phi_live_disabled")
        self.ns,self.repo,self.base,self.files,self.sha=ns,repo,base,files,scope["sha"]
        self.rid,self.fork,self.exchange,self.synthetic=rid,fork,exchange,synthetic
        self.clock,self.started=clock,clock()
        self.count=self.bytes=0
        self._metadata=None
        self._failed=False

    def request(self, route, method="GET", body=None, missing=False):
        try:
            return self._request(route,method,body,missing)
        except Exception:
            self._failed=True
            # Do not expose provider content, credentials, paths, or exception strings.
            raise Hold("reader_hold") from None

    def _validate_route(self, route):
        allowed_route(route,self.repo,self.base,self.files,self.sha)

    def _request(self, route, method, body, missing):
        need(not self._failed and method=="GET" and body is None and type(missing) is bool,"method")
        self._validate_route(route)
        root="/repos/"+self.repo
        need(not missing or route==root+"/git/ref/heads/"+BRANCH,"missing_scope")
        need(self._metadata is not None or route==root,"initial_identity")
        left=TOTAL_TIME-(self.clock()-self.started)
        cap=min(MAX_RESPONSE,MAX_TOTAL-self.bytes)
        need(self.count<MAX_READS and left>0 and cap>0,"budget")
        self.count+=1
        started=self.clock()
        status,headers,raw=self.exchange(route,float(min(TIMEOUT,left)),cap)
        need(self.clock()-started<=min(TIMEOUT,left) and self.clock()-self.started<=TOTAL_TIME,"timeout")
        need(type(status) is int and status in (200,404) and type(raw) is bytes and 0<len(raw)<=cap,"response")
        self.bytes+=len(raw)
        need(type(headers) is list and len(headers)<=100 and sum(len(k)+len(v) for k,v in headers)<=65536,"headers")
        need(not header(headers,"location",2048) and not header(headers,"retry-after",32),"redirect")
        need(header(headers,"content-encoding",32) in ("","identity"),"encoding")
        ct=header(headers,"content-type",128,True).lower()
        need(ct in ("application/json","application/json; charset=utf-8","application/vnd.github+json"),"content_type")
        cl=header(headers,"content-length",32)
        te=header(headers,"transfer-encoding",32).lower()
        need((cl.isdigit() and int(cl)==len(raw) and not te) or (not cl and te=="chunked"),"framing")
        link=header(headers,"link",16384)
        need(not link or "?" in route and "/pulls" in route,"link_scope")
        obj=self.ns["exact_json"](raw)
        if status==404:
            # GitHub 404 does not prove absence with unknown authorization.
            # Live 404 admission remains HOLD until independent provider proof.
            need(self.synthetic and missing and not link and type(obj) is dict and obj.get("message")=="Not Found","missing")
            return None,""
        if route==root:
            need(type(obj) is dict and obj.get("full_name")==self.repo and type(obj.get("id")) is int and obj["id"]==self.rid
                 and obj.get("private") is False and obj.get("archived") is False and obj.get("disabled") is False
                 and obj.get("default_branch")==self.base and obj.get("fork") is self.fork
                 and type(obj.get("owner")) is dict and type(obj["owner"].get("id")) is int
                 and obj["owner"]["id"]==self.ns["OWNER_ID"],"identity")
            identity=(obj["id"],obj["owner"]["id"],obj["default_branch"],obj["fork"],obj["private"],obj["archived"],obj["disabled"])
            need(self._metadata is None or identity==self._metadata,"identity_drift")
            self._metadata=identity
        return obj,link

    def finish(self):
        # Re-read identity after complete shared planner observation.
        self.request("/repos/"+self.repo)
        need(self.ns["current"](self,self.repo,self.base)==self.sha,"base_drift")


def preview(planner, ns, scope, exchange, *, clock=time.monotonic):
    """Synthetic fixture-only entry; no real token or adapter accepted here.

    The exchange is trusted injected test code, not an untrusted plugin sandbox.
    External caller authority is not established by matching this scope.
    """
    need(not isinstance(exchange,HttpsGet),"live_disabled")
    api=BoundedReads(ns,scope,exchange,synthetic=True,clock=clock)
    repo=api.repo
    rid,base,fork,files=ns["REPOS"][repo]
    return planner.plan_from_reader(ns,repo,rid,base,fork,files,api.sha,api,
                                    evidence="SYNTHETIC_TRANSPORT_ONLY")
