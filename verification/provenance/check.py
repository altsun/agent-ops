"""Emit a candidate record or compare with an independently authenticated record."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as stream:
        require(os.fstat(stream.fileno()).st_size > 0, "empty input")
        return hashlib.file_digest(stream, "sha256").hexdigest()


# Official GitHub Docs explicitly identifies https://github.com/web-flow.gpg
# as the public key for GitHub's web-interface commit signatures. The observed
# bundle contains an expired old key and this current primary/signing key.
# Rotation, different key bytes or unknown signer require new reviewed policy.
WEBFLOW_FINGERPRINT = "968479A1AFF927E37D1A566BB5690EEEBB952194"
WEBFLOW_KEY_SHA256 = "6e8af687f60cf3f403151c8fb1b26e95e6f9e424ca60cc8f3787bd4466a3ef84"
WEBFLOW_NAMESPACE = "agent-ops-github-merge-authority-v1"
WEBFLOW_AUTHORITY_FIELDS = {
    "schema_version", "repository", "tag", "tag_object", "commit", "base_parent",
    "pr_head", "reviewed_tree", "pull_request_number", "github_signer_fingerprint",
    "github_key_sha256", "signature_created_epoch", "key_observed_at", "expires_at",
    "source_sha256", "evidence_sha256",
}
WEBFLOW_CI_FIELDS = {"ci_evidence_sha256", "ci_run_id", "ci_run_attempt"}
WEBFLOW_CI_ARGS = ("github_merge_ci_sha256", "github_merge_ci_run_id", "github_merge_ci_run_attempt")
WEBFLOW_ARGS = ("github_merge_authority", "github_merge_signature",
                "github_merge_principal", "github_webflow_key")


def read_bounded(path, limit):
    with path.open("rb") as stream:
        value = stream.read(limit + 1)
    require(0 < len(value) <= limit, "GitHub merge external input size")
    return value


def parse_webflow_authority(raw):
    require(0 < len(raw) <= 16384, "GitHub merge authority size")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate GitHub merge authority key")
            result[key] = value
        return result
    def invalid(_):
        raise ValueError("noninteger GitHub merge authority number")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                           parse_float=invalid, parse_constant=invalid)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid GitHub merge authority JSON") from error
    require(isinstance(value, dict) and set(value) in (WEBFLOW_AUTHORITY_FIELDS,
            WEBFLOW_AUTHORITY_FIELDS | WEBFLOW_CI_FIELDS),
            "GitHub merge authority fields")
    canonical = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    require(raw == canonical, "noncanonical GitHub merge authority")
    require(type(value["schema_version"]) is int and value["schema_version"] == 1,
            "GitHub merge authority schema")
    for key in ("pull_request_number", "signature_created_epoch", "key_observed_at", "expires_at"):
        require(type(value[key]) is int and value[key] > 0, "GitHub merge authority integer")
    if WEBFLOW_CI_FIELDS <= set(value):
        require(isinstance(value["ci_evidence_sha256"], str)
                and re.fullmatch(r"[0-9a-f]{64}", value["ci_evidence_sha256"]),
                "GitHub merge authority CI digest")
        require(type(value["ci_run_id"]) is int and value["ci_run_id"] > 0
                and type(value["ci_run_attempt"]) is int and value["ci_run_attempt"] == 1,
                "GitHub merge authority CI run identity")
    return value


def verify_ci_authority(authority, args):
    """Final release gate passes the digest/id/attempt of its one parsed CI receipt."""
    values = [getattr(args, field, None) for field in WEBFLOW_CI_ARGS]
    final = all(value is not None for value in values)
    require(final or all(value is None for value in values), "incomplete GitHub merge CI binding")
    require(final == (WEBFLOW_CI_FIELDS <= set(authority)), "GitHub merge CI authority mode")
    if final:
        digest_value, run_id, attempt = values
        require(isinstance(digest_value, str) and re.fullmatch(r"[0-9a-f]{64}", digest_value)
                and type(run_id) is int and run_id > 0 and type(attempt) is int and attempt == 1,
                "GitHub merge CI receipt identity")
        require(digest_value == authority["ci_evidence_sha256"] and run_id == authority["ci_run_id"]
                and attempt == authority["ci_run_attempt"], "GitHub merge CI authority identity")


def extract_webflow_commit(raw, object_id):
    """Git OpenPGP signs raw commit bytes with the one gpgsig header removed."""
    require(re.fullmatch(r"[0-9a-f]{40}", object_id) is not None, "GitHub merge object format")
    require(hashlib.sha1(b"commit " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            == object_id, "GitHub merge raw object identity")
    header, sep, message = raw.partition(b"\n\n")
    require(bool(sep), "GitHub merge commit headers")
    lines = header.split(b"\n")
    signatures = [i for i, line in enumerate(lines)
                  if line.startswith(b"gpgsig ") or line.startswith(b"gpgsig-")]
    require(len(signatures) == 1 and lines[signatures[0]].startswith(b"gpgsig "),
            "GitHub merge signature header")
    i = signatures[0]
    armor = [lines[i][len(b"gpgsig "):]]
    j = i + 1
    while j < len(lines) and lines[j].startswith(b" "):
        armor.append(lines[j][1:])
        j += 1
    require(armor[0] == b"-----BEGIN PGP SIGNATURE-----"
            and (armor[-1] == b"-----END PGP SIGNATURE-----"
                 or armor[-2:] == [b"-----END PGP SIGNATURE-----", b""])
            and armor.count(b"-----BEGIN PGP SIGNATURE-----") == 1
            and armor.count(b"-----END PGP SIGNATURE-----") == 1,
            "GitHub merge signature armor")
    unsigned = lines[:i] + lines[j:]
    tree = [line[5:] for line in unsigned if line.startswith(b"tree ")]
    parents = [line[7:] for line in unsigned if line.startswith(b"parent ")]
    committers = [line for line in unsigned if line.startswith(b"committer ")]
    require(len(tree) == 1 and len(parents) == 2 and parents[0] != parents[1],
            "GitHub merge parent shape")
    require(all(re.fullmatch(rb"[0-9a-f]{40}", value) for value in tree + parents),
            "GitHub merge object shape")
    require(len(committers) == 1, "GitHub merge committer")
    committer = re.fullmatch(rb"committer GitHub <noreply@github\.com> ([0-9]+) [+-][0-9]{4}",
                             committers[0])
    require(committer is not None, "GitHub web-flow committer")
    return (b"\n".join(unsigned) + b"\n\n" + message, b"\n".join(armor) + b"\n",
            tree[0].decode(), [p.decode() for p in parents], int(committer.group(1)))


def webflow_status(stdout, expected_epoch):
    """Public gpgv status is a strict allowlist, never just exit code/GOODSIG."""
    rows = stdout.decode("ascii", errors="strict").splitlines()
    prefix = "[GNUPG:] "
    require(all(line.startswith(prefix) for line in rows), "unexpected GitHub signature status")
    values = [line[len(prefix):].split() for line in rows]
    require(all(row and row[0] in {"NEWSIG", "KEY_CONSIDERED", "SIG_ID", "GOODSIG", "VALIDSIG",
                                  "VERIFICATION_COMPLIANCE_MODE"}
                for row in values), "rejected GitHub signature status")
    compliance = [row[1:] for row in values if row[0] == "VERIFICATION_COMPLIANCE_MODE"]
    require(len(compliance) <= 1 and all(row == ["23"] for row in compliance),
            "GitHub signature compliance status")
    valid = [row[1:] for row in values if row[0] == "VALIDSIG"]
    good = [row[1:] for row in values if row[0] == "GOODSIG"]
    require(len(valid) == len(good) == 1 and len(valid[0]) == 10
            and good[0] and good[0][0] == WEBFLOW_FINGERPRINT[-16:],
            "GitHub signature witness count")
    sig = valid[0]
    expected_date = datetime.fromtimestamp(expected_epoch, timezone.utc).date().isoformat()
    require(sig[1] == expected_date, "GitHub signature UTC date")
    require(good[0] == [WEBFLOW_FINGERPRINT[-16:], "GitHub", "<noreply@github.com>"],
            "GitHub signature user identity")
    ids = [row[1:] for row in values if row[0] == "SIG_ID"]
    require(len(ids) <= 1 and all(len(row) == 3 and re.fullmatch(r"[A-Za-z0-9+/]{27}", row[0])
            and row[1:] == [expected_date, str(expected_epoch)] for row in ids),
            "GitHub signature ID status")
    require(sig[0] == sig[9] == WEBFLOW_FINGERPRINT
            and sig[2] == str(expected_epoch) and sig[3:9] == ["0", "4", "0", "1", "8", "00"],
            "GitHub signature fingerprint or policy")
    considered = [row[1:] for row in values if row[0] == "KEY_CONSIDERED"]
    require([row[1:] for row in values if row[0] == "NEWSIG"] == [[]]
            and len(considered) <= 2 and all(row == [WEBFLOW_FINGERPRINT, "0"] for row in considered),
            "GitHub signature key status")


def webflow_key_state(stdout, epoch):
    """gpgv assumes keyring trust; independently inspect supplied key metadata."""
    rows = [line.split(":") for line in stdout.decode("ascii", errors="strict").splitlines()]
    candidates = []
    for row, next_row in zip(rows, rows[1:]):
        if (len(row) >= 12 and row[0] == "pub" and len(next_row) >= 10
                and next_row[0] == "fpr" and next_row[9] == WEBFLOW_FINGERPRINT):
            candidates.append(row)
    require(len(candidates) == 1, "GitHub public key fingerprint")
    row = candidates[0]
    require(row[1] == "-" and row[6] in ("", "0") and "D" not in row[11],
            "GitHub public key expired revoked or disabled")
    require(row[2:6] == ["4096", "1", WEBFLOW_FINGERPRINT[-16:], "1705428342"]
            and {"s", "S"} <= set(row[11]) and epoch >= 1705428342,
            "GitHub public key metadata")


def verify_webflow_signature(payload, armor, key, epoch, env):
    require(hashlib.sha256(key).hexdigest() == WEBFLOW_KEY_SHA256, "GitHub public key pin")
    with tempfile.TemporaryDirectory(prefix="release-webflow-public-") as directory:
        root = Path(directory)
        root.chmod(0o700)
        (root / "key.asc").write_bytes(key)
        (root / "signature.asc").write_bytes(armor)
        (root / "payload.bin").write_bytes(payload)
        isolated = dict(env, GNUPGHOME=directory)
        for name in ("GPG_AGENT_INFO", "SSH_AUTH_SOCK"):
            isolated.pop(name, None)
        shown = subprocess.run(
            ["gpg", "--homedir", directory, "--no-options", "--batch", "--no-tty",
             "--with-colons", "--import-options", "show-only", "--dry-run", "--import", "key.asc"],
            cwd=root, env=isolated, capture_output=True, timeout=30, check=False,
        )
        require(shown.returncode == 0, "GitHub public key metadata unavailable")
        webflow_key_state(shown.stdout, epoch)
        decoded = subprocess.run(
            ["gpg", "--homedir", directory, "--no-options", "--batch", "--no-tty",
             "--dearmor", "--output", "webflow.gpg", "key.asc"],
            cwd=root, env=isolated, capture_output=True, timeout=30, check=False,
        )
        require(decoded.returncode == 0 and (root / "webflow.gpg").is_file(),
                "GitHub public key decode")
        verified = subprocess.run(
            ["gpgv", "--homedir", directory, "--keyring", "webflow.gpg", "--status-fd", "1",
             "signature.asc", "payload.bin"],
            cwd=root, env=isolated, capture_output=True, timeout=30, check=False,
        )
        require(verified.returncode == 0, "GitHub cryptographic signature")
        webflow_status(verified.stdout, epoch)


def verify_github_merge(args, raw, oid, git, env):
    require(args.repo == "altsun/agent-ops", "GitHub merge repository scope")
    authority_raw = read_bounded(args.github_merge_authority, 16384)
    authority = parse_webflow_authority(authority_raw)
    verify_ci_authority(authority, args)
    payload, armor, tree, parents, epoch = extract_webflow_commit(raw, args.commit)
    # External owner-authorized receipt binds exact direct SSH tag, both reviewed
    # parent commits/tree and every artifact input. Its signature is independent
    # of GitHub's web-flow key and is verified with the existing allowed signers.
    expected = {
        "repository": args.repo, "tag": args.tag, "tag_object": oid, "commit": args.commit,
        "base_parent": parents[0], "pr_head": parents[1], "reviewed_tree": tree,
        "github_signer_fingerprint": WEBFLOW_FINGERPRINT, "github_key_sha256": WEBFLOW_KEY_SHA256,
        "signature_created_epoch": epoch, "source_sha256": digest(args.archive),
        "evidence_sha256": digest(args.evidence),
    }
    require(all(authority[key] == value for key, value in expected.items()),
            "GitHub merge authority identity")
    now = int(time.time())
    observed, expires = authority["key_observed_at"], authority["expires_at"]
    require(epoch <= observed <= now <= expires and 0 < expires - observed <= 86400,
            "GitHub merge authority stale or future")
    require(re.fullmatch(r"[A-Za-z0-9_.@-]+", args.github_merge_principal),
            "GitHub merge authority principal")
    signature = read_bounded(args.github_merge_signature, 16384)
    with tempfile.TemporaryDirectory(prefix="release-webflow-authority-") as directory:
        signature_path = Path(directory) / "authority.sig"
        signature_path.write_bytes(signature)
        signed = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", str(args.signers.resolve()),
             "-I", args.github_merge_principal, "-n", WEBFLOW_NAMESPACE,
             "-s", str(signature_path)],
            input=authority_raw, env=env, capture_output=True, timeout=30, check=False,
        )
        require(signed.returncode == 0, "GitHub merge authority signature")
    reviewed = git("rev-parse", parents[1] + "^{tree}")
    require(reviewed.returncode == 0 and reviewed.stdout.decode().strip() == tree,
            "GitHub merge reviewed tree mismatch")
    require(git("merge-base", "--is-ancestor", parents[0], parents[1]).returncode == 0,
            "GitHub merge reviewed base ancestry")
    verified_tree = git("rev-parse", args.commit + "^{tree}")
    require(verified_tree.returncode == 0 and verified_tree.stdout.decode().strip() == tree,
            "GitHub merge tree mismatch")
    verify_webflow_signature(payload, armor, read_bounded(args.github_webflow_key, 65536), epoch, env)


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
    ref = "refs/tags/" + args.tag
    require(git("check-ref-format", ref).returncode == 0, "tag name")
    resolved = git("show-ref", "--verify", "--hash", ref)
    require(resolved.returncode == 0, "missing tag")
    oid = resolved.stdout.decode().strip()
    tag = git("cat-file", "tag", oid)
    header = f"object {args.commit}\ntype commit\ntag {args.tag}\n".encode()
    require(tag.returncode == 0 and tag.stdout.startswith(header), "tag binding")
    require(b"\n-----BEGIN SSH SIGNATURE-----\n" in tag.stdout, "SSH tag required")
    commit = git("cat-file", "commit", args.commit)
    headers = commit.stdout.partition(b"\n\n")[0]
    ssh_commit = commit.returncode == 0 and re.search(
        rb"\ngpgsig(?:-sha256)? -----BEGIN SSH SIGNATURE-----\n", headers
    )
    provided = [getattr(args, key, None) is not None for key in WEBFLOW_ARGS]
    require(all(provided) or not any(provided), "incomplete GitHub merge authority")
    if not any(provided):
        require(not any(getattr(args, key, None) is not None for key in WEBFLOW_CI_ARGS),
                "GitHub merge CI without authority")
        require(ssh_commit, "SSH commit required")
    require(git("verify-tag", oid).returncode == 0, "tag signature")
    if any(provided):
        require(not ssh_commit and commit.returncode == 0, "GitHub merge commit required")
        verify_github_merge(args, commit.stdout, oid, git, env)
    else:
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
    for key in ("github-merge-authority", "github-merge-signature", "github-webflow-key"):
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--github-merge-principal")
    parser.add_argument("--github-merge-ci-sha256")
    parser.add_argument("--github-merge-ci-run-id", type=int)
    parser.add_argument("--github-merge-ci-run-attempt", type=int)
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
