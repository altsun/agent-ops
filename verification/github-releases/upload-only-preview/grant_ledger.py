"""Synthetic durable one-use grant model. No native authority or GitHub writes."""
import hashlib
import json
import re
import sqlite3

MAX_TTL = 1800
MAX_OBSERVATION_AGE = 60
HEX = re.compile(r"[0-9a-f]{64}")
OID = re.compile(r"[0-9a-f]{40}")
GRANT_KEYS = {"owner_id", "grant_nonce", "issued_at", "expires_at",
              "manifest_sha256", "workflow_sha", "environment_id", "job"}
BRIDGE_KEYS = {"owner_id", "workflow_sha", "environment_id", "job",
               "run_id", "run_attempt", "observed_at", "reviews", "complete"}


def enc(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(obj):
    return hashlib.sha256(enc(obj)).hexdigest()


def positive(x):
    return type(x) is int and 0 < x <= 2**63-1


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_grant(approval, grant, bridge):
    """Pure readback projection; independently trusted observations are a
    prerequisite, not established by this function. GitHub approval history
    lacks a documented decision timestamp, so the exact comment digest binds
    the owner's declared issuance and expiry; observed_at is local read time.
    """
    need(type(grant) is dict and set(grant) == GRANT_KEYS, "grant-shape")
    need(type(bridge) is dict and set(bridge) == BRIDGE_KEYS, "bridge-shape")
    need(all(positive(grant[k]) for k in ("owner_id","environment_id","issued_at","expires_at"))
         and 0 < grant["expires_at"]-grant["issued_at"] <= MAX_TTL
         and type(grant["grant_nonce"]) is str and HEX.fullmatch(grant["grant_nonce"])
         and grant["grant_nonce"] != "0"*64
         and type(grant["workflow_sha"]) is str and OID.fullmatch(grant["workflow_sha"])
         and grant["workflow_sha"] != "0"*40
         and grant["job"] == "upload"
         and grant["manifest_sha256"] == digest(approval), "grant-binding")
    need(all(type(bridge[k]) is type(grant[k]) and bridge[k] == grant[k]
             for k in ("owner_id","workflow_sha","environment_id","job"))
         and positive(bridge["run_id"]) and bridge["run_id"] == approval["run_id"]
         and type(bridge["run_attempt"]) is int and bridge["run_attempt"] == 1
         and type(approval["run_attempt"]) is int and approval["run_attempt"] == 1
         and bridge["complete"] is True, "bridge-binding")
    # Exact complete approval history, no competing/ambiguous decisions.
    reviews = bridge["reviews"]
    expected = {"state":"approved", "comment":"release-assets-grant:"+digest(grant),
                "user":{"id":grant["owner_id"]},
                "environments":[{"id":grant["environment_id"],"name":"release-assets"}]}
    need(type(reviews) is list and len(reviews) == 1
         and type(reviews[0]) is dict and reviews[0] == expected
         and positive(reviews[0]["user"]["id"])
         and positive(reviews[0]["environments"][0]["id"]), "review-binding")
    need(positive(bridge["observed_at"]) and grant["issued_at"] <= bridge["observed_at"] < grant["expires_at"],
         "observation-time")


class TimeFence:
    def __init__(self, grant, bridge, clock):
        self.issued=grant["issued_at"]
        self.expiry=grant["expires_at"]
        self.observed=bridge["observed_at"]
        self.last=self.observed
        self.clock=clock

    def check(self):
        now=self.clock()
        need(positive(now) and self.issued <= self.observed <= self.last <= now < self.expiry
             and now-self.observed <= MAX_OBSERVATION_AGE, "time-fence")
        self.last=now
        return now


class SyntheticLedger:
    """An existing trusted disposable database is mandatory for simulation.
    SQLite local transactions survive process restart; no claim that GitHub
    runner storage provides this durability across runs. Never reset or
    recreate a missing ledger as a recovery path. No live bridge exists.
    """
    def __init__(self, path):
        self.db=sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=rw", uri=True, timeout=2)
        self.db.execute("PRAGMA synchronous=FULL")

    @staticmethod
    def initialize(path):
        # Test-only initial provision; refuses overwriting any existing file.
        with path.open("xb"):
            pass
        db=sqlite3.connect(path)
        try:
            db.executescript("""
CREATE TABLE grant_use(
 owner_id INTEGER NOT NULL, nonce TEXT NOT NULL,
 run_id INTEGER NOT NULL UNIQUE, manifest_sha TEXT NOT NULL,
 grant_sha TEXT NOT NULL, draft_id INTEGER NOT NULL,
 reserved_at INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('RESERVED','COMPLETE','UNCERTAIN')),
 PRIMARY KEY(owner_id, nonce)
);
CREATE UNIQUE INDEX active_draft ON grant_use(draft_id) WHERE status='RESERVED';
""")
            db.commit()
        finally: db.close()

    def reserve(self, approval, grant, now):
        # Commit reservation before first transport call. Unique owner+nonce
        # and run ID independently forbid grant replay and rerun/substitution.
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                prior=self.db.execute("SELECT MAX(reserved_at) FROM grant_use WHERE draft_id=?",(approval["draft_id"],)).fetchone()[0]
                if prior is not None and now < prior:
                    return False
                self.db.execute("INSERT INTO grant_use VALUES (?,?,?,?,?,?,?,?)",
                    (grant["owner_id"],grant["grant_nonce"],approval["run_id"],digest(approval),
                     digest(grant),approval["draft_id"],now,"RESERVED"))
            return True
        except sqlite3.IntegrityError:
            return False

    def finish(self, approval, grant, status):
        need(status in ("COMPLETE","UNCERTAIN"),"ledger-terminal")
        with self.db:
            cur=self.db.execute("UPDATE grant_use SET status=? WHERE owner_id=? AND nonce=? AND run_id=? AND manifest_sha=? AND grant_sha=? AND status='RESERVED'",
                (status,grant["owner_id"],grant["grant_nonce"],approval["run_id"],digest(approval),digest(grant)))
            need(cur.rowcount==1,"ledger-terminal-mismatch")

    def close(self):
        self.db.close()
