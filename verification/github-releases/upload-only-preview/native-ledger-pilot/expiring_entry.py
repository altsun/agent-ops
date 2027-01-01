"""Inactive V10 executable entry. No live defaults or CLI factory injection."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bridge
import expiring_inert_read
import expiring_preview
from check import need

def inert_reader(token,setup,context,connection_factory):
    """Exact bounded 32-call Reader; injected inert connection only."""
    need(connection_factory is not None,"inert-reader-required")
    return expiring_inert_read.InertV10ReadOnlyHTTP(token,setup,context["run_id"],connection_factory)

def inert_transport(token,setup,admission,connection_factory):
    """Exact existing fixed GraphQL synthetic-pair adapter, not a generic writer."""
    need(connection_factory is not None,"inert-transport-required")
    return bridge.DiscoveryNativeHTTP(token,setup,admission,connection_factory=connection_factory)

def execute(phase,env=None,*,reader_factory=None,transport_factory=None,clock=None):
    # No implicit real credentials, time, network or provider defaults. The
    # direct projected workflow entry stops here until new review/approval
    # explicitly installs the native binding.
    if env is None or not all(callable(x) for x in (reader_factory,transport_factory,clock)):
        return {"result":"HOLD","write_authority":False}
    return expiring_preview.run(phase,env,reader_factory,transport_factory,clock)

def main(argv=None,*,env=None,reader_factory=None,transport_factory=None,clock=None,emit=print):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("prepare","receipt","pilot"))
    phase=parser.parse_args(argv).phase
    result=execute(phase,env,reader_factory=reader_factory,transport_factory=transport_factory,clock=clock)
    emit(json.dumps(result,sort_keys=True))
    return 0 if result["result"] in ("PREPARED_READ_ONLY","OWNER_REVIEW_REQUIRED","DISCOVERY_WITNESS_PREVIEW") else 2

if __name__=="__main__":
    sys.exit(main())
