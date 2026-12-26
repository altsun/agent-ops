"""Current pinned-build package inclusion witness; never execute a reader."""
import argparse
import copy
import hashlib
import importlib
import io
import json
import os
import pathlib
import platform
import runpy
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from email.parser import BytesParser

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOL = ROOT / "verification/build-toolchain"
POLICY = runpy.run_path(str(TOOL / "check.py"))
MEMBERS = {
    "agentops/dsh_session_reader.mjs":
        "bf1dad23a5871d2b9021ddd5bce1395843add1c80a4965b08c4ca7ba975e0df2",
    "agentops/dsh_reader_input.mjs":
        "bbaba52df71ddb4bea573f4a7ef67005cf791fc585d09dc517e02e90372b01c7",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pins(project, lock):
    POLICY["validate_pins"](project, lock)
    rows = json.loads((TOOL / "build-wheels.json").read_bytes())
    require(len(rows) == len(POLICY["PINS"]) == 7, "wheel pin count")
    require(
        {r["name"]: (r["version"], r["sha256"]) for r in rows} == POLICY["PINS"],
        "wheel pin identity",
    )
    require(len({r["filename"] for r in rows}) == 7, "wheel filename uniqueness")
    return rows


def source_members():
    result = {}
    for folder, prefix in ((ROOT / "src/agentops", "agentops"), (ROOT / "schemas", "agentops/schemas")):
        for path in folder.rglob("*"):
            if path.is_file():
                require(not path.is_symlink(), "source member symlink")
                result[prefix + "/" + path.relative_to(folder).as_posix()] = path.read_bytes()
    require(all(sha(result[k]) == v for k, v in MEMBERS.items()), "exact DSH source identity")
    return result


def reject_ambient_parser(modules):
    require(not any(n == "packaging" or n.startswith("packaging.") for n in modules),
            "ambient packaging module already loaded")


def parser_identity(wheel, package, requirements):
    require(package.__version__ == POLICY["PINS"]["packaging"][0], "metadata parser version")
    require(package.__file__ == str(wheel / "packaging/__init__.py")
            and requirements.__file__ == str(wheel / "packaging/requirements.py"),
            "metadata parser origin")


def bound_parser(wheel):
    reject_ambient_parser(sys.modules)
    require(sha(wheel.read_bytes()) == POLICY["PINS"]["packaging"][1], "metadata parser wheel digest")
    sys.path.insert(0, str(wheel))
    package = importlib.import_module("packaging")
    requirements = importlib.import_module("packaging.requirements")
    parser_identity(wheel, package, requirements)
    return requirements.Requirement


def inspect(data, source, project, requirement):
    with zipfile.ZipFile(io.BytesIO(data)) as wheel:
        names = wheel.namelist()
        require(len(names) == len(set(names)), "duplicate wheel member")
        actual = {n: wheel.read(n) for n in names if n.startswith("agentops/") and not n.endswith("/")}
        require(set(actual) == set(source), "package source inventory")
        require(actual == source, "package source bytes")
        metadata = [n for n in names if n.endswith(".dist-info/METADATA")]
        require(len(metadata) == 1, "metadata identity")
        contents = BytesParser().parsebytes(wheel.read(metadata[0]))
        require(contents.get_all("Name") == [project["project"]["name"]], "project name")
        require(contents.get_all("Version") == [project["project"]["version"]], "project version")
        require(
            contents.get_all("Requires-Python") == [project["project"]["requires-python"]],
            "project Python requirement",
        )
        # Hatchling canonicalizes dependency specifier ordering and comma spacing.
        declared = {requirement(s) for s in project["project"]["dependencies"]}
        observed = [requirement(s) for s in contents.get_all("Requires-Dist", [])]
        require(set(observed) == declared and len(observed) == len(declared), "project dependencies")
    return {"wheel_sha256": sha(data), "source_members": len(actual), "members": MEMBERS}


def repeat(first, second):
    require(first == second, "fresh build artifact bytes")


def build(project, lock, wheels, uv, source):
    rows = pins(project, lock)
    # Check executable identity before the only external invocation.
    require(uv.is_file() and not uv.is_symlink(), "uv regular executable")
    require(sys.platform == "linux" and platform.machine().lower() in {"amd64", "x86_64"}
            and POLICY["BINARIES"]["Linux"] == sha(uv.read_bytes()),
            "Linux uv executable digest")
    for row in rows:
        path = wheels / row["filename"]
        require(path.is_file() and not path.is_symlink(), "missing exact tool wheel")
        require(sha(path.read_bytes()) == row["sha256"], "tool wheel digest")
    require({p.name for p in wheels.iterdir() if p.is_file()} == {r["filename"] for r in rows},
            "tool wheel directory inventory")
    parser_wheel = wheels / next(r["filename"] for r in rows if r["name"] == "packaging")
    requirement = bound_parser(parser_wheel)
    receipts = []
    with tempfile.TemporaryDirectory(prefix="dsh-wheel-") as tmp:
        for i in range(2):
            base = pathlib.Path(tmp) / str(i)
            base.mkdir()
            env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(base / "home"),
                   "UV_CACHE_DIR": str(base / "cache"), "UV_PYTHON_DOWNLOADS": "never",
                   "UV_NO_PROGRESS": "1", "TZ": "UTC", "SOURCE_DATE_EPOCH": "315532800"}
            out = base / "dist"
            subprocess.run(
                [str(uv), "build", "--wheel", "--offline", "--no-index", "--find-links", str(wheels),
                 "--no-cache", "--python", sys.executable, "--require-build-hashes", "--out-dir", str(out)],
                cwd=ROOT, env=env, check=True, timeout=120,
            )
            result = list(out.glob("*.whl"))
            require(len(result) == 1, "build result count")
            receipts.append(result[0].read_bytes())
        repeat(*receipts)
        report = inspect(receipts[0], source, project, requirement)
    return dict(report, exact_build_pins=7, repeat_byte_identical=True,
                scope="current offline uv build, static inclusion; no reader execution")


def synthetic(project, lock, source):
    # Ambient parser is allowed only for static synthetic controls.
    from packaging.requirements import Requirement
    from types import SimpleNamespace

    def inspect_fixture(data, source, project):
        return inspect(data, source, project, Requirement)

    def fixture(mod=None):
        expected = dict(source)
        metadata = (f"Name: {project['project']['name']}\n"
                    f"Version: {project['project']['version']}\n"
                    f"Requires-Python: {project['project']['requires-python']}\n"
                    + "".join("Requires-Dist: " + x + "\n" for x in project["project"]["dependencies"]))
        expected["agentops-0.1.0.dist-info/METADATA"] = metadata.encode()
        if mod:
            mod(expected)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for n, data in expected.items():
                z.writestr(n, data)
        return out.getvalue()

    def reject(fn, reason):
        try:
            fn()
        except ValueError as exc:
            require(str(exc) == reason, f"wrong refusal: {exc}")
        else:
            raise ValueError("missing refusal: " + reason)

    pins(project, lock)
    reject_ambient_parser({})
    reject(lambda: reject_ambient_parser({"packaging": SimpleNamespace(__version__="26.4")}),
           "ambient packaging module already loaded")
    reject(lambda: reject_ambient_parser({"packaging.requirements": object()}),
           "ambient packaging module already loaded")
    wheel = pathlib.Path("/static-fixture/packaging-26.3-py3-none-any.whl")
    pack = SimpleNamespace(__version__="26.3", __file__=str(wheel / "packaging/__init__.py"))
    req = SimpleNamespace(__file__=str(wheel / "packaging/requirements.py"))
    parser_identity(wheel, pack, req)
    reject(lambda: parser_identity(wheel, SimpleNamespace(__version__="26.4", __file__=pack.__file__), req),
           "metadata parser version")
    reject(lambda: parser_identity(wheel, pack, SimpleNamespace(__file__="/ambient/packaging/requirements.py")),
           "metadata parser origin")
    for field, reason in (("backend", "backend"), ("hash", "build hashes required"),
                          ("project_pin", "build closure"), ("lock_pin", "lock constraints")):
        p, l = copy.deepcopy(project), copy.deepcopy(lock)
        if field == "backend":
            p["build-system"]["requires"] = ["hatchling>=1.27,<2"]
        elif field == "hash":
            p["tool"]["uv"]["require-build-hashes"] = False
        elif field == "project_pin":
            p["tool"]["uv"]["build-constraint-dependencies"].pop()
        else:
            l["manifest"]["build-constraints"].pop()
        reject(lambda: pins(p, l), reason)

    positive = fixture()
    inspect_fixture(positive, source, project)
    for n in MEMBERS:
        reject(lambda: inspect_fixture(fixture(lambda f: f.pop(n)), source, project), "package source inventory")
        reject(lambda: inspect_fixture(fixture(lambda f: f.update({n: b"wrong"})), source, project),
               "package source bytes")
    reject(lambda: inspect_fixture(fixture(lambda f: f.update({"agentops/extra.mjs": b"x"})), source, project),
           "package source inventory")
    meta = "agentops-0.1.0.dist-info/METADATA"
    reject(lambda: inspect_fixture(fixture(lambda f: f.update({meta: f[meta].replace(b"Name: agentops", b"Name: other")})),
                           source, project), "project name")
    reject(lambda: inspect_fixture(fixture(lambda f: f.update({meta: f[meta].replace(b"Version: 0.1.0", b"Version: 0.2.0")})),
                           source, project), "project version")
    reject(lambda: inspect_fixture(fixture(lambda f: f.update({meta: f[meta].replace(b"Requires-Dist: ", b"X-Dist: ")})),
                           source, project), "project dependencies")
    duplicate = io.BytesIO(positive)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(duplicate, "a") as z:
            z.writestr(next(iter(MEMBERS)), b"duplicate")
    reject(lambda: inspect_fixture(duplicate.getvalue(), source, project), "duplicate wheel member")
    repeat(positive, positive)
    reject(lambda: repeat(positive, positive + b"x"), "fresh build artifact bytes")
    return {"scope": "synthetic static wheel and pin verifier only", "positive": 4, "negative": 18,
            "actual_build": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--wheelhouse", type=pathlib.Path)
    parser.add_argument("--uv", type=pathlib.Path)
    args = parser.parse_args()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    source = source_members()
    if args.self_test:
        require(args.wheelhouse is None and args.uv is None, "self-test is static only")
        report = synthetic(project, lock, source)
    else:
        require(args.wheelhouse is not None and args.uv is not None, "exact cached build inputs required")
        report = build(project, lock, args.wheelhouse.absolute(), args.uv.absolute(), source)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
