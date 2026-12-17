"""Emit a candidate record or compare with an independently authenticated record."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as stream:
        require(os.fstat(stream.fileno()).st_size > 0, "empty input")
        return hashlib.file_digest(stream, "sha256").hexdigest()


def record(args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_REPLACE_OBJECTS="1", GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1",
               GIT_TERMINAL_PROMPT="0", GIT_ATTR_NOSYSTEM="1")

    def git(*command, output=subprocess.PIPE):
        return subprocess.run(
            ["git", "-c", "gpg.format=ssh", "-c", "gpg.ssh.program=ssh-keygen",
             "-c", f"gpg.ssh.allowedSignersFile={args.signers.resolve()}",
             "-c", "gpg.minTrustLevel=fully", *command],
            env=env, stdout=output, stderr=subprocess.DEVNULL, timeout=60,
        )

    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo), "repo")
    require(re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", args.commit), "full ID")
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", args.tag), "tag name")
    ref = "refs/tags/" + args.tag
    resolved = git("show-ref", "--verify", "--hash", ref)
    require(resolved.returncode == 0, "missing tag")
    oid = resolved.stdout.decode().strip()
    tag = git("cat-file", "tag", oid)
    header = f"object {args.commit}\ntype commit\ntag {args.tag}\n".encode()
    require(tag.returncode == 0 and tag.stdout.startswith(header), "tag binding")
    require(b"\n-----BEGIN SSH SIGNATURE-----\n" in tag.stdout, "SSH tag required")
    commit = git("cat-file", "commit", args.commit)
    headers = commit.stdout.partition(b"\n\n")[0]
    require(commit.returncode == 0 and re.search(
        rb"\ngpgsig(?:-sha256)? -----BEGIN SSH SIGNATURE-----\n", headers
    ), "SSH commit required")
    require(git("verify-tag", oid).returncode == 0, "tag signature")
    require(git("verify-commit", args.commit).returncode == 0, "commit signature")
    with tempfile.TemporaryFile() as stream:
        source = git("archive", "--format=tar", args.commit, output=stream)
        require(source.returncode == 0 and stream.tell() > 0, "source archive")
        stream.seek(0)
        source_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    require(digest(args.archive) == source_hash, "archive mismatch")
    result = dict(repository=args.repo, tag=args.tag, tag_object=oid, commit=args.commit,
                  source_sha256=source_hash, evidence_sha256=digest(args.evidence))
    return (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("repo", "tag", "commit"):
        parser.add_argument("--" + key, required=True)
    for key in ("signers", "archive", "evidence"):
        parser.add_argument("--" + key, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--candidate", action="store_true")
    mode.add_argument("--expected", type=Path)
    options = parser.parse_args()
    try:
        data = record(options)
        if options.expected:
            require(options.expected.read_bytes() == data, "record mismatch")
            print("Signature and byte checks passed. Time and policy require separate review.")
        else:
            sys.stdout.buffer.write(data)
    except ValueError as error:
        parser.exit(1, f"Rejected: {error}\n")
    except (OSError, subprocess.SubprocessError):
        parser.exit(1, "Unavailable input or tool\n")
