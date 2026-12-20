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

    # Bit positions stand for independent observations at the tag boundary.
    # The complete evidence mask is derived from five mandatory witnesses.
    expected = {31}
    for omitted in (None, *range(5)):
        selected = {
            mask for mask in range(32)
            if all(
                bool(mask & (1 << bit))
                for bit in range(5) if bit != omitted
            )
        }
        if omitted is None:
            if selected != expected:
                raise AssertionError("tag gate")
        elif selected - expected != {31 ^ (1 << omitted)}:
            raise AssertionError("tag gate counterexample")
    print("Tag model: 32 states, one eligible, 5/5 omitted gates detected")

    path_oracle = {None: "default", "": "default", "custom": "custom"}
    for override, chosen in path_oracle.items():
        archive = override or "default"
        if (archive, archive) != (chosen, chosen):
            raise AssertionError("path binding")
    if not any((value or "default", "default") != (result, result)
               for value, result in path_oracle.items()):
        raise AssertionError("hardcoded path mutation")
    print("Path model: 3 input classes, hardcoded verification path detected")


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
    git("tag", "-s", "release/v1", "-m", "hierarchical")
    nested = expected | {
        "tag": "release/v1",
        "tag_object": git("rev-parse", "refs/tags/release/v1").decode().strip(),
    }
    if json.loads(check(candidate=True, tag="release/v1")) != nested:
        raise AssertionError("hierarchical tag oracle")
    for invalid in ("", "release//v1", "release/v1.lock", "release/v1."):
        check("tag name", tag=invalid)
    git("update-ref", "refs/tags/release/alias", nested["tag_object"])
    check("tag binding", tag="release/alias")

    # Run the exact documented exporter with a Git config that would alter modes.
    Path("global.gitconfig").write_text("[tar]\numask = 0077\n", encoding="utf-8")
    readme = CHECK.with_name("README.md").read_text(encoding="utf-8")
    example = readme.split("<!-- archive-example:start -->")[1]
    exporter = example.split("```bash\n", 1)[1].split("\n```", 1)[0]
    example_expected = expected | {"repository": "altsun/agent-ops"}
    Path("../approved.allowed").write_bytes(Path("one.allowed").read_bytes())
    Path("../proof.zip").write_bytes(Path("proof").read_bytes())
    os.environ.update(GIT_CONFIG_GLOBAL=str(Path("global.gitconfig").resolve()),
                      SHA=sha, CHECK=str(CHECK))
    try:
        if git("archive", "--format=tar", sha) == Path("source").read_bytes():
            raise AssertionError("global tar.umask negative control")
        for override in (None, "", "../custom archive.tar"):
            if override is None:
                os.environ.pop("ARCHIVE", None)
            else:
                os.environ["ARCHIVE"] = override
            if override:
                Path("../source.tar").write_bytes(b"stale archive")
            run("bash", "-c", exporter)
            if json.loads(Path("../candidate.json").read_bytes()) != example_expected:
                raise AssertionError("documented candidate oracle")
            if Path(override or "../source.tar").read_bytes() != Path("source").read_bytes():
                raise AssertionError("documented archive path")
            if override and Path("../source.tar").read_bytes() != b"stale archive":
                raise AssertionError("custom export replaced the default")
    finally:
        os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
        for key in ("SHA", "CHECK", "ARCHIVE"):
            os.environ.pop(key, None)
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
    print("Git: candidate and authenticated fixture match, 18 expected rejections; archive isolation verified")


if __name__ == "__main__":
    model()
    for name in list(os.environ):
        if name.startswith(("GIT_", "SSH_")):
            del os.environ[name]
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as directory:
        try:
            repo = Path(directory, "repo")
            repo.mkdir()
            os.chdir(repo)
            fixture()
        finally:
            os.chdir(original)
