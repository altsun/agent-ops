"""Optional actual JSON Schema validation against exact #301 peer binding."""
import copy
import hashlib
import json
from pathlib import Path
import sys
from jsonschema import Draft7Validator
from referencing import Registry, Resource
from check import need
import runpy
fixture=runpy.run_path(str(Path(__file__).with_name("check-binding.py")))["candidate"]

ROOT=Path(__file__).resolve().parents[2]
PEER="security-scanner-binding.v1.schema.json"
EXPECTED_BLOB="c59d5e8de7e2996475a2c45c5d8ac78c1c2d4b96"

def main():
    path=Path(sys.argv[1]) if len(sys.argv)==2 else ROOT/"schemas/prototypes"/PEER
    raw=path.read_bytes()
    blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw,usedforsecurity=False).hexdigest()
    need(blob==EXPECTED_BLOB,"peer schema drift: re-review and rebind")
    peer=json.loads(raw)
    schema=json.loads((ROOT/"schemas/prototypes/security-exception-preview.v2.schema.json").read_bytes())
    Draft7Validator.check_schema(schema)
    Draft7Validator.check_schema(peer)
    validator=Draft7Validator(schema,registry=Registry().with_resource(PEER,Resource.from_contents(peer)))
    value,_=fixture()
    need(validator.is_valid(value),"schema positive")
    for path,key,bad in [
        ("binding","head","0"*40),("finding","repository","*"),
        ("finding","paid","false"),("exceptions","issue",True),
        ("exceptions","expires_at","unknown"),("approvals","actor","*"),
    ]:
        v=copy.deepcopy(value); target=v[path][0] if isinstance(v[path],list) else v[path]
        target[key]=bad
        need(not validator.is_valid(v),f"schema accepted {path}/{key}")
    print("PASS exact peer blob; 1 schema positive + 6 negatives")

if __name__=="__main__": main()
