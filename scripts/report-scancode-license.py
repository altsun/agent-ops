#!/usr/bin/env python3
"""Manual local license/SBOM receipt for one exact, owned-source Git commit (no network)."""
from __future__ import annotations

import argparse
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import uuid
from urllib.parse import unquote_to_bytes

IMAGE = "ghcr.io/aboutcode-org/scancode.io@sha256:dd342bf85034c1c273ab3796de7504121ac4e6ab050059b13ef38433ab1ed024"
MANIFEST = "sha256:3713bfe86a7f0ca6c6d4d26475b30c4abe259e08cc3ea607a485126e1a6210a3"
IMAGE_ID = "sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a"
INDEX_DIGEST = "sha256:dd342bf85034c1c273ab3796de7504121ac4e6ab050059b13ef38433ab1ed024"
INDEX_MEDIA = "application/vnd.oci.image.index.v1+json"
MANIFEST_MEDIA = "application/vnd.oci.image.manifest.v1+json"
CONFIG_MEDIA = "application/vnd.oci.image.config.v1+json"
INDEX_SIZE = 1630
MANIFEST_SIZE = 2781
CONFIG_SIZE = 10592
VERSION = "38.6.2"
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
MAX_FILES = 2000
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_REPORT = 48 * 1024 * 1024
MAX_DEPTH = 16
MAX_TREE = 2 * 1024 * 1024
OID = re.compile(r"[0-9a-f]{40}\Z")
REPOSITORY = re.compile(r"altsun/[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z", re.ASCII)
PART = re.compile(r"[A-Za-z0-9._+@-]{1,100}\Z", re.ASCII)
SECRET = re.compile(r"(^|[._-])(?:secret|secrets|credential|credentials|password|passwords|token|tokens|private[_-]?key)([._-]|$)", re.I)
ARCHIVE = re.compile(r"\.(?:zip|tar|gz|bz2|xz|7z|rar|jar|war|whl|tgz|apk|iso)$", re.I)
SECRET_SUFFIX = re.compile(r"\.(?:pem|key|pfx|p12|kdbx|jks|keystore)$", re.I)
WINDOWS_RESERVED = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?\Z", re.I)
SCANNED = {"scanned", "application-package"}
PURL = re.compile(r"pkg:([a-z][a-z0-9.+-]{0,30})/([^@?#]+)@([^@?#]+)\Z", re.ASCII)
PURL_SEGMENT = re.compile(r"(?:[A-Za-z0-9._~+-]|%[0-9A-Fa-f]{2})+\Z", re.ASCII)
PURL_VERSION = re.compile(r"(?:[A-Za-z0-9._~+!:-]|%[0-9A-Fa-f]{2})+\Z", re.ASCII)


class Hold(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Hold(reason)


def json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii") + b"\n"


def digest(value):
    return sha256(value).hexdigest()


def object_id(kind, raw):
    return sha1(f"{kind} {len(raw)}\0".encode("ascii") + raw,
                usedforsecurity=False).hexdigest()


def safe_part(name):
    low = name.lower()
    require(PART.fullmatch(name) is not None and name not in (".", "..")
            and not name.endswith(".") and WINDOWS_RESERVED.fullmatch(name) is None,
            "unsupported_path")
    require(low not in (".git", ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker",
                          ".gitconfig", ".npmrc", ".pypirc", ".netrc")
            and not low.startswith((".env", "id_rsa", "id_ed25519", "id_dsa", "id_ecdsa"))
            and not low.endswith(".env")
            and SECRET.search(low) is None and SECRET_SUFFIX.search(low) is None,
            "sensitive_path")
    require(ARCHIVE.search(low) is None, "archive_path")


def git_env():
    env = {k: v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
               GIT_ALLOW_PROTOCOL="", GIT_PROTOCOL_FROM_USER="0",
               GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS="0")
    return env


def git(root, args):
    result = subprocess.run(["git", "-C", str(root), *args], env=git_env(),
                            capture_output=True, check=False, timeout=15)
    require(result.returncode == 0, "local_git_unavailable")
    return result.stdout


def git_object(root, kind, oid, max_bytes):
    require(OID.fullmatch(oid) is not None, "bad_object_id")
    size_raw = git(root, ["cat-file", "-s", oid]).strip()
    require(size_raw.isdigit() and len(size_raw) <= 12, "object_size")
    n = int(size_raw)
    require(n <= max_bytes, "object_bound")
    raw = git(root, ["cat-file", kind, oid])
    require(len(raw) == n and object_id(kind,raw) == oid, "object_digest")
    return raw


def tree_entries(raw):
    """Decode and independently bind exact Git binary tree entries."""
    offset = 0
    names = set()
    while offset < len(raw):
        space = raw.find(b" ",offset)
        zero = raw.find(b"\0",space+1) if space >= 0 else -1
        require(space > offset and zero > space+1 and zero+21 <= len(raw), "tree_encoding")
        mode = raw[offset:space]
        name = raw[space+1:zero].decode("ascii")
        safe_part(name)
        require(name.casefold() not in names, "path_collision")
        names.add(name.casefold())
        oid = raw[zero+1:zero+21].hex()
        require(mode in (b"40000",b"100644",b"100755"), "unsupported_tree_mode")
        yield mode,name,oid
        offset = zero+21
    require(offset == len(raw), "tree_encoding")


def prepare(root, repository, commit):
    require(REPOSITORY.fullmatch(repository) is not None and OID.fullmatch(commit) is not None,
            "source_declaration")
    require(root.is_dir() and root.resolve() == root.absolute(), "repository_path")
    root = root.resolve()
    selected = git(root, ["rev-parse","--show-toplevel"]).decode().strip()
    require(Path(selected).resolve() == root, "repository_root")
    urls = git(root, ["config","--local","--get-all","remote.origin.url"]).decode().splitlines()
    allowed = {f"https://github.com/{repository}.git",f"https://github.com/{repository}",
               f"git@github.com:{repository}.git"}
    require(len(urls) == 1 and urls[0] in allowed, "origin_declaration_mismatch")
    raw = git_object(root,"commit",commit,MAX_TREE)
    first = raw.split(b"\n",1)[0].decode("ascii")
    require(first.startswith("tree ") and OID.fullmatch(first[5:]) is not None, "commit_tree")
    tree = first[5:]
    files = {}
    tree_count = 0
    total = 0

    def walk(oid,prefix,depth):
        nonlocal tree_count,total
        require(depth <= MAX_DEPTH, "tree_depth")
        tree_count += 1
        require(tree_count <= MAX_FILES, "tree_count")
        raw_tree = git_object(root,"tree",oid,MAX_TREE)
        for mode,name,child in tree_entries(raw_tree):
            relative = prefix+name
            require(len(relative) <= 240, "path_bound")
            if mode == b"40000":
                walk(child,relative+"/",depth+1)
            else:
                require(len(files) < MAX_FILES and relative not in files, "file_count")
                content = git_object(root,"blob",child,min(MAX_FILE,MAX_TOTAL-total))
                # Refuse archive magic even with a renamed file. No extraction by this runner.
                require(not content.startswith((b"PK\x03\x04",b"PK\x05\x06",b"\x1f\x8b",
                                                 b"7z\xbc\xaf\x27\x1c",b"Rar!\x1a\x07",
                                                 b"BZh",b"\xfd7zXZ\x00"))
                        and content[257:262] != b"ustar", "archive_content")
                total += len(content)
                files[relative] = (mode.decode("ascii"),child,content)
    walk(tree,"",0)
    require(bool(files), "empty_source")
    manifest = [{"path":path,"git_mode":mode,"git_blob":oid,
                 "sha256":digest(content),"size":len(content)}
                for path,(mode,oid,content) in sorted(files.items())]
    return {"repository":repository,"source_commit":commit,"source_tree":tree,
            "origin_matches_declaration":True,"remote_ownership_authenticated":False,
            "source_snapshot_sha256":digest(json_bytes(manifest)),
            "files":len(files),"source_bytes":total}, manifest, files


def write_snapshot(snapshot, files):
    snapshot.mkdir(mode=0o755)
    for relative,(_,_,raw) in sorted(files.items()):
        path = snapshot.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True,exist_ok=True,mode=0o755)
        path.write_bytes(raw)
        path.chmod(0o644)
    # TemporaryDirectory's parent remains private; the mounted tree must be readable
    # by the image's non-root app user.
    for directory,_,_ in os.walk(snapshot):
        Path(directory).chmod(0o755)


def snapshot_unchanged(snapshot, manifest):
    want = {row["path"]:(row["size"],row["sha256"]) for row in manifest}
    seen = {}
    for directory,dirs,files in os.walk(snapshot,followlinks=False):
        for name in dirs:
            require(not (Path(directory)/name).is_symlink(), "snapshot_changed")
        for name in files:
            path = Path(directory)/name
            require(path.is_file() and not path.is_symlink(), "snapshot_changed")
            rel = path.relative_to(snapshot).as_posix()
            require(rel in want and path.stat().st_size == want[rel][0], "snapshot_changed")
            seen[rel] = (path.stat().st_size,digest(path.read_bytes()))
    require(seen == want, "snapshot_changed")


def unique_pairs(items):
    result = {}
    for key,value in items:
        require(key not in result, "duplicate_json_field")
        result[key] = value
    return result


def no_constant(_):
    raise Hold("nonfinite_json")


def decode(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_REPORT, "report_bound")
    obj = json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs,parse_constant=no_constant)
    require(type(obj) is dict, "report_shape")
    return obj


def list_field(obj,key,reason):
    value = obj.get(key)
    require(type(value) is list, reason)
    return value


def text_field(obj,key,reason):
    value = obj.get(key)
    require(type(value) is str and 0 < len(value) <= 4096, reason)
    return value


def conservative_purl(value, version):
    # Deliberately versioned, no qualifiers/subpath; no ecosystem-specific
    # canonicalization or semantic validation. Reject unsupported syntax rather
    # than treating matching opaque malformed values as identity evidence.
    match = PURL.fullmatch(value)
    if match is None:
        return False
    _, path, encoded_version = match.groups()
    parts = path.split("/")
    if not all(PURL_SEGMENT.fullmatch(part) for part in parts) or not PURL_VERSION.fullmatch(encoded_version):
        return False
    try:
        decoded = [unquote_to_bytes(part).decode("ascii") for part in parts]
        v = unquote_to_bytes(encoded_version).decode("ascii")
    except UnicodeDecodeError:
        return False
    # Escaped delimiters, controls, ambiguous path components and whitespace
    # are outside this conservative subset; encoded @scope is allowed.
    return (all(re.fullmatch(r"[A-Za-z0-9._~+@-]+",part) and part not in (".","..") for part in decoded)
            and re.fullmatch(r"[A-Za-z0-9._~+!:-]+",v) is not None
            and v not in (".","..") and v == version)


def license_unknown(expression):
    require(type(expression) is str and len(expression) <= 4096, "license_shape")
    return not expression.strip() or bool(re.search(
        r"(?i)(?:unknown|LicenseRef-|NOASSERTION|NONE)",expression))


def bound_root_json(path, manifest, source_files):
    # Only the immutable source collection from prepare() is eligible. Bind
    # its ordinary root blob bytes independently to the exact manifest row.
    require(type(source_files) is dict, "package_identity")
    matches = [row for row in manifest if row.get("path") == path]
    item = source_files.get(path)
    require(len(matches) == 1 and type(item) is tuple and len(item) == 3,
            "package_identity")
    mode, oid, raw = item
    row = matches[0]
    require(mode == "100644" and row.get("git_mode") == mode
            and type(oid) is str and OID.fullmatch(oid) is not None
            and row.get("git_blob") == oid and type(raw) is bytes
            and 0 < len(raw) <= MAX_FILE and type(row.get("size")) is int
            and len(raw) == row["size"] and digest(raw) == row.get("sha256")
            and object_id("blob",raw) == oid, "package_identity")
    try:
        return decode(raw)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise Hold("package_identity") from None


def validate_unversioned_root(name, purl, paths, manifest, source_files):
    # Unpublished, unscoped private npm root only. Never infer a registry
    # version or normalize an arbitrary incomplete package identity.
    require(re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,213}",name,re.ASCII) is not None
            and purl == "pkg:npm/" + name and paths == ["package.json"],
            "package_identity")
    declaration = bound_root_json("package.json",manifest,source_files)
    require(declaration.get("name") == name and declaration.get("private") is True
            and "version" not in declaration, "package_identity")
    # A shrinkwrap overrides an npm package-lock; its authority is not part
    # of this narrow observed representation, so refuse rather than infer.
    require("npm-shrinkwrap.json" not in source_files
            and all(row.get("path") != "npm-shrinkwrap.json" for row in manifest),
            "package_identity")
    lock_present = any(row.get("path") == "package-lock.json" for row in manifest)
    require(lock_present == ("package-lock.json" in source_files), "package_identity")
    if lock_present:
        lock = bound_root_json("package-lock.json",manifest,source_files)
        require(lock.get("name") == name and "version" not in lock
                and type(lock.get("lockfileVersion")) is int and lock["lockfileVersion"] == 3
                and type(lock.get("packages")) is dict, "package_identity")
        root = lock["packages"].get("")
        require(type(root) is dict and root.get("name") == name
                and "version" not in root, "package_identity")


def validate_reports(license_raw,bom_raw,manifest,*,source_files=None):
    report,bom = decode(license_raw),decode(bom_raw)
    headers = list_field(report,"headers","license_headers")
    require(len(headers)==1 and type(headers[0]) is dict,"license_headers")
    h = headers[0]
    require(h.get("tool_name")=="ScanCode.io" and h.get("tool_version")==VERSION
            and h.get("messages")==[], "license_headers")
    runs = list_field(h,"runs","license_runs")
    require(len(runs)==1 and type(runs[0]) is dict and runs[0].get("pipeline_name")=="scan_codebase"
            and runs[0].get("status")=="success" and type(runs[0].get("task_exitcode")) is int
            and runs[0]["task_exitcode"]==0 and runs[0].get("scancodeio_version")==VERSION
            and "selected_steps" in runs[0] and runs[0]["selected_steps"] is None
            and "selected_groups" in runs[0] and runs[0]["selected_groups"] is None,
            "license_runs")
    expected = {row["path"]:(row["size"],row["sha256"]) for row in manifest}
    expected_dirs = {"/".join(path.split("/")[:i]) for path in expected
                     for i in range(1,len(path.split("/")))}
    seen, dirs = set(),set()
    unknown_files = 0
    source_only_ignored_empty_files = 0
    alerts = 0
    for row in list_field(report,"files","license_files"):
        require(type(row) is dict, "license_file_shape")
        path = text_field(row,"path","license_path")
        require(row.get("scan_errors") in (None,[]) and row.get("is_archive") is not True,
                "license_file_error")
        if row.get("type")=="directory":
            require(path in expected_dirs and path not in dirs,"license_path")
            dirs.add(path)
            continue
        require(row.get("type")=="file" and path in expected and path not in seen,
                "license_path")
        ignored_empty = row.get("status") == "ignored-empty-file"
        require((row.get("status") in SCANNED or ignored_empty)
                and row.get("is_archive") is False,"license_incomplete")
        if ignored_empty:
            # The pinned exporter skips empty files before content scanning
            # and serializes unmeasured size/hash as explicit null/blank.
            # This is source-only identity, never scanner digest evidence.
            require(expected[path] == (0, digest(b"")),"license_incomplete")
            require("size" in row and row["size"] is None
                    and type(row.get("sha256")) is str and row["sha256"] == "",
                    "license_file_digest")
        else:
            require(type(row.get("size")) is int and
                    (row["size"],row.get("sha256")) == expected[path],"license_file_digest")
        seen.add(path)
        unknown_expression = license_unknown(row.get("detected_license_expression_spdx"))
        source_only_ignored_empty_files += int(ignored_empty)
        unknown_files += int(unknown_expression or ignored_empty)
        alert = row.get("compliance_alert")
        require(type(alert) is str,"license_alert")
        alerts += int(bool(alert))
    require(seen==set(expected),"license_file_coverage")
    list_field(report,"dependencies","license_dependencies")
    list_field(report,"relations","license_relations")
    packages = {}
    unversioned_purl = None
    unknown_packages = 0
    for row in list_field(report,"packages","license_packages"):
        require(type(row) is dict,"license_packages")
        purl = text_field(row,"purl","package_purl")
        name = text_field(row,"name","package_identity")
        version = row.get("version")
        if type(version) is str and version == "":
            require(unversioned_purl is None,"package_identity")
        else:
            version = text_field(row,"version","package_identity")
            require(conservative_purl(purl,version),"package_purl")
        require(purl not in packages,"package_purl")
        paths = list_field(row,"datafile_paths","package_paths")
        require(bool(paths) and all(type(p) is str and p in expected for p in paths)
                and row.get("missing_resources")==[] and row.get("modified_resources")==[],"package_paths")
        if version == "":
            validate_unversioned_root(name,purl,paths,manifest,source_files)
            unversioned_purl = purl
        expression = row.get("declared_license_expression_spdx")
        unknown_packages += int(license_unknown(expression))
        alert = row.get("compliance_alert")
        require(type(alert) is str,"license_alert")
        alerts += int(bool(alert))
        packages[purl] = (name,version,expression)
    require(bom.get("bomFormat")=="CycloneDX" and bom.get("specVersion")=="1.6"
            and type(bom.get("version")) is int and bom["version"]>=1,"sbom_format")
    meta = bom.get("metadata")
    require(type(meta) is dict and meta.get("tools")==[{"name":"ScanCode.io","version":VERSION}],
            "sbom_tool")
    root_component = meta.get("component")
    require(type(root_component) is dict,"sbom_root")
    root_ref = text_field(root_component,"bom-ref","sbom_ref")
    refs = {root_ref}
    components = {}
    sbom_unknown = 0
    # This pinned exporter omits the component array when no package was
    # discovered. Accept that one representation only after the report's
    # package list has been independently validated above. Null or malformed
    # arrays remain HOLD; exact component and dependency coverage still apply.
    if "components" not in bom:
        require(not packages,"sbom_components")
        component_rows = []
    else:
        component_rows = list_field(bom,"components","sbom_components")
    for c in component_rows:
        require(type(c) is dict,"sbom_components")
        purl = text_field(c,"purl","sbom_purl")
        ref = text_field(c,"bom-ref","sbom_ref")
        require(purl in packages and purl not in components and ref not in refs,"sbom_purl")
        refs.add(ref)
        require((c.get("name"),c.get("version"))==packages[purl][:2],"sbom_identity")
        expressions = c.get("licenses",[])
        require(type(expressions) is list and all(type(x) is dict for x in expressions),
                "sbom_license")
        if not expressions:
            sbom_unknown += 1
        else:
            # This pinned pilot uses CycloneDX expression entries. Other
            # representational forms HOLD rather than guessing equivalence.
            require(len(expressions)==1 and type(expressions[0].get("expression")) is str,
                    "sbom_license")
            exp = expressions[0]["expression"]
            require(exp == packages[purl][2],"sbom_license_mismatch")
            sbom_unknown += int(license_unknown(exp))
        components[purl]=ref
    require(set(components)==set(packages),"sbom_package_coverage")
    dependency_rows = list_field(bom,"dependencies","sbom_dependencies")
    dep_refs=set()
    root_edges = []
    for row in dependency_rows:
        require(type(row) is dict,"sbom_dependencies")
        ref=text_field(row,"ref","sbom_ref")
        # CycloneDX 1.6 permits a dependency node without declared edges (the
        # pinned pilot emits this for its leaf). Never infer actual completeness.
        edges=row.get("dependsOn",[])
        require(type(edges) is list,"sbom_dependencies")
        require(ref in refs and ref not in dep_refs
                and all(type(r) is str and r in refs for r in edges)
                and len(edges)==len(set(edges)),"sbom_dependency_ref")
        dep_refs.add(ref)
        if ref == root_ref:
            root_edges = edges
    require(dep_refs==refs,"sbom_dependency_coverage")
    # This exact first-party observation must also be a direct root edge.
    require(unversioned_purl is None or components[unversioned_purl] in root_edges,
            "sbom_dependency_ref")
    return {"verified_files":len(seen),
            "report_digest_verified_files":len(seen)-source_only_ignored_empty_files,
            "source_only_ignored_empty_files":source_only_ignored_empty_files,
            "declared_packages":len(packages),
            "unversioned_first_party_roots":int(unversioned_purl is not None),
            "sbom_components":len(components),"unknown_file_licenses":unknown_files,
            "unknown_package_licenses":unknown_packages,"unknown_sbom_licenses":sbom_unknown,
            "license_alerts":alerts,"license_expression_classification":"opaque_marker_heuristic",
            "purl_structure_scope":("conservative_versioned_subset_plus_unversioned_private_root"
                                    if unversioned_purl is not None else "conservative_versioned_subset"),
            "license_json_sha256":digest(license_raw),
            "cyclonedx_json_sha256":digest(bom_raw),
            "status":"REVIEW_REQUIRED" if unknown_files or unknown_packages or sbom_unknown
                     or alerts or not packages or unversioned_purl is not None
                     else "SCOPED_RECEIPT_VALIDATED"}


def docker_environment():
    # No inherited Docker contexts/remote host or plugin auth environment.
    return {"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":"/nonexistent",
            "DOCKER_CONFIG":"/nonexistent","LANG":"C.UTF-8"}


def manifest_relationship(index, child):
    # Exact immutable public OCI metadata, not a digest alias or registry tag.
    require(type(index) is dict and type(index.get("schemaVersion")) is int
            and index["schemaVersion"] == 2 and index.get("mediaType") == INDEX_MEDIA
            and type(index.get("manifests")) is list, "image_identity")
    require(all(type(row) is dict for row in index["manifests"]), "image_identity")
    selected = [row for row in index["manifests"]
                if type(row.get("platform")) is dict
                and row["platform"].get("os") == "linux"
                and row["platform"].get("architecture") == "amd64"]
    require(len(selected) == 1 and selected[0].get("platform") ==
            {"architecture": "amd64", "os": "linux"}
            and selected[0].get("digest") == MANIFEST
            and selected[0].get("mediaType") == MANIFEST_MEDIA
            and type(selected[0].get("size")) is int
            and selected[0]["size"] == MANIFEST_SIZE, "image_identity")
    require(type(child) is dict and type(child.get("schemaVersion")) is int
            and child["schemaVersion"] == 2 and child.get("mediaType") == MANIFEST_MEDIA
            and type(child.get("config")) is dict, "image_identity")
    config = child["config"]
    require(config.get("digest") == IMAGE_ID and config.get("mediaType") == CONFIG_MEDIA
            and type(config.get("size")) is int and config["size"] == CONFIG_SIZE,
            "image_identity")


def verify_manifest_binding(index_raw, child_raw):
    require(type(index_raw) is bytes and len(index_raw) == INDEX_SIZE
            and "sha256:" + digest(index_raw) == INDEX_DIGEST, "image_identity")
    require(type(child_raw) is bytes and len(child_raw) == MANIFEST_SIZE
            and "sha256:" + digest(child_raw) == MANIFEST, "image_identity")
    try:
        index = json.loads(index_raw, object_pairs_hook=unique_pairs, parse_constant=no_constant)
        child = json.loads(child_raw, object_pairs_hook=unique_pairs, parse_constant=no_constant)
    except (ValueError, TypeError, RecursionError):
        raise Hold("image_identity") from None
    manifest_relationship(index, child)


def local_manifest_binding():
    directory = Path(__file__).resolve().parents[1] / "verification/scancode-license/oci"
    with (directory / "index.json").open("rb") as stream:
        index_raw = stream.read(INDEX_SIZE + 1)
    with (directory / "amd64-manifest.json").open("rb") as stream:
        child_raw = stream.read(MANIFEST_SIZE + 1)
    verify_manifest_binding(index_raw, child_raw)


def inspect_common(rows):
    require(type(rows) is list and len(rows) == 1 and type(rows[0]) is dict,
            "image_identity")
    row = rows[0]
    require(type(row.get("RepoDigests")) is list
            and all(type(ref) is str for ref in row["RepoDigests"])
            and IMAGE in row["RepoDigests"], "image_identity")
    require(row.get("Os") == "linux" and row.get("Architecture") == "amd64"
            and type(row.get("Config")) is dict and row["Config"].get("User") == "app",
            "image_identity")
    return row


def exact_descriptor(row, media, oid, size):
    descriptor = row.get("Descriptor")
    return (type(descriptor) is dict and descriptor.get("digest") == oid
            and descriptor.get("mediaType") == media
            and type(descriptor.get("size")) is int and descriptor["size"] == size)


def verify_image_identity(read_image, binding_check):
    # Legacy and containerd expose different, documented Id meanings.
    # No generic alternative Id, label, tag, alternate digest or platform.
    index = inspect_common(read_image(False))
    if index.get("Id") == IMAGE_ID:
        require(index.get("Descriptor") is None, "image_identity")
        return "legacy-config-id", IMAGE_ID
    require(index.get("Id") == INDEX_DIGEST
            and exact_descriptor(index, INDEX_MEDIA, INDEX_DIGEST, INDEX_SIZE),
            "image_identity")
    binding_check()
    selected = inspect_common(read_image(True))
    require(selected.get("Id") == MANIFEST
            and exact_descriptor(selected, MANIFEST_MEDIA, MANIFEST, MANIFEST_SIZE),
            "image_identity")
    # The explicit target is the exact platform manifest, not the config Id.
    return "containerd-platform-manifest", MANIFEST


def inspect_args(platform):
    return [*DOCKER, "image", "inspect",
            *(["--platform", "linux/amd64"] if platform else []), IMAGE]


def inspect_image():
    require(sys.platform=="linux" and stat.S_ISSOCK(Path("/var/run/docker.sock").stat().st_mode),
            "local_linux_docker_required")

    def read_image(platform):
        res = subprocess.run(inspect_args(platform), env=docker_environment(),
                             capture_output=True, check=False, timeout=15)
        require(res.returncode == 0, "pinned_image_unavailable")
        require(0 < len(res.stdout) <= 1024 * 1024, "image_identity")
        try:
            return json.loads(res.stdout, object_pairs_hook=unique_pairs,
                              parse_constant=no_constant)
        except (ValueError, TypeError, RecursionError):
            raise Hold("image_identity") from None

    return verify_image_identity(read_image, local_manifest_binding)


def docker_args(snapshot,name,sbom):
    path=str(snapshot)
    require("," not in path and "\n" not in path,"snapshot_mount_path")
    return [*DOCKER,"run","--rm","--name",name,"--pull","never","--platform","linux/amd64",
            "--network","none","--cap-drop","ALL","--security-opt","no-new-privileges",
            "--pids-limit","256","--memory","3g","--cpus","2","--mount",
            f"type=bind,source={path},target=/codedrop,readonly",
            IMAGE,"run","scan_codebase","/codedrop",*(["--format","cyclonedx"] if sbom else [])]


def scan_local(snapshot,sbom):
    import resource  # actual execution Linux only, fake runner never imports this
    name="mana-scancode-"+uuid.uuid4().hex
    args=docker_args(snapshot,name,sbom)

    def cap_child():
        resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_REPORT,MAX_REPORT))
    # Child writes only two private temporary files with a finite file-size limit.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        completed=False
        try:
            result=subprocess.run(args,env=docker_environment(),stdout=output,stderr=errors,
                                  check=False,timeout=180,preexec_fn=cap_child)
            completed=result.returncode==0
            require(completed,"scan_process_failed")
            output.seek(0)
            raw=output.read(MAX_REPORT+1)
            require(0<len(raw)<=MAX_REPORT,"report_bound")
            return raw
        finally:
            # If execution did not complete, only stop this unique owned name;
            # --rm removes it on exit. Verify no container remains.
            if not completed:
                subprocess.run([*DOCKER,"stop","--time","2",name],env=docker_environment(),
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                               check=False,timeout=10)
                remaining=subprocess.run([*DOCKER,"ps","--all","--filter","name=^/"+name+"$",
                                          "--format","{{.Names}}"],env=docker_environment(),
                                         capture_output=True,check=False,timeout=10)
                require(remaining.returncode==0 and not remaining.stdout.strip(),
                        "container_cleanup_unverified")


def image_receipt(mode, observed_id):
    require((mode, observed_id) in (("legacy-config-id", IMAGE_ID),
                                   ("containerd-platform-manifest", MANIFEST)),
            "image_identity")
    return {"image_identity_mode": mode, "local_image_id": observed_id,
            "pinned_config_digest": IMAGE_ID,
            "config_digest_observation": ("inspect_id" if mode == "legacy-config-id"
                                          else "pinned_manifest_binding")}


def authority(info):
    return {**info,"security_pass":False,"legal_compliance_pass":False,
            "dependency_completeness_verified":False,"vulnerabilities_scanned":False,"spdx_syntax_verified":False,
            "remote_source_authenticated":False,"upload_performed":False,
            "actual_repo_scan_authorized_by_receipt":False}


def run(prepared, output, *, scanner=scan_local, image_check=inspect_image, temp_parent=None):
    summary,manifest,files=prepared
    require(output.is_absolute() and output.parent.is_dir()
            and output.parent.resolve()==output.parent.absolute() and not output.exists()
            and not output.is_symlink(), "output_destination")
    identity = image_receipt(*image_check())
    with tempfile.TemporaryDirectory(prefix="manual-license-",dir=temp_parent) as tmp:
        snapshot=Path(tmp)/"source"
        write_snapshot(snapshot,files)
        snapshot_unchanged(snapshot,manifest)
        license_raw=scanner(snapshot,False)
        snapshot_unchanged(snapshot,manifest)
        bom_raw=scanner(snapshot,True)
        snapshot_unchanged(snapshot,manifest)
        result=authority({**summary,**validate_reports(license_raw,bom_raw,manifest,source_files=files),
                          "image":IMAGE,"platform_manifest":MANIFEST,
                          **identity,"mode":"manual-local",
                          "source_manifest_sha256":digest(json_bytes(manifest))})
        # Only validated raw reports and bounded sanitized summary, in a new
        # private directory. No overwrite, no remote path, no telemetry.
        output.mkdir(mode=0o700)
        for name,data in (("license.json",license_raw),("cyclonedx.json",bom_raw),
                          ("source-manifest.json",json_bytes(manifest)),
                          (".receipt.pending",json_bytes(result))):
            fd=os.open(output/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as stream:
                stream.write(data)
        # A receipt is visible only after every artifact has been written.
        # The destination directory is newly created and private.
        (output/".receipt.pending").rename(output/"receipt.json")
        return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repository",required=True)
    p.add_argument("--checkout",type=Path,required=True)
    p.add_argument("--sha",required=True)
    p.add_argument("--execute-local",action="store_true")
    p.add_argument("--confirm-sha")
    p.add_argument("--output-dir",type=Path)
    a=p.parse_args(argv)
    try:
        require((not a.execute_local and a.confirm_sha is None and a.output_dir is None)
                or (a.execute_local and a.confirm_sha==a.sha and a.output_dir is not None),
                "manual_execution_confirmation")
        prepared=prepare(a.checkout,a.repository,a.sha)
        if not a.execute_local:
            result=authority({**prepared[0],"status":"PREVIEW_ONLY","image":IMAGE,
                              "platform_manifest":MANIFEST,"mode":"preview",
                              "scanner_invocations":0})
            code=0
        else:
            require(sys.platform=="linux","local_linux_docker_required")
            output=a.output_dir
            require(output.is_absolute() and not output.resolve().is_relative_to(a.checkout.resolve()),
                    "output_destination")
            result=run(prepared,output,temp_parent="/tmp")
            code=2 if result["status"]=="REVIEW_REQUIRED" else 0
    except Hold as e:
        result,code=authority({"status":"HOLD","reason":str(e)}),2
    except (OSError,ValueError,TypeError,KeyError,UnicodeError,subprocess.SubprocessError,
            RecursionError,OverflowError):
        # Never leak path, stdout/stderr, source text, findings or error arguments.
        result,code=authority({"status":"HOLD","reason":"local_input_or_receipt_unavailable"}),2
    print(json.dumps(result,sort_keys=True))
    return code


if __name__=="__main__":
    raise SystemExit(main())
