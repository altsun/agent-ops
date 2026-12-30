"""Actual public GitHub merge cryptographic verification; disposable SSH keys."""
import argparse
import hashlib
import inspect
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
PARENT = "bffa453f77591858a2dfa1848341e47fbb8950fc"
BASE = "e0c21342cd4ff475fb2f04c11d1ec31f1a051671"
PR_HEAD = "de3955ba91aa0d12e73b491229b25533031c387f"
TREE = "93887b9f3a1c0fdf8a60bf4a0cba89912de9c60e"
KEY_HASH = "6e8af687f60cf3f403151c8fb1b26e95e6f9e424ca60cc8f3787bd4466a3ef84"
FINGERPRINT = "968479A1AFF927E37D1A566BB5690EEEBB952194"
EPOCH = 1798600110
TAG = "synthetic-webflow-verifier-only"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load():
    spec = importlib.util.spec_from_file_location("checker", ROOT / "verification/provenance/check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def rejects(callback, reason):
    try:
        callback()
    except ValueError as error:
        require(str(error) == reason, f"wrong rejection: {error}")
    else:
        raise ValueError("unexpected acceptance: " + reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-out", type=Path)
    args = parser.parse_args()
    checker = load()
    key = (ROOT / "verification/provenance/github-web-flow-public-fixture.gpg").read_bytes()
    require(sha(key) == KEY_HASH, "public fixture pin")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SSH_"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1", GIT_ALLOW_PROTOCOL="file",
               GIT_TERMINAL_PROMPT="0", GIT_ATTR_NOSYSTEM="1")
    positives = 0
    negatives = 0
    mutants = 0
    # Actual ordinary main run metadata is not an eligible exact tag-push
    # receipt. The existing gate must continue rejecting this identity.
    sys.path.insert(0, str(ROOT / "scripts"))
    import release_gate
    main_ci = {"repository": "altsun/agent-ops", "workflow": "checks",
               "workflow_path": ".github/workflows/ci.yml", "event": "push",
               "head_sha": PARENT, "head_branch": "main", "run_id": 52668491388,
               "run_attempt": 1, "status": "completed", "conclusion": "success",
               "html_url": "https://github.com/altsun/agent-ops/actions/runs/52668491388"}
    try:
        release_gate.validate_ci_identity(main_ci, "altsun/agent-ops", "v0.1.0", PARENT)
    except release_gate.ReleaseError as error:
        require(error.code == "ci_tag_mismatch", "wrong main-CI refusal")
        negatives += 1
    else:
        raise ValueError("ordinary main CI was accepted as tag CI")
    with tempfile.TemporaryDirectory(prefix="synthetic-webflow-") as temporary:
        folder = Path(temporary)
        repo = folder / "repo"
        def run(*command, cwd=folder, data=None):
            p = subprocess.run(command, cwd=cwd, env=env, input=data, capture_output=True,
                               timeout=60, check=False)
            require(p.returncode == 0, "synthetic command failed: " + Path(command[0]).name)
            return p.stdout
        run("git", "clone", "--no-hardlinks", "--no-checkout", "--local", str(ROOT), str(repo))
        def git(*a):
            return run("git", *a, cwd=repo)
        git("checkout", "--detach", PARENT)
        raw = git("cat-file", "commit", PARENT)
        payload, armor, tree, parents, epoch = checker.extract_webflow_commit(raw, PARENT)
        # Independent literal exact actual merge identity and observed signed bytes.
        require((tree, parents, epoch) == (TREE, [BASE, PR_HEAD], EPOCH), "exact actual merge identity")
        require(sha(payload) == "8592f388d89c5d1ebb75f5b2ef0b4b850d9e97f100cc4a5672851c1658d47f0c"
                and sha(armor) == "9386419abad0b72cd2bef684db7e74c77119169b60081d6c6e780e1bc6d3f903",
                "exact signed payload/armor")
        checker.verify_webflow_signature(payload, armor, key, EPOCH, env)
        positives += 1
        # This is a disposable non-release tag signed with a new test key only.
        # No v0.1.0 tag is created, no real owner key or tag CI is used.
        owner = folder / "ephemeral"
        wrong = folder / "wrong"
        for k in (owner, wrong):
            run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(k))
        allowed = folder / "allowed"
        allowed.write_bytes(b"synthetic-owner " + owner.with_suffix(".pub").read_bytes())
        git("-c", "user.name=Synthetic Tester", "-c", "user.email=synthetic@example.invalid",
            "-c", "gpg.format=ssh", "-c", "user.signingkey=" + str(owner),
            "tag", "-s", TAG, PARENT, "-m", "disposable synthetic verifier witness")
        tag_oid = git("rev-parse", "refs/tags/" + TAG).decode().strip()
        archive = folder / "source.tar"
        git("archive", "--format=tar", "--output=" + str(archive), PARENT)
        evidence = folder / "evidence.json"
        evidence.write_bytes(b'{"synthetic_verifier_only":true}\n')
        public_key = folder / "web-flow.gpg"
        public_key.write_bytes(key)
        authority_path = folder / "authority.json"
        signature_path = folder / "authority.json.sig"
        now = int(time.time())
        authority = {"schema_version": 1, "repository": "altsun/agent-ops", "tag": TAG,
                     "tag_object": tag_oid, "commit": PARENT, "base_parent": BASE,
                     "pr_head": PR_HEAD, "reviewed_tree": TREE, "pull_request_number": 192,
                     "github_signer_fingerprint": FINGERPRINT, "github_key_sha256": KEY_HASH,
                     "signature_created_epoch": EPOCH, "key_observed_at": now, "expires_at": now + 600,
                     "source_sha256": sha(archive.read_bytes()), "evidence_sha256": sha(evidence.read_bytes())}
        def sign(value, signer=owner, raw_value=None):
            if signature_path.exists():
                signature_path.unlink()
            authority_path.write_bytes(canonical(value) if raw_value is None else raw_value)
            run("ssh-keygen", "-Y", "sign", "-f", str(signer), "-n",
                "agent-ops-github-merge-authority-v1", str(authority_path))
        sign(authority)
        options = SimpleNamespace(repo="altsun/agent-ops", tag=TAG, commit=PARENT,
                                  signers=allowed, archive=archive, evidence=evidence,
                                  github_merge_authority=authority_path, github_merge_signature=signature_path,
                                  github_merge_principal="synthetic-owner", github_webflow_key=public_key)
        old_cwd = Path.cwd()
        os.chdir(repo)
        try:
            record = checker.record(options)
            expected = {"repository": "altsun/agent-ops", "tag": TAG, "commit": PARENT,
                        "tag_object": tag_oid, "source_sha256": authority["source_sha256"],
                        "evidence_sha256": authority["evidence_sha256"]}
            require(record == canonical(expected), "synthetic exact record")
            positives += 1
            # Synthetic CI binding only: no live/hosted tag event occurred.
            # The raw digest covers formatting too; a separately signed grant
            # for the exact receipt cannot be replayed with another run/attempt.
            ci_raw = b'{"synthetic":true,"run_id":123,"run_attempt":1}\n'
            final = {**authority, "ci_evidence_sha256": sha(ci_raw), "ci_run_id": 123, "ci_run_attempt": 1}
            final_options = SimpleNamespace(**vars(options), github_merge_ci_sha256=sha(ci_raw),
                                            github_merge_ci_run_id=123, github_merge_ci_run_attempt=1)
            sign(final)
            require(checker.record(final_options) == record, "synthetic final binding"); positives += 1
            # Exercise the real release-gate boundaries before invoking the
            # historical checker. The old authentic commit cannot run new code.
            expected_path = folder / "expected.json"; expected_path.write_bytes(record)
            gate_args = (repo, options.repo, options.tag, PARENT, expected_path, allowed, archive,
                         evidence, authority_path, signature_path, "synthetic-owner", public_key)
            for binding, reason in (
                (None, "missing_github_merge_ci_binding"),
                ((sha(ci_raw), 123, 2), "invalid_github_merge_ci_binding"),
                ((sha(ci_raw), 123, 1), "provenance_check_failed"),
            ):
                try:
                    release_gate.run_provenance_check(*gate_args, ci_binding=binding)
                except release_gate.ReleaseError as error:
                    require(error.code == reason, "release gate boundary " + error.code)
                    negatives += 1
                else:
                    raise ValueError("historical release gate incorrectly accepted")
            rejects(lambda: checker.record(options), "GitHub merge CI authority mode"); negatives += 1
            for field, bad, reason in (
                ("github_merge_ci_sha256", sha(ci_raw+b" "), "GitHub merge CI authority identity"),
                ("github_merge_ci_run_id", 124, "GitHub merge CI authority identity"),
                ("github_merge_ci_run_attempt", 2, "GitHub merge CI receipt identity"),
                ("github_merge_ci_run_attempt", True, "GitHub merge CI receipt identity"),
                ("github_merge_ci_run_id", None, "incomplete GitHub merge CI binding"),
            ):
                altered = SimpleNamespace(**{**vars(final_options), field: bad})
                rejects(lambda: checker.record(altered), reason); negatives += 1
            for field, bad, reason in (
                ("ci_evidence_sha256", "not-a-digest", "GitHub merge authority CI digest"),
                ("ci_run_id", True, "GitHub merge authority CI run identity"),
                ("ci_run_attempt", 2, "GitHub merge authority CI run identity"),
                ("ci_run_attempt", True, "GitHub merge authority CI run identity"),
            ):
                sign({**final, field: bad})
                rejects(lambda: checker.record(final_options), reason); negatives += 1
            incomplete = dict(final); del incomplete["ci_run_id"]
            sign(incomplete)
            rejects(lambda: checker.record(final_options), "GitHub merge authority fields"); negatives += 1
            sign({**final, "ci_run_id": 456})
            rejects(lambda: checker.record(final_options), "GitHub merge CI authority identity"); negatives += 1
            sign(authority)
            rejects(lambda: checker.record(final_options), "GitHub merge CI authority mode"); negatives += 1
            # Actual checker source omission mutants admit otherwise valid signed
            # stale PRE-FLIGHT and wrong raw receipt grants; original rejects both.
            original_ci = checker.verify_ci_authority
            source_ci = inspect.getsource(original_ci)
            mode_guard = '    require(final == (WEBFLOW_CI_FIELDS <= set(authority)), "GitHub merge CI authority mode")'
            match_guard = ('        require(digest_value == authority["ci_evidence_sha256"] and run_id == authority["ci_run_id"]\n'
                           '                and attempt == authority["ci_run_attempt"], "GitHub merge CI authority identity")')
            for label, anchor, grant, opts in (
                ("mode", mode_guard, final, options),
                ("CI identity", match_guard, {**final, "ci_run_id": 456}, final_options),
            ):
                require(source_ci.count(anchor) == 1, "CI mutant anchor " + label)
                ns = dict(vars(checker)); exec(source_ci.replace(anchor, ""), ns)
                checker.verify_ci_authority = ns["verify_ci_authority"]
                try:
                    sign(grant)
                    require(checker.record(opts) == record, "CI omission witness " + label); mutants += 1
                finally:
                    checker.verify_ci_authority = original_ci
            sign(authority)
            no_opt = SimpleNamespace(repo=options.repo, tag=TAG, commit=PARENT, signers=allowed,
                                     archive=archive, evidence=evidence)
            rejects(lambda: checker.record(no_opt), "SSH commit required"); negatives += 1
            partial = SimpleNamespace(**vars(options))
            partial.github_merge_signature = None
            rejects(lambda: checker.record(partial), "incomplete GitHub merge authority"); negatives += 1
            for field, bad in (("tag", "other"), ("tag_object", "0"*40), ("commit", "a"*40),
                               ("base_parent", PR_HEAD), ("pr_head", BASE), ("reviewed_tree", "0"*40),
                               ("github_key_sha256", "f"*64), ("github_signer_fingerprint", "a"*40),
                               ("signature_created_epoch", EPOCH - 1), ("source_sha256", "0"*64),
                               ("evidence_sha256", "0"*64), ("repository", "other/repo")):
                sign({**authority, field: bad})
                rejects(lambda: checker.record(options), "GitHub merge authority identity"); negatives += 1
            for altered in ({**authority, "expires_at": now - 1},
                            {**authority, "key_observed_at": now + 3600, "expires_at": now + 4200},
                            {**authority, "expires_at": now + 86401}):
                sign(altered)
                rejects(lambda: checker.record(options), "GitHub merge authority stale or future"); negatives += 1
            for field, bad in (("schema_version", True), ("pull_request_number", True),
                               ("signature_created_epoch", float(EPOCH))):
                sign({**authority, field: bad})
                reason = ("noninteger GitHub merge authority number" if isinstance(bad, float) else
                          "GitHub merge authority schema" if field == "schema_version" else
                          "GitHub merge authority integer")
                rejects(lambda: checker.record(options), reason); negatives += 1
            duplicate = canonical(authority).replace(b'{"base_parent":', b'{"schema_version":1,"base_parent":', 1)
            sign(authority, raw_value=duplicate)
            rejects(lambda: checker.record(options), "duplicate GitHub merge authority key"); negatives += 1
            sign(authority, signer=wrong)
            rejects(lambda: checker.record(options), "GitHub merge authority signature"); negatives += 1
            sign(authority)
            authority_path.write_bytes(canonical({**authority, "pull_request_number": 193}))
            rejects(lambda: checker.record(options), "GitHub merge authority signature"); negatives += 1
            sign(authority)
            public_key.write_bytes(key+b"\n")
            rejects(lambda: checker.record(options), "GitHub public key pin"); negatives += 1
            public_key.write_bytes(key)
            require(checker.record(options) == record, "positive restored canonical authority"); positives += 1

            # Actual independently broken signed authority rows reach the
            # cryptographic path if an existing guard is removed.
            original = checker.verify_github_merge
            source = inspect.getsource(original)
            mutations = (
                ("identity", '    require(all(authority[key] == value for key, value in expected.items()),\n'
                             '            "GitHub merge authority identity")',
                 {**authority, "pr_head": BASE}, owner),
                ("freshness", '    require(epoch <= observed <= now <= expires and 0 < expires - observed <= 86400,\n'
                              '            "GitHub merge authority stale or future")',
                 {**authority, "expires_at": now - 1}, owner),
                ("authority signature", '        require(signed.returncode == 0, "GitHub merge authority signature")',
                 authority, wrong),
            )
            for label, old, altered, signer in mutations:
                sign(altered, signer=signer)
                require(source.count(old) == 1, "authority mutation anchor " + label)
                namespace = dict(vars(checker))
                exec(source.replace(old, ""), namespace)
                checker.verify_github_merge = namespace["verify_github_merge"]
                try:
                    require(checker.record(options) == record, "authority mutant witness " + label)
                    mutants += 1
                finally:
                    checker.verify_github_merge = original
            sign(authority)
        finally:
            os.chdir(old_cwd)
        altered_payload = payload[:-1] + bytes([payload[-1] ^ 1])
        rejects(lambda: checker.verify_webflow_signature(altered_payload, armor, key, EPOCH, env),
                "GitHub cryptographic signature"); negatives += 1
        rejects(lambda: checker.verify_webflow_signature(payload, b"bad signature", key, EPOCH, env),
                "GitHub cryptographic signature"); negatives += 1
        rejects(lambda: checker.extract_webflow_commit(raw+b"x", PARENT),
                "GitHub merge raw object identity"); negatives += 1
        # Independent parser-shape fixtures recompute actual Git object IDs;
        # they do not forge a valid GitHub signature or reach gpgv.
        def object_id(value):
            return hashlib.sha1(b"commit " + str(len(value)).encode() + b"\0" + value).hexdigest()
        malformed = (
            (raw.replace(("parent " + PR_HEAD + "\n").encode(), b"", 1), "GitHub merge parent shape"),
            (raw.replace(("parent " + PR_HEAD + "\n").encode(), ("parent " + BASE + "\n").encode(), 1),
             "GitHub merge parent shape"),
            (raw.replace(("parent " + PR_HEAD + "\n").encode(),
                         ("parent " + PR_HEAD + "\nparent " + "b"*40 + "\n").encode(), 1),
             "GitHub merge parent shape"),
            (raw.replace(b"gpgsig -----BEGIN PGP SIGNATURE-----", b"gpgsig -----BEGIN SSH SIGNATURE-----", 1),
             "GitHub merge signature armor"),
            (raw.replace(b"gpgsig -----BEGIN PGP SIGNATURE-----",
                         b"gpgsig-sha256 invalid\ngpgsig -----BEGIN PGP SIGNATURE-----", 1),
             "GitHub merge signature header"),
            (raw.replace(b"committer GitHub <noreply@github.com>", b"committer Nobody <nobody@example.invalid>", 1),
             "GitHub web-flow committer"),
        )
        for altered, reason in malformed:
            require(altered != raw, "shape fixture no change")
            rejects(lambda altered=altered: checker.extract_webflow_commit(altered, object_id(altered)),
                    reason); negatives += 1
        key_guard = '    require(hashlib.sha256(key).hexdigest() == WEBFLOW_KEY_SHA256, "GitHub public key pin")'
        sig_source = inspect.getsource(checker.verify_webflow_signature)
        require(sig_source.count(key_guard) == 1, "key pin mutation anchor")
        namespace = dict(vars(checker))
        exec(sig_source.replace(key_guard, ""), namespace)
        namespace["verify_webflow_signature"](payload, armor, key + b"\n", EPOCH, env)
        mutants += 1
        # Literal status controls independently derived from actual gpgv output.
        valid = ("[GNUPG:] NEWSIG\n[GNUPG:] GOODSIG B5690EEEBB952194 GitHub <noreply@github.com>\n"
                 "[GNUPG:] VALIDSIG " + FINGERPRINT + " 2026-12-30 " + str(EPOCH)
                 + " 0 4 0 1 8 00 " + FINGERPRINT + "\n").encode()
        checker.webflow_status(valid, EPOCH); positives += 1
        compliance = b"[GNUPG:] VERIFICATION_COMPLIANCE_MODE 23\n"
        checker.webflow_status(valid+compliance, EPOCH); positives += 1
        sig_id = ("[GNUPG:] SIG_ID nFrqq93hQPa9KPm13CtnOHQPdfA 2026-12-30 " + str(EPOCH) + "\n").encode()
        checker.webflow_status(valid+sig_id, EPOCH); positives += 1
        for malformed in (sig_id+sig_id, b"[GNUPG:] SIG_ID garbage\n",
                          sig_id.replace(b"2026-12-30", b"not-a-date"),
                          sig_id.replace(str(EPOCH).encode(), b"123")):
            rejects(lambda malformed=malformed: checker.webflow_status(valid+malformed, EPOCH),
                    "GitHub signature ID status"); negatives += 1
        rejects(lambda: checker.webflow_status(valid.replace(b"2026-12-30", b"not-a-date"), EPOCH),
                "GitHub signature UTC date"); negatives += 1
        rejects(lambda: checker.webflow_status(valid.replace(b"NEWSIG\n", b"NEWSIG extra\n"), EPOCH),
                "GitHub signature key status"); negatives += 1
        rejects(lambda: checker.webflow_status(valid.replace(b"<noreply@github.com>", b"<nobody@example.invalid>"), EPOCH),
                "GitHub signature user identity"); negatives += 1
        for invalid in (compliance+compliance, compliance.replace(b"23", b"99"),
                        compliance.replace(b"23", b"23 extra")):
            rejects(lambda invalid=invalid: checker.webflow_status(valid+invalid, EPOCH),
                    "GitHub signature compliance status"); negatives += 1
        key_row = ("pub:-:4096:1:B5690EEEBB952194:1705428342:::-:::scSC::::::23::0:\n"
                   "fpr:::::::::" + FINGERPRINT + ":\n").encode()
        checker.webflow_key_state(key_row, EPOCH); positives += 1
        for invalid in (key_row.replace(b"pub:-:", b"pub:e:"),
                        key_row.replace(b"pub:-:", b"pub:r:"),
                        key_row.replace(b"scSC", b"scSCD"),
                        key_row.replace(b"1705428342::", b"1705428342:1705435200:")):
            rejects(lambda invalid=invalid: checker.webflow_key_state(invalid, EPOCH),
                    "GitHub public key expired revoked or disabled"); negatives += 1
        rejects(lambda: checker.webflow_key_state(key_row.replace(FINGERPRINT.encode(), b"1"*40), EPOCH),
                "GitHub public key fingerprint"); negatives += 1
        rejects(lambda: checker.webflow_key_state(key_row.replace(b"4096", b"2048"), EPOCH),
                "GitHub public key metadata"); negatives += 1
        for status in (b"REVKEYSIG", b"EXPKEYSIG", b"KEYEXPIRED", b"SIGEXPIRED", b"NO_PUBKEY", b"ERRSIG"):
            rejects(lambda status=status: checker.webflow_status(valid+b"[GNUPG:] "+status+b"\n", EPOCH),
                    "rejected GitHub signature status"); negatives += 1
        wrong_valid = valid.replace(FINGERPRINT.encode(), b"1"*40)
        rejects(lambda: checker.webflow_status(wrong_valid, EPOCH),
                "GitHub signature fingerprint or policy"); negatives += 1
        rejects(lambda: checker.webflow_status(valid, EPOCH+1),
                "GitHub signature fingerprint or policy"); negatives += 1
        rejects(lambda: checker.webflow_status(valid+valid, EPOCH),
                "GitHub signature witness count"); negatives += 1
        # Actual source omission mutant: without the pinned VALIDSIG identity
        # guard, the exact same wrong-fingerprint status would be admitted.
        mutant_source = inspect.getsource(checker.webflow_status)
        old = '''    require(sig[0] == sig[9] == WEBFLOW_FINGERPRINT
            and sig[2] == str(expected_epoch) and sig[3:9] == ["0", "4", "0", "1", "8", "00"],
            "GitHub signature fingerprint or policy")'''
        require(mutant_source.count(old) == 1, "mutation anchor")
        namespace = dict(vars(checker))
        exec(mutant_source.replace(old, ""), namespace)
        namespace["webflow_status"](wrong_valid, EPOCH)
        key_source = inspect.getsource(checker.webflow_key_state)
        old = '''    require(row[1] == "-" and row[6] in ("", "0") and "D" not in row[11],
            "GitHub public key expired revoked or disabled")'''
        require(key_source.count(old) == 1, "key-state mutation anchor")
        namespace = {"require": require, "WEBFLOW_FINGERPRINT": FINGERPRINT}
        exec(key_source.replace(old, ""), namespace)
        namespace["webflow_key_state"](key_row.replace(b"pub:-:", b"pub:r:"), EPOCH)
        mutants += 2
        for anchor, malformed in (
            ('    require(sig[1] == expected_date, "GitHub signature UTC date")',
             valid.replace(b"2026-12-30", b"not-a-date")),
            ('    require(len(ids) <= 1 and all(len(row) == 3 and re.fullmatch(r"[A-Za-z0-9+/]{27}", row[0])\n'
             '            and row[1:] == [expected_date, str(expected_epoch)] for row in ids),\n'
             '            "GitHub signature ID status")', valid+sig_id+sig_id),
        ):
            require(mutant_source.count(anchor) == 1, "signature grammar mutation anchor")
            namespace = dict(vars(checker)); exec(mutant_source.replace(anchor, ""), namespace)
            namespace["webflow_status"](malformed, EPOCH); mutants += 1
        # Literal independent oracle: only the all-good world is admissible.
        status_fp = status_fn = key_fp = key_fn = 0
        for mask in range(256):
            value = valid
            changes = ((b"B5690EEEBB952194 GitHub", b"0000000000000000 GitHub"),
                       (FINGERPRINT.encode()+b" 2026-12-30", b"1"*40+b" 2026-12-30"),
                       (b"00 "+FINGERPRINT.encode(), b"00 "+b"2"*40),
                       (str(EPOCH).encode(), str(EPOCH+1).encode()),
                       (b"0 4 0 1 8 00", b"0 4 0 1 2 00"),
                       (b"0 4 0 1 8 00", b"9 4 0 1 8 00"))
            for bit, (before, after) in enumerate(changes):
                if mask & (1 << bit):
                    value = value.replace(before, after, 1)
            if mask & 64: value += b"[GNUPG:] REVKEYSIG\n"
            if mask & 128: value += b"[GNUPG:] NEWSIG\n"
            try:
                checker.webflow_status(value, EPOCH)
                admitted = True
            except ValueError:
                admitted = False
            expected = mask == 0
            status_fp += admitted and not expected
            status_fn += expected and not admitted
        for mask in range(64):
            value = key_row
            changes = ((b"pub:-:", b"pub:r:"), (b"pub:-:", b"pub:e:"),
                       (b"scSC", b"scSCD"), (FINGERPRINT.encode(), b"1"*40),
                       (b"4096", b"2048"), (b"1705428342::", b"1705428342:1705435200:"))
            for bit, (before, after) in enumerate(changes):
                if mask & (1 << bit):
                    value = value.replace(before, after, 1)
            try:
                checker.webflow_key_state(value, EPOCH)
                admitted = True
            except ValueError:
                admitted = False
            expected = mask == 0
            key_fp += admitted and not expected
            key_fn += expected and not admitted
        ci_fp = ci_fn = 0
        for mask in range(16):
            grant = {"ci_evidence_sha256": "a"*64, "ci_run_id": 123, "ci_run_attempt": 1}
            if mask & 8: grant = {}
            opts = SimpleNamespace(github_merge_ci_sha256=("b" if mask & 1 else "a")*64,
                                   github_merge_ci_run_id=124 if mask & 2 else 123,
                                   github_merge_ci_run_attempt=2 if mask & 4 else 1)
            try:
                checker.verify_ci_authority(grant, opts); admitted = True
            except ValueError:
                admitted = False
            expected = mask == 0
            ci_fp += admitted and not expected; ci_fn += expected and not admitted
        require(status_fp == status_fn == key_fp == key_fn == ci_fp == ci_fn == 0,
                "literal oracle divergence")
    receipt = {"actual_commit": PARENT, "actual_parent_base": BASE, "actual_parent_pr": PR_HEAD,
               "actual_reviewed_tree": TREE, "public_key_sha256": KEY_HASH, "signer_fingerprint": FINGERPRINT,
               "positive": positives, "negative": negatives, "mutants": mutants,
               "status_worlds": 256, "status_fp": status_fp, "status_fn": status_fn,
               "key_worlds": 64, "key_fp": key_fp, "key_fn": key_fn,
               "ci_worlds": 16, "ci_fp": ci_fp, "ci_fn": ci_fn,
               "optimized": bool(__debug__ is False), "synthetic_tag_only": True,
               "actual_release_tag_created": False, "actual_tag_ci": "NOT RUN"}
    print(json.dumps(receipt, sort_keys=True))
    if args.evidence_out:
        args.evidence_out.write_bytes(canonical(receipt))


if __name__ == "__main__":
    main()
