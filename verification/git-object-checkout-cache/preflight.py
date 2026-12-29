"""Synthetic-only offline Git bundle cache preflight; never pushes or runs source code."""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

MAX_BUNDLE = 256 * 1024 * 1024
MAX_JSON = 64 * 1024
MAX_OBJECTS = 100_000
SOURCE_KEYS = {"schema", "repository", "ref", "base", "tree", "locks"}
RECEIPT_KEYS = {"schema", "source", "bundle_sha256"}
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
CHILD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
SEGMENT = re.compile(r"[A-Za-z0-9_.-]{1,100}\Z")
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}


class Hold(ValueError):
    """Named refusal; do not emit raw Git errors or filesystem paths."""


def require(ok, reason):
    if not ok:
        raise Hold(reason)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_key")
        result[key] = value
    return result


def safe_path(value):
    if not isinstance(value, str) or len(value) > 240:
        return False
    parts = value.split("/")
    return bool(
        PurePosixPath(value).as_posix() == value
        and all(
            SEGMENT.fullmatch(part)
            and part not in (".", "..")
            and not part.endswith(".")
            and part.lower() != ".git"
            and part.split(".")[0].upper() not in RESERVED
            for part in parts
        )
    )


def local_input(root, name):
    require(isinstance(name, str) and CHILD.fullmatch(name), "unsafe_input_name")
    path = root / name
    require(
        not path.is_symlink()
        and path.is_file()
        and path.resolve(strict=True).parent == root
        and stat.S_ISREG(path.stat().st_mode),
        "input_not_regular",
    )
    return path


def read_json(path):
    require(path.stat().st_size <= MAX_JSON, "json_size")
    try:
        return json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise Hold("json_invalid") from exc


def source_schema(value):
    require(isinstance(value, dict) and set(value) == SOURCE_KEYS, "source_schema")
    require(type(value["schema"]) is int and value["schema"] == 1, "source_schema")
    require(
        isinstance(value["repository"], str)
        and re.fullmatch(r"synthetic:[a-z0-9-]{1,40}", value["repository"])
        and value["ref"] == "refs/heads/main",
        "synthetic_scope",
    )
    require(
        all(isinstance(value[k], str) and HEX40.fullmatch(value[k]) for k in ("base", "tree")),
        "source_oid",
    )
    locks = value["locks"]
    require(isinstance(locks, dict) and 1 <= len(locks) <= 16, "lock_schema")
    require(
        all(
            safe_path(path) and isinstance(oid, str) and HEX40.fullmatch(oid)
            for path, oid in locks.items()
        )
        and len({p.lower() for p in locks}) == len(locks),
        "lock_schema",
    )
    return value


def cache_schema(value):
    require(isinstance(value, dict) and set(value) == RECEIPT_KEYS, "receipt_schema")
    require(type(value["schema"]) is int and value["schema"] == 1, "receipt_schema")
    source_schema(value["source"])
    require(
        isinstance(value["bundle_sha256"], str) and HEX64.fullmatch(value["bundle_sha256"]),
        "receipt_digest",
    )
    return value


def hash_bundle(path, copy_to=None):
    require(0 < path.stat().st_size <= MAX_BUNDLE, "bundle_size")
    digest = hashlib.sha256()
    seen = 0
    with path.open("rb") as data:
        if copy_to is None:
            while block := data.read(1024 * 1024):
                seen += len(block)
                require(seen <= MAX_BUNDLE, "bundle_size")
                digest.update(block)
        else:
            with copy_to.open("xb") as target:
                while block := data.read(1024 * 1024):
                    seen += len(block)
                    require(seen <= MAX_BUNDLE, "bundle_size")
                    target.write(block)
                    digest.update(block)
    require(seen > 0, "bundle_size")
    return digest.hexdigest(), seen


class Git:
    def __init__(self, scratch):
        executable = shutil.which("git")
        require(executable is not None, "git_missing")
        self.exe = str(Path(executable).resolve())
        self.template = scratch / "empty-template"
        self.template.mkdir()
        home = scratch / "home"
        home.mkdir()
        empty = home / "empty.gitconfig"
        empty.write_bytes(b"")
        # Do not inherit credential helpers, hooks, filters, global attributes, or Git env.
        self.env = {
            key: os.environ[key]
            for key in ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT")
            if key in os.environ
        }
        self.env.update(
            {
                "HOME": str(home),
                "USERPROFILE": str(home),
                "TEMP": str(scratch),
                "TMP": str(scratch),
                "LANG": "C",
                "LC_ALL": "C",
                "GIT_CONFIG_GLOBAL": str(empty),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_ALLOW_PROTOCOL": "file",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_NO_LAZY_FETCH": "1",
            }
        )

    def call(self, cwd, *args, reason, allowed=(0,)):
        try:
            result = subprocess.run(
                [self.exe, "-C", str(cwd), *args],
                env=self.env,
                capture_output=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise Hold(reason) from exc
        require(result.returncode in allowed, reason)
        return result

    def out(self, cwd, *args, reason):
        return self.call(cwd, *args, reason=reason).stdout


def tree_entries(git, checkout, base):
    entries = {}
    folded = {}
    raw = git.out(checkout, "ls-tree", "-r", "-z", "--full-tree", base, reason="tree_read")
    for item in raw.split(b"\0"):
        if not item:
            continue
        try:
            meta, path_b = item.split(b"\t", 1)
            mode, kind, oid = meta.decode("ascii").split()
            path = path_b.decode("ascii")
        except (ValueError, UnicodeError) as exc:
            raise Hold("unsupported_tree_entry") from exc
        require(
            mode in ("100644", "100755")
            and kind == "blob"
            and HEX40.fullmatch(oid)
            and safe_path(path),
            "unsupported_tree_entry",
        )
        parts = path.split("/")
        for count in range(1, len(parts) + 1):
            prefix = "/".join(parts[:count])
            identity = (prefix, count == len(parts))
            previous = folded.setdefault(prefix.lower(), identity)
            require(previous == identity, "portable_path_conflict")
        require(path not in entries, "unsupported_tree_entry")
        entries[path] = (mode, oid)
    require(bool(entries), "empty_tree")
    return entries


def verify_checkout(git, checkout, source):
    base = source["base"]
    require(
        git.out(checkout, "rev-parse", "HEAD", reason="base_missing").strip() == base.encode(),
        "base_mismatch",
    )
    require(
        git.out(checkout, "rev-parse", f"{base}^{{tree}}", reason="tree_missing").strip()
        == source["tree"].encode(),
        "tree_mismatch",
    )
    require(
        git.out(checkout, "rev-parse", "--is-shallow-repository", reason="git_identity").strip()
        == b"false",
        "shallow_checkout",
    )
    require(
        git.call(
            checkout,
            "config",
            "--local",
            "--get-regexp",
            r"^(extensions\.partialclone|remote\..*\.promisor)$",
            reason="partial_config",
            allowed=(0, 1),
        ).returncode
        == 1,
        "partial_checkout",
    )
    require(not (checkout / ".git/objects/info/alternates").exists(), "object_alternates")
    reachable = (
        git.out(
            checkout,
            "rev-list",
            "--objects",
            "--no-object-names",
            "--missing=print",
            base,
            reason="object_walk",
        )
        .decode("ascii")
        .splitlines()
    )
    require(
        0 < len(reachable) <= MAX_OBJECTS and all(HEX40.fullmatch(x) for x in reachable),
        "missing_objects",
    )
    git.out(checkout, "fsck", "--full", "--strict", "--no-dangling", reason="object_integrity")
    all_objects = (
        git.out(
            checkout,
            "cat-file",
            "--batch-all-objects",
            "--batch-check=%(objectname)",
            reason="object_inventory",
        )
        .decode("ascii")
        .splitlines()
    )
    require(set(all_objects) == set(reachable), "unexpected_objects")
    entries = tree_entries(git, checkout, base)
    for path, expected in source["locks"].items():
        require(path in entries, "lock_missing")
        mode, oid = entries[path]
        require(mode == "100644" and oid == expected, "lock_blob_mismatch")
    # Clone's generated origin points at the temporary verified snapshot; remove it.
    # This source-only checkout must not have remote write authority.
    git.out(checkout, "remote", "remove", "origin", reason="remote_remove")
    git.out(checkout, "switch", "--detach", base, reason="checkout_failed")
    require(
        git.out(
            checkout, "status", "--porcelain=v1", "--untracked-files=all", reason="checkout_status"
        )
        == b"",
        "dirty_checkout",
    )
    require(git.out(checkout, "remote", reason="remote_inventory") == b"", "remote_config")
    for path in source["locks"]:
        raw = git.out(checkout, "cat-file", "blob", entries[path][1], reason="lock_object_missing")
        file = checkout / path
        require(
            file.is_file() and not file.is_symlink() and file.read_bytes() == raw,
            "checkout_lock_bytes",
        )
    return len(reachable), len(entries)


def run(workspace, observation_name, receipt_name, bundle_name, keep=False):
    require(__debug__, "optimized_python_disabled")
    require(not workspace.is_symlink() and workspace.is_dir(), "workspace_not_directory")
    root = workspace.resolve(strict=True)
    require(len({observation_name, receipt_name, bundle_name}) == 3, "input_alias")
    observation = source_schema(read_json(local_input(root, observation_name)))
    receipt = cache_schema(read_json(local_input(root, receipt_name)))
    require(receipt["source"] == observation, "source_provenance_mismatch")
    cached = local_input(root, bundle_name)
    with tempfile.TemporaryDirectory(prefix="cache-preflight-", dir=root) as folder:
        scratch = Path(folder)
        snapshot = scratch / "verified.bundle"
        digest, size = hash_bundle(cached, snapshot)
        require(digest == receipt["bundle_sha256"], "bundle_digest_mismatch")
        git = Git(scratch)
        verifier = scratch / "empty-verifier"
        verifier.mkdir()
        git.out(verifier, "init", "--bare", f"--template={git.template}", reason="verifier_init")
        heads = git.out(verifier, "bundle", "list-heads", str(snapshot), reason="bundle_refs")
        expected_head = f"{observation['base']} {observation['ref']}\n".encode()
        require(heads == expected_head, "bundle_head_mismatch")
        # An incremental or missing-prerequisite bundle cannot verify in this empty repo.
        git.out(verifier, "bundle", "verify", str(snapshot), reason="bundle_not_complete")
        checkout = scratch / "checkout"
        git.out(
            scratch,
            "clone",
            "--no-checkout",
            "--no-tags",
            "--single-branch",
            "--branch",
            "main",
            f"--template={git.template}",
            "-c",
            "core.autocrlf=false",
            str(snapshot),
            str(checkout),
            reason="bundle_clone_failed",
        )
        objects, files = verify_checkout(git, checkout, observation)
        require(hash_bundle(cached) == (digest, size), "cache_changed")
        result = {
            "status": "SOURCE_READY",
            "base": observation["base"],
            "tree": observation["tree"],
            "bundle_sha256": digest,
            "bundle_bytes": size,
            "objects": objects,
            "files": files,
            "locks": observation["locks"],
            "checkout": None,
            "authority": {"push": False, "hook": False, "merge": False, "deploy": False},
        }
        if keep:
            # Only a freshly-created exclusive parent; never overwrite a named destination.
            output = Path(tempfile.mkdtemp(prefix="verified-checkout-", dir=root))
            checkout.rename(output / "repo")
            result["checkout"] = f"{output.name}/repo"
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--observation", default="observation.json")
    parser.add_argument("--receipt", default="receipt.json")
    parser.add_argument("--bundle", default="cache.bundle")
    parser.add_argument("--keep-checkout", action="store_true")
    args = parser.parse_args()
    try:
        result = run(
            args.workspace, args.observation, args.receipt, args.bundle, args.keep_checkout
        )
    except Hold as exc:
        print(json.dumps({"status": "HOLD", "reason": str(exc)}, sort_keys=True))
        return 1
    except (OSError, UnicodeError):
        # Generic fail-closed refusal; avoid printing paths/private data from exceptions.
        print(json.dumps({"status": "HOLD", "reason": "local_io_or_encoding"}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
