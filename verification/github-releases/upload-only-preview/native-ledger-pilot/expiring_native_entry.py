"""Unregistered V10 native source candidate; never run outside separately approved exact workflow."""
import argparse
import http.client
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bridge as b
import expiring_native_policy as policy
import expiring_preview as v
import hosted_cli as h
from check import need

WORKFLOW_SHA256="07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5"
# Explicit nonsecret context only. Never copy whole environment or discover token.
CONTEXT_FIELDS=("GITHUB_ACTOR_ID","GITHUB_ACTOR","GITHUB_TRIGGERING_ACTOR",
    "GITHUB_REPOSITORY","GITHUB_REPOSITORY_ID","GITHUB_REF","GITHUB_EVENT_NAME","GITHUB_RUN_ATTEMPT",
    "GITHUB_JOB","GITHUB_WORKFLOW_REF","GITHUB_ACTIONS","RUNNER_ENVIRONMENT","GITHUB_SERVER_URL",
    "GITHUB_API_URL","GITHUB_GRAPHQL_URL","GITHUB_RUN_ID","GITHUB_SHA","GITHUB_WORKFLOW_SHA",
    "SSLKEYLOGFILE","LEDGER_PILOT_SETUP_B64","LEDGER_PILOT_PREFLIGHT_B64","RUNNER_TEMP","ARTIFACT_ID","ARTIFACT_DIGEST")

class BoundEnvironment(dict):
    def __init__(self,source):
        super().__init__((k,source[k]) for k in CONTEXT_FIELDS if k in source)
        self._source=source;self._token_seen=False
    def __getitem__(self,key):
        if key=="GITHUB_TOKEN":
            need(not self._token_seen,"one-token-lookup")
            self._token_seen=True
            return self._source[key]
        return super().__getitem__(key)

def exact_setup(s):
    policy.scope_setup(s)
    need(s.get("workflow_blob")==WORKFLOW_SHA256,"exact-reviewed-workflow-bytes")

class NativeV10ReadOnlyHTTP(b.ReadOnlyHTTP):
    """Exact V9 read route map plus the one fixed current-main ref GET."""
    def get(self,key,value=None):
        if key=="main_ref":
            need(value is None,"fixed-main-no-input")
            return self._read("GET",b.PREFIX+"/git/ref/heads/main",None)
        return super().get(key,value)

def execute(phase,env,*,read_connection=None,write_connection=None,clock=None):
    # No env-selected endpoint/provider/alternate credential/factory.
    # Optional connections are Python-only explicit inert test seams; the
    # projected CLI never sets them. Default real fixed native HTTPS only.
    clock=(lambda:time.time_ns()//1_000_000_000) if clock is None else clock
    time_fence=h.InvocationClock(clock)
    try:
        bound=BoundEnvironment(env)
        now=time_fence.tick()
        s,o,c,actual=v.preflight(phase,bound,now)
        time_fence.arm(s)
        exact_setup(s)
        v.retained_preflight(bound,actual,s)
        time_fence.tick()
        # The projected CLI has no connection arguments. These are chosen only
        # after exact preflight, before the already-reviewed orchestration
        # repeats preflight and uses the one injected hosted token.
        read_factory=http.client.HTTPSConnection if read_connection is None else read_connection
        write_factory=http.client.HTTPSConnection if write_connection is None else write_connection
        def reader(token,setup,context):
            exact_setup(setup)
            return NativeV10ReadOnlyHTTP(token,setup,context["run_id"],connection_factory=read_factory)
        def transport(token,setup,admission):
            exact_setup(setup)
            return b.DiscoveryNativeHTTP(token,setup,admission,connection_factory=write_factory)
        return v.run(phase,bound,reader,transport,time_fence.tick)
    except (ValueError,KeyError,TypeError,OSError,RecursionError,UnicodeError):
        return h.held()

def main(argv=None,*,env=None,read_connection=None,write_connection=None,clock=None,emit=print):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("prepare","receipt","pilot"))
    phase=parser.parse_args(argv).phase
    result=execute(phase,os.environ if env is None else env,read_connection=read_connection,
                   write_connection=write_connection,clock=clock)
    emit(json.dumps(result,sort_keys=True))
    return 0 if result["result"] in ("PREPARED_READ_ONLY","OWNER_REVIEW_REQUIRED","DISCOVERY_WITNESS_PREVIEW") else 2

if __name__=="__main__":
    sys.exit(main())
