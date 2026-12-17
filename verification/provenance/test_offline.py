"""Synthetic local Git integration and a finite model of the release policy."""

import itertools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

CHECK = Path(__file__).resolve().with_name("check.py")


def run(*cmd, reject=None):
    result = subprocess.run(cmd, capture_output=True, timeout=30)
    if reject is None:
        if result.returncode:
            raise RuntimeError(result.stderr)
    elif result.returncode != 1 or result.stderr.strip() != f"Rejected: {reject}".encode():
        raise AssertionError((reject, result.stderr))
    return result.stdout


def git(*args):
    return run("git", *args)


def model():
    # repo, tag binding, commit signer, tag signer, source, proof, time, protections
    states = list(itertools.product((False, True, None), repeat=8))
    oracle = {(True,) * 8}
    accepted = {s for s in states if all(x is True for x in s)}
    if accepted != oracle:
        raise AssertionError("policy")
    for i in range(8):
        mutant = {s for s in states if all(x is True for x in s[:i] + s[i + 1:])}
        if len(mutant - oracle) != 2:
            raise AssertionError("missing counterexample")
    print("Model: 6561 states, one eligible, 8/8 omitted checks detected")


def fixture():
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                      GIT_ALLOW_PROTOCOL="file", GIT_ATTR_NOSYSTEM="1", HOME=os.getcwd())
    git("init", "-q")
    for key, value in (("user.name", "Synthetic"), ("user.email", "test@example.invalid"),
                       ("gpg.format", "ssh"), ("user.signingkey", str(Path("one").resolve()))):
        git("config", key, value)
    for key in ("one", "two"):
        run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key)
        Path(key + ".allowed").write_bytes(b"release " + Path(key + ".pub").read_bytes())
    Path("file").write_bytes(b"abc")
    git("add", "file")
    git("commit", "-qS", "-m", "fixture")
    sha = git("rev-parse", "HEAD").decode().strip()
    git("tag", "-s", "v1", "-m", "fixture")
    Path("source").write_bytes(git("archive", "HEAD"))
    Path("proof").write_bytes(b"abc")
    args = dict(repo="test/synthetic", tag="v1", commit=sha, signers="one.allowed",
                archive="source", evidence="proof")

    def check(reason=None, candidate=False, **changes):
        flags = [v for k, val in (args | changes).items() for v in ("--" + k, val)]
        mode = ["--candidate"] if candidate else ["--expected", "reference"]
        return run(sys.executable, CHECK, *flags, *mode, reject=reason)

    # Independent GNU digest and published SHA-256 known answer for abc.
    expected = dict(repository="test/synthetic", tag="v1", commit=sha,
                    tag_object=git("rev-parse", "v1").decode().strip(),
                    source_sha256=run("sha256sum", "source").decode().split()[0],
                    evidence_sha256="ba7816bf8f01cfea414140de5dae2223"
                                    "b00361a396177a9cb410ff61f20015ad")
    if json.loads(check(candidate=True)) != expected:
        raise AssertionError("oracle")
    Path("reference").write_bytes(
        (json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    check()
    check("record mismatch", repo="test/copy")
    check("tag signature", signers="two.allowed")
    check("full ID", commit=sha[:8])
    check("tag binding", commit="0" * 40)
    check("missing tag", tag="missing")
    git("update-ref", "refs/tags/alias", expected["tag_object"])
    check("tag binding", tag="alias")
    git("tag", "light")
    check("tag binding", tag="light")
    git("tag", "-a", "plain", "-m", "unsigned")
    check("SSH tag required", tag="plain")
    Path("bad").write_bytes(b"abd")
    check("archive mismatch", archive="bad")
    check("record mismatch", evidence="bad")
    git("config", "user.signingkey", str(Path("two").resolve()))
    git("commit", "--amend", "-qS", "--no-edit", "--author=Other <other@example.invalid>")
    rewritten = git("rev-parse", "HEAD").decode().strip()
    git("tag", "-s", "copy", "-m", "rewrite")
    check("tag signature", tag="copy", commit=rewritten)
    git("config", "user.signingkey", str(Path("one").resolve()))
    git("tag", "-s", "trusted", "-m", "trusted tag only")
    check("commit signature", tag="trusted", commit=rewritten)
    git("commit", "--allow-empty", "-qm", "unsigned")
    git("tag", "-s", "unsigned", "-m", "fixture")
    check("SSH commit required", tag="unsigned", commit=git("rev-parse", "HEAD").decode().strip())
    print("Git: candidate and authenticated fixture match, 13 expected rejections")


if __name__ == "__main__":
    model()
    for name in list(os.environ):
        if name.startswith(("GIT_", "SSH_")):
            del os.environ[name]
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as directory:
        try:
            os.chdir(directory)
            fixture()
        finally:
            os.chdir(original)
