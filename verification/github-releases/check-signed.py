"""Actual synthetic Linux SSH-signed release gate, with ephemeral keys only."""

import json
import os
import runpy
import subprocess
import sys
import tarfile
import tempfile
import textwrap
from pathlib import Path

CHECK = Path(__file__).with_name("check.py")
ROOT = CHECK.resolve().parents[2]
HARNESS = runpy.run_path(str(CHECK))
GATE = HARNESS["release_gate"]


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def main():
    require(sys.platform.startswith("linux"), "Linux signed fixture only")
    with tempfile.TemporaryDirectory(prefix="synthetic-signed-release-") as tmp:
        root = Path(tmp)
        repo = root / "repo"
        repo.mkdir()
        home = root / "home"
        home.mkdir()
        env = {
            k: v for k, v in os.environ.items()
            if not k.startswith(("GIT_", "SSH_"))
            and k not in {"GH_TOKEN", "GITHUB_TOKEN", "DATABASE_URL", "ENVIRONMENT",
                          "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY"}
        }
        env.update(HOME=str(home), GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="",
                   GIT_TERMINAL_PROMPT="0", LC_ALL="C")

        def run(*args):
            p = subprocess.run(args, cwd=repo, env=env, capture_output=True, timeout=60, check=False)
            require(p.returncode == 0, "synthetic command failed: " + Path(args[0]).name)
            return p.stdout

        def git(*args):
            return run("git", *args)

        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        preflight = textwrap.dedent(
            workflow.split("      - name: Require exact tag push context before checkout\n", 1)[1]
            .split("        run: |\n", 1)[1].split("      - uses:", 1)[0]
        )
        valid = {"RELEASE_ENABLED":"true", "GITHUB_REPOSITORY":"altsun/agent-ops",
                 "GITHUB_EVENT_NAME":"push", "GITHUB_REF":"refs/tags/v0.1.0",
                 "GITHUB_REF_NAME":"v0.1.0"}
        def preflight_result(changes, command=preflight):
            scope=env|valid|changes
            scope={k:v for k,v in scope.items() if v is not None}
            proc=subprocess.run(["bash","-c",command],cwd=repo,env=scope,
                                capture_output=True,timeout=10,check=False)
            return proc.returncode
        require(preflight_result({})==0,"explicit opt-in positive")
        for values in (
            {"RELEASE_ENABLED":None},{"RELEASE_ENABLED":"false"},{"RELEASE_ENABLED":"TRUE"},
            {"GITHUB_REPOSITORY":"other/repo"},{"GITHUB_EVENT_NAME":"workflow_dispatch"},
            {"GITHUB_REF":"refs/heads/v0.1.0"},{"GITHUB_REF_NAME":"different"},
        ):
            require(preflight_result(values)!=0,"unsafe release context admitted")
        anchor='[ "${RELEASE_ENABLED-}" = \'true\' ]'
        require(preflight.count(anchor)==1,"activation mutation anchor")
        require(preflight_result({"RELEASE_ENABLED":None},preflight.replace(anchor,":",1))==0,
                "activation mutation did not admit missing opt-in")

        files = HARNESS["_base_files"]()
        files["verification/provenance/check.py"] = (ROOT / "verification/provenance/check.py").read_bytes()
        for relative, raw in files.items():
            target = repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        key = root / "ephemeral"
        wrong_key = root / "wrong"
        for k in (key, wrong_key):
            run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(k))
        signers = root / "allowed_signers"
        wrong_signers = root / "wrong_signers"
        for k, allowed in ((key, signers), (wrong_key, wrong_signers)):
            allowed.write_bytes(b"synthetic-release " + k.with_suffix(".pub").read_bytes())
        git("init", "-q")
        for config, value in (("user.name","Synthetic Fixture"), ("user.email","test@example.invalid"),
                              ("core.autocrlf","false"), ("gpg.format","ssh"),
                              ("user.signingkey",str(key)), ("gpg.ssh.allowedSignersFile",str(signers))):
            git("config",config,value)
        git("add", ".")
        git("commit", "-qS", "-m", "synthetic signed release")
        commit = git("rev-parse", "HEAD").decode().strip()
        tag = "v0.1.0"
        git("tag", "-s", tag, "-m", "synthetic signed tag")
        tag_oid = git("rev-parse", "refs/tags/" + tag).decode().strip()
        git("verify-commit", commit)
        git("verify-tag", tag_oid)
        archive = root / "source.tar"
        archive.write_bytes(git("archive", "--format=tar", commit))
        evidence = root / "evidence.json"
        evidence.write_bytes(b'{"synthetic_signed_fixture":true}\n')
        expected = root / "expected.json"

        # Independent GNU SHA-256 command over actual files; known exact
        # expected Git refs from the separately created fixture.
        def digest(path):
            return run("sha256sum",str(path)).decode().split()[0]

        record = {
            "repository":"altsun/agent-ops","tag":tag,"commit":commit,"tag_object":tag_oid,
            "source_sha256":digest(archive),"evidence_sha256":digest(evidence),
        }
        expected.write_text(json.dumps(record,sort_keys=True,separators=(",",":"))+"\n",encoding="utf-8")
        ci = root / "ci.json"
        ci.write_text(json.dumps(HARNESS["_ci_evidence"](commit),sort_keys=True),encoding="utf-8")
        arguments = {
            "repo_root":repo,"repository":"altsun/agent-ops","tag":tag,"commit":commit,
            "ci_evidence_path":ci,"expected_path":expected,"signers_path":signers,
            "archive_path":archive,"evidence_path":evidence,
        }
        # Real production gate invokes the committed production provenance
        # checker in --expected mode, not a synthetic checker stand-in.
        first = GATE.run_gate(**arguments,output_dir=root/"out1")
        second = GATE.run_gate(**arguments,output_dir=root/"out2")
        require(first["gate"] == second["gate"] == "accept", "signed gate refused")
        for name in ("archive","manifest","checksum","release_plan"):
            require(Path(first[name]).read_bytes()==Path(second[name]).read_bytes(), "nondeterministic "+name)
        manifest=json.loads(Path(first["manifest"]).read_bytes())
        plan=json.loads(Path(first["release_plan"]).read_bytes())
        known_paths={
            "LICENSE",
            "catalog/rules/core/coding.md","catalog/skills/fix-bug/SKILL.md",
            "catalog/profiles/default.yaml","config/defaults.yaml",".codex/hooks.json",
            ".githooks/pre-push","schemas/project-manifest.v1.schema.json",
        }
        require({item["path"] for item in manifest["files"]}==known_paths, "independent package paths")
        for item in manifest["files"]:
            require(item["sha256"]==digest(repo/item["path"]), "independent file digest")
        license_item = next(item for item in manifest["files"] if item["path"] == "LICENSE")
        require(license_item["role"] == "license" and license_item["mode"] == "0644",
                "independent license metadata")
        with tarfile.open(first["archive"], "r:gz") as packed:
            member = packed.getmember("agent-ops-0.1.0/LICENSE")
            require(member.mode == 0o644 and packed.extractfile(member).read() == git("show", "HEAD:LICENSE"),
                    "independent exact committed license bytes")
        require(plan["tag_object"]==tag_oid and plan["commit"]==commit, "plan exact ref")
        require(len(plan["assets"])==3 and all(
            item["sha256"]==digest(root/"out1"/item["name"]) for item in plan["assets"]
        ), "independent asset digest")
        negative=[]
        bad=root/"bad.tar"
        bad.write_bytes(archive.read_bytes()+b"x")
        for reason,changes in (
            ("provenance_check_failed:tag_signature",{"signers_path":wrong_signers}),
            ("provenance_source_mismatch",{"archive_path":bad}),
        ):
            try:
                GATE.run_gate(**(arguments|changes),output_dir=root/"unexpected-output")
            except GATE.ReleaseError as error:
                require(error.code==reason,"wrong signed refusal")
                require(not (root/"unexpected-output").exists(),"negative wrote output")
                negative.append(reason)
            else:
                raise RuntimeError("invalid signed gate accepted")
        require(git("status","--porcelain")==b"", "fixture checkout changed")
        print(json.dumps({
            "status":"SYNTHETIC_SIGNED_GATE_VERIFIED","python":sys.version.split()[0],
            "optimized":bool(sys.flags.optimize),"ephemeral_keys_only":True,
            "commit":commit,"tag_object":tag_oid,"source_sha256":record["source_sha256"],
            "evidence_sha256":record["evidence_sha256"],
            "archive_sha256":digest(Path(first["archive"])),
            "manifest_sha256":digest(Path(first["manifest"])),
            "package_paths":len(known_paths),"assets":3,"deterministic_same_inputs":True,
            "license_sha256":license_item["sha256"],"license_exact_committed_bytes":True,
            "negative_controls":negative,"live_api_called":False,
            "workflow_preflight_positive":1,"workflow_preflight_negative":7,
            "workflow_preflight_mutant_killed":1,
        },sort_keys=True))


if __name__=="__main__":
    main()
