"""Independent, entirely fictional Relationships CI transcript and README."""
import base64
import copy
import hashlib
import json
from urllib.parse import urlencode

REPO = "altsun/relationships"
RID = 1234370048
START = b"<!-- agent-ops:contributors:start -->"
END = b"<!-- agent-ops:contributors:end -->"
RAW = (b"# Fictional Project\n\n## Contributors\n\n"
       b"- [@FixtureHistory](https://github.com/FixtureHistory)\n\n"
       b"<!-- agent-ops:contributors:acknowledged-ids=9000000001 -->\n"
       + START + b"\n" + END + b"\n\n## Contributing and license\n\nFictional.\n")
NEW_LINE = (b"- [@FixtureNew](https://github.com/FixtureNew) "
            b"([#999](https://github.com/altsun/relationships/pull/999)) "
            b"<!-- contributor-id:9000000002 -->")


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def row(n, uid, login):
    return {"id": 9000010000+n, "number": n, "state": "closed",
            "base": {"ref": "main", "repo": {"id": RID}},
            "merged_at": "2026-01-01T00:00:00Z",
            "user": {"id": uid, "login": login, "type": "User"}}


def fixture(raw, *, new=False, branch=False, competing=False):
    sha = "a"*40
    tree = "b"*40
    root = "/repos/" + REPO
    meta = {"full_name": REPO, "id": RID, "owner": {"id": 23631165},
            "private": False, "archived": False, "disabled": False,
            "fork": False, "default_branch": "main"}
    ref = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": sha}}
    def match(name, node):
        return {"ref": "refs/heads/"+name, "node_id": node,
                "url": "https://api.github.com/repos/"+REPO+"/git/refs/heads/"+name,
                "object": {"type": "commit", "sha": sha,
                           "url": "https://api.github.com/repos/"+REPO+"/git/commits/"+sha}}
    target = "automation/contributors-readme"
    rows = [row(1,23631165,"FixtureOwner"),row(2,9000000001,"FixtureHistory")]
    if new:
        rows.append(row(999,9000000002,"FixtureNew"))
    entries = []
    def add(route, value):
        entries.append((root+route,copy.deepcopy(value)))
    def pulls(state):
        return "/pulls?"+urlencode({"state":state,"base":"main","sort":"created",
                                    "direction":"asc","per_page":"100","page":"1"})
    add("",meta)
    add("/git/ref/heads/main",ref)
    add(pulls("closed"),rows)
    add(pulls("closed"),rows)
    add("/git/commits/"+sha,{"sha":sha,"tree":{"sha":tree}})
    add("/git/trees/"+tree,{"sha":tree,"truncated":False,
                           "tree":[{"path":"README.md","type":"blob","mode":"100644","sha":blob(raw)}]})
    add("/contents/README.md?ref="+sha,{"type":"file","path":"README.md","encoding":"base64",
                                      "sha":blob(raw),"size":len(raw),"content":base64.b64encode(raw).decode()})
    add("/git/ref/heads/main",ref)
    if new:
        open_row={"id":901,"number":1000,"state":"open",
                  "head":{"ref":target,"sha":"c"*40,"repo":{"id":RID}},
                  "base":{"ref":"main","sha":sha,"repo":{"id":RID}}}
        add(pulls("open"),[open_row] if competing else [])
        add("/git/matching-refs/heads/main",[match("main","fixture_main")])
        add("/git/matching-refs/heads/"+target,[match(target,"fixture_target")] if branch else [])
        add("/git/matching-refs/heads/"+target,[match(target,"fixture_target")] if branch else [])
        add("/git/matching-refs/heads/main",[match("main","fixture_main")])
        add("/git/ref/heads/main",ref)
    add("",meta)
    add("/git/ref/heads/main",ref)
    return sha,entries


class Exchange:
    def __init__(self, entries):
        self.entries=entries
        self.calls=[]

    def __call__(self, route, timeout, cap):
        n=len(self.calls)
        self.calls.append(route)
        need(n<len(self.entries) and self.entries[n][0]==route,"fixture route mismatch")
        data=json.dumps(self.entries[n][1]).encode()
        need(0<len(data)<=cap and 0<timeout<=10,"fixture bounds")
        return 200,[("Content-Type","application/json"),("Content-Length",str(len(data)))],data
