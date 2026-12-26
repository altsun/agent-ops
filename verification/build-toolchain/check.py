"""Fail-closed toolchain pin and workflow gate; run on Python 3.12+."""
import argparse
import copy
import hashlib
import pathlib
import platform
import shutil
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
UV_VERSION = "0.14.0"
UV_ACTION = "astral-sh/setup-uv@37802adc94f370d6bfd71619e3f0bf239e1f3b78"
ARCHIVES = {
    "windows-latest": "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f",
    "ubuntu-latest": "5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9",
}
BINARIES = {
    "Windows": "6f6a56ca3972fb9cee588969bb47ae8578c8a19e484eb3cb6bea3aeaca8f4646",
    "Linux": "e930174cfb1365088be3adfe0c11fc34bf7416696210a38d696fc028c9b0d001",
}
PINS = {
    "editables": ("0.6", "d70e4698078a1d033e7786d9c64e5be070d058a67c21417024d38a58ac20aa43"),
    "hatchling": ("1.33.0", "415290b84f464d2884303fca8974d38e7b85579069fab02a15db0828fbb1446d"),
    "packaging": ("26.3", "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c"),
    "pathspec": ("1.1.1", "a00ce642f577bf7f473932318056212bc4f8bfdf53128c78bbd5af0b9b20b189"),
    "pluggy": ("1.7.0", "7dd7b0d8832ba3cb632c306926ded123429211b83641b35dc5c41ad2d34f9bec"),
    "tomlkit": ("0.15.3", "a83ce6de3b648e68dd9b50aabadad749ba823eb58b1d026f3c0a283c4767a9c1"),
    "trove-classifiers": ("2026.9.21.13", "8b1ff4f9c191b1040b71c37f1e445ab99732911e3cd91de52838453a854d7a17"),
}
BINARY_CHECK = "python -B verification/build-toolchain/check.py --uv-binary"
SYNC = "uv sync --locked --no-cache --require-build-hashes"
POLICY_CHECK = "uv run --locked --no-sync python -B verification/build-toolchain/check.py"

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def binary_check():
    os_name = platform.system()
    require(os_name in BINARIES and platform.machine().lower() in {"amd64", "x86_64"}, "unsupported platform")
    uv = shutil.which("uv")
    require(bool(uv), "uv not found on PATH")
    path = pathlib.Path(uv).resolve(strict=True)
    require(path.is_file(), "uv executable not regular")
    with path.open("rb") as stream:
        h = hashlib.file_digest(stream, "sha256").hexdigest()
    require(h == BINARIES[os_name], "uv executable checksum mismatch")
    print(f"uv {UV_VERSION} executable digest verified for {os_name}")

def expected_constraints():
    return [{"requirement": f"{n}=={v}", "hashes": [f"sha256:{h}"]} for n, (v,h) in PINS.items()]

def expected_lock():
    return [{"name":n,"specifier":f"=={v}","hashes":[f"sha256:{h}"]} for n,(v,h) in PINS.items()]

def validate_pins(project, lock):
    require(project.get("build-system") == {"requires":["hatchling==1.33.0"],"build-backend":"hatchling.build"}, "backend")
    uv = project.get("tool", {}).get("uv", {})
    require(uv.get("required-version") == "=="+UV_VERSION, "required uv version")
    require(uv.get("require-build-hashes") is True, "build hashes required")
    require(uv.get("build-constraint-dependencies") == expected_constraints(), "build closure")
    require(set(uv) == {"required-version","require-build-hashes","build-constraint-dependencies"}, "extra uv setting")
    require(lock.get("manifest",{}).get("build-constraints") == expected_lock(), "lock constraints")

def validate(project, lock, workflow):
    validate_pins(project, lock)
    jobs = workflow.get("jobs", {})
    matrix = jobs.get("client",{}).get("strategy",{}).get("matrix",{})
    require(matrix == {"include":[{"os":n,"uv_checksum":h} for n,h in ARCHIVES.items()]}, "matrix pin mapping")
    require(jobs.get("client",{}).get("name") == "client (${{ matrix.os }})", "stable client check name")
    require(jobs.get("client",{}).get("runs-on") == "${{ matrix.os }}" and jobs.get("api-database",{}).get("runs-on") == "ubuntu-latest", "runner scope")
    scopes = []
    for name, job in jobs.items():
        for i, step in enumerate(job.get("steps",[])):
            if step.get("uses","").startswith("astral-sh/setup-uv@"):
                scopes.append((name,i))
    require([x[0] for x in scopes] == ["client","api-database"], "uv setup scope")
    for name, i in scopes:
        steps = jobs[name]["steps"]
        step = steps[i]
        expected_checksum = "${{ matrix.uv_checksum }}" if name == "client" else ARCHIVES["ubuntu-latest"]
        require(step == {"uses":UV_ACTION,"with":{"python-version":"3.12","version":UV_VERSION,"checksum":expected_checksum,"enable-cache":"false"}}, "setup uv exact")
        require(steps[i+1:i+4] == [{"run":BINARY_CHECK},{"run":SYNC},{"run":POLICY_CHECK}], "ordered gate")
        # Ensure another sync, alternate uv invocation or conditional skip cannot precede admission.
        pre = steps[:i]
        require(not any("uv " in x.get("run","") or x.get("uses","").startswith("astral-sh/setup-uv@") for x in pre), "premature uv")
        for later in steps[i+4:]:
            run = later.get("run", "")
            if run.startswith("uv run "):
                require(run.startswith("uv run --locked --no-sync "), "implicit subsequent sync")
            require(not run.startswith("uv sync"), "additional uv sync")


def parse_yaml(text):
    import yaml
    class UniqueLoader(yaml.BaseLoader):
        pass
    def unique_mapping(loader,node):
        result={}
        for kn,vn in node.value:
            k=loader.construct_object(kn)
            require(k not in result,"duplicate YAML key")
            result[k]=loader.construct_object(vn)
        return result
    UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,unique_mapping)
    return yaml.load(text, Loader=UniqueLoader)

def model(project,lock,workflow):
    # Mutations are independent observed input changes, not an alternate implementation of validate.
    def step(w,job):return next(x for x in w["jobs"][job]["steps"] if x.get("uses","").startswith("astral-sh/setup-uv@"))
    def workflow_sync(w,job):return next(x for x in w["jobs"][job]["steps"] if x.get("run")==SYNC)
    cases = [
        lambda p,l,w:p["build-system"].update(requires=["hatchling>=1.27,<2"]),
        lambda p,l,w:p["tool"]["uv"].update({"required-version":">=0.14.0"}),
        lambda p,l,w:p["tool"]["uv"].update({"require-build-hashes":False}),
        lambda p,l,w:p["tool"]["uv"]["build-constraint-dependencies"].pop(0),
        lambda p,l,w:p["tool"]["uv"].update({"no-build-isolation":True}),
        lambda p,l,w:l["manifest"]["build-constraints"].pop(0),
        lambda p,l,w:w["jobs"]["client"]["strategy"]["matrix"]["include"][0].update(uv_checksum=ARCHIVES["ubuntu-latest"]),
        lambda p,l,w:step(w,"api-database")["with"].update(version="latest"),
        lambda p,l,w:workflow_sync(w,"api-database").update(run="uv sync --locked"),
        lambda p,l,w:step(w,"client")["with"].update({"enable-cache":"true"}),
        lambda p,l,w:next(x for x in w["jobs"]["client"]["steps"] if x.get("run","").startswith("uv run --locked --no-sync ruff")).update(run="uv run ruff check src tests"),
        lambda p,l,w:w["jobs"]["client"].pop("name"),
    ]
    accepted=rejected=0
    for mask in range(1<<len(cases)):
        pp,ll,ww=copy.deepcopy(project),copy.deepcopy(lock),copy.deepcopy(workflow)
        for bit,mut in enumerate(cases):
            if mask>>bit&1:mut(pp,ll,ww)
        try:validate(pp,ll,ww);actual=True
        except ValueError:actual=False
        require(actual==(mask==0),f"finite gate model mismatch {mask}")
        if actual:accepted+=1
        else:rejected+=1
    require((accepted,rejected)==(1,4095),"non-vacuity")
    return accepted,rejected

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--uv-binary",action="store_true")
    args=parser.parse_args()
    project=tomllib.loads((ROOT/"pyproject.toml").read_text())
    lock=tomllib.loads((ROOT/"uv.lock").read_text())
    if args.uv_binary:
        validate_pins(project, lock)
        binary_check()
        print("Build manifest and lock pins verified before sync.")
        return
    workflow=parse_yaml((ROOT/".github/workflows/ci.yml").read_text())
    validate(project,lock,workflow)
    a,b=model(project,lock,workflow)
    print(f"Build toolchain gate: {a} known-valid, {b} invalid combinations refused; seven exact build pins.")
if __name__ == "__main__":
    main()

