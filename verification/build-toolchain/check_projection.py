"""Independent exact projection from the reviewed #122 workflow, not a live CI receipt."""
import argparse
import copy
import hashlib
import pathlib
import yaml
ROOT=pathlib.Path(__file__).resolve().parents[2]
BASE_BLOB="143e2201f86ea61b6263dcb829067e278e559d7b"
def req(v,m):
    if not v:raise ValueError(m)
class UniqueLoader(yaml.BaseLoader):
    pass
def mapping(loader,node):
    out={}
    for kn,vn in node.value:
        k=loader.construct_object(kn);req(k not in out,"duplicate key");out[k]=loader.construct_object(vn)
    return out
UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,mapping)
def parse(b):return yaml.load(b,Loader=UniqueLoader)
def projection(base):
    expected=copy.deepcopy(base)
    linux="5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9"
    windows="4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
    expected["jobs"]["client"]["name"]="client (${{ matrix.os }})"
    expected["jobs"]["client"]["strategy"]["matrix"]={"include":[{"os":"windows-latest","uv_checksum":windows},{"os":"ubuntu-latest","uv_checksum":linux}]}
    for job,sha in [("client","${{ matrix.uv_checksum }}"),("api-database",linux)]:
        steps=expected["jobs"][job]["steps"]
        indices=[i for i,s in enumerate(steps) if s.get("uses","").startswith("astral-sh/setup-uv@")]
        req(len(indices)==1,"baseline setup count");i=indices[0]
        req(steps[i]["with"]=={"python-version":"3.12"} and steps[i+1]=={"run":"uv sync --locked"},"baseline shape")
        steps[i]["with"].update(version="0.14.0",checksum=sha,**{"enable-cache":"false"})
        steps[i+1:i+2]=[
            {"run":"python -B verification/build-toolchain/check.py --uv-binary"},
            {"run":"uv sync --locked --no-cache --require-build-hashes"},
            {"run":"uv run --locked --no-sync python -B verification/build-toolchain/check.py"},
        ]
    for step in expected["jobs"]["client"]["steps"]:
        if step.get("run") in ("uv run ruff check src tests", "uv run mypy", 'uv run pytest -m "not e2e"'):
            step["run"]=step["run"].replace("uv run ","uv run --locked --no-sync ",1)
    return expected
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--base-workflow",type=pathlib.Path,required=True);args=parser.parse_args()
    b=args.base_workflow.read_bytes()
    req(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==BASE_BLOB,"wrong base workflow")
    expected=projection(parse(b));actual=parse((ROOT/".github/workflows/ci.yml").read_bytes())
    req(actual==expected,"workflow changed beyond reviewed build pin projection")
    for typ in ("unrelated","wrong_action","missing_check"):
        m=copy.deepcopy(actual)
        if typ=="unrelated":m["jobs"]["node-windows"]["continue-on-error"]="true"
        elif typ=="wrong_action":next(s for s in m["jobs"]["client"]["steps"] if s.get("uses","").startswith("astral-sh/setup-uv@"))["uses"]="astral-sh/setup-uv@v7"
        else:m["jobs"]["client"]["steps"]=[s for s in m["jobs"]["client"]["steps"] if s.get("run")!="python -B verification/build-toolchain/check.py --uv-binary"]
        req(m!=expected,"mutation accepted "+typ)
    print("Exact parsed YAML projection; 3/3 unrelated/action/check changes rejected.")
if __name__=="__main__":main()

