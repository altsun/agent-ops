#!/usr/bin/env python3
"""Offline finite oracle for exact reusable workflow gate, projection and wiring."""
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from contextlib import redirect_stderr
from hashlib import sha256
from itertools import product
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/scancode-license-receipt.yml"
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
RUNNER_SHA = "65797e03608c7ef683b011ec53a7c518fb664721"
RUNNER_BLOB = "8d2efefa57822e68af43d6f0f3b5a274f6b09d3e"
IMAGE = "ghcr.io/aboutcode-org/scancode.io@sha256:dd342bf85034c1c273ab3796de7504121ac4e6ab050059b13ef38433ab1ed024"
MANIFEST = "sha256:3713bfe86a7f0ca6c6d4d26475b30c4abe259e08cc3ea607a485126e1a6210a3"
ID = "sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a"
REPOS = {"altsun/cv-studio", "altsun/retry-policy-core", "altsun/trolailamnguoi-mirror",
         "altsun/phi-calculator", "altsun/forklens"}
REPO = "altsun/forklens"
SHA = "a"*40
FALSE = ("security_pass", "legal_compliance_pass", "dependency_completeness_verified",
         "vulnerabilities_scanned", "remote_source_authenticated", "upload_performed",
         "actual_repo_scan_authorized_by_receipt", "spdx_syntax_verified")


def check(ok, reason="verification invariant"):
    if not ok:
        raise AssertionError(reason)


def parse(text):
    # BaseLoader avoids YAML 1.1 converting the workflow key "on" to True.
    return yaml.load(text, Loader=yaml.BaseLoader)


def extract(script, label):
    start, end = "# BEGIN_"+label, "# END_"+label
    check(script.count(start)==script.count(end)==1, label)
    return script.split(start,1)[1].split(end,1)[0].strip("\n")+"\n"


def verify_wiring(text):
    w = parse(text)
    check(set(w)=={"name","on","permissions","concurrency","jobs"},"top-level scope")
    check(w["on"]=={"workflow_call":""},"reusable only, no inputs/secrets")
    check(w["permissions"]=={"contents":"read"},"permissions")
    check(w["concurrency"]=={"group":"public-scancode-license-${{ github.repository }}-${{ github.ref }}",
                             "cancel-in-progress":"true"},"concurrency")
    check(set(w["jobs"])=={"scan"},"single job")
    j=w["jobs"]["scan"]
    check(set(j)=={"if","runs-on","timeout-minutes","permissions","steps"},"job scope")
    check(j["runs-on"]=="ubuntu-latest" and j["timeout-minutes"]=="14"
          and j["permissions"]=={"contents":"read"},"job constraints")
    check(j["if"]=="${{ github.repository_owner == 'altsun' && (github.event_name == 'push' || github.event_name == 'workflow_dispatch') }}",
          "coarse scope")
    s=j["steps"]
    check(len(s)==4 and set(s[0])=={"name","shell","run"} and s[0]["shell"]=="bash",
          "gate first")
    common={"fetch-depth":"1","persist-credentials":"false","submodules":"false","lfs":"false"}
    expected=[{**common,"repository":"${{ github.repository }}","ref":"${{ github.sha }}","path":"scan-source"},
              {**common,"repository":"altsun/agent-ops","ref":RUNNER_SHA,"path":"trusted-scancode-runner"}]
    for step,expect in zip(s[1:3],expected):
        check(set(step)=={"name","uses","with"} and step["uses"]==CHECKOUT
              and step["with"]==expect,"immutable exact checkout")
    check(set(s[3])=={"name","shell","run"} and s[3]["shell"]=="bash","scan shell")
    gate,shell=s[0]["run"],s[3]["run"]
    check("${{" not in gate and "${{" not in shell,"no interpolation in shell")
    # Pipeline wiring assertions over the actual shell, no Docker/Git invocation.
    invariants=[
        'scratch=$(mktemp -d "$RUNNER_TEMP/scancode-hosted.XXXXXX")',
        'trap \'rm -rf -- "$scratch"\' EXIT',
        'if [[ "$scratch" == "$workspace" || "$scratch" == "$workspace/"* ]]',
        'source_checkout="$workspace/scan-source"',
        'runner_checkout="$workspace/trusted-scancode-runner"',
        'runner="$runner_checkout/scripts/report-scancode-license.py"',
        'rev-parse HEAD 2>/dev/null)" == "$GITHUB_SHA"',
        'rev-parse HEAD 2>/dev/null)" == '+RUNNER_SHA,
        'hash-object --no-filters "$runner" 2>/dev/null)" == '+RUNNER_BLOB,
        'hash-object --no-filters "$runner_checkout/verification/scancode-license/oci/index.json" 2>/dev/null)" == f01bfe36e8249c95b3cca463101006009c5b42d0',
        'hash-object --no-filters "$runner_checkout/verification/scancode-license/oci/amd64-manifest.json" 2>/dev/null)" == 558578e51bca341a0afa0075f192e8dab258d099',
        'python3 -I -B "$runner" --repository "$GITHUB_REPOSITORY"',
        '> "$scratch/preview.json" 2>"$scratch/preview.stderr" || preview_rc=$?',
        'python3 -I -B "$scratch/project.py" preview',
        '"$preview_rc" "$scratch/preview.json" || hold preview',
        "image='"+IMAGE+"'",
        'docker pull --platform linux/amd64 "$image" > "$scratch/pull.log" 2>&1 || hold image_acquisition',
        'scan_rc=0',
        '--execute-local --confirm-sha "$GITHUB_SHA" --output-dir "$scratch/output"',
        '> "$scratch/scan.json" 2>"$scratch/scan.stderr" || scan_rc=$?',
        'python3 -I -B "$scratch/project.py" final',
        '"$scan_rc" "$scratch/preview.json" "$scratch/scan.json" "$scratch/output"',
        '> "$scratch/sanitized.json" || hold projection',
        'cat "$scratch/sanitized.json" >> "$GITHUB_STEP_SUMMARY"',
    ]
    positions=[shell.find(x) for x in invariants]
    check(all(p>=0 for p in positions) and positions==sorted(positions),"ordered guarded wiring")
    check(shell.count("docker pull ")==1 and shell.count("--execute-local")==1
          and shell.count('python3 -I -B "$runner"')==2,"bounded invocations")
    check(shell.count('cat "$scratch/sanitized.json"')==2
          and re.findall(r"(?m)^cat .+$",shell)==[
              'cat > "$scratch/project.py" <<\'PY\'',
              'cat "$scratch/sanitized.json" >> "$GITHUB_STEP_SUMMARY"',
              'cat "$scratch/sanitized.json"'],"no raw publication")
    check(not any(x in shell for x in ("actions/upload-artifact","docker login","git push",
                                       "curl ","wget ","npm ","pip install","secrets.")),
          "no extra acquisition/deploy/upload")
    check(gate.startswith("python3 -I -B - <<'PY'\n"),"actual inline gate")
    return extract(gate,"SCOPE_GATE"),extract(shell,"RECEIPT_PROJECTION"),gate,shell


def module(code):
    m=types.ModuleType("workflow_inline")
    exec(compile(code,"workflow_inline.py","exec"),m.__dict__)
    return m


def reason(fn):
    try:
        fn()
    except ValueError as error:
        return str(error)
    return "PASS"


def event(kind,repo=REPO):
    env={"GITHUB_EVENT_NAME":kind,"GITHUB_REPOSITORY":repo,"GITHUB_REPOSITORY_OWNER":"altsun",
         "GITHUB_REF":"refs/heads/main","GITHUB_REF_TYPE":"branch","GITHUB_SHA":SHA}
    e={"repository":{"full_name":repo,"owner":{"login":"altsun"},"private":False,
                     "archived":False,"disabled":False,"fork":False,
                     "visibility":"public","default_branch":"main"}}
    if kind=="push": e.update(ref="refs/heads/main",after=SHA,deleted=False)
    else: e.update(ref="main",inputs=None)
    return env,e


def gate_world(kind,bits):
    env,e=event(kind)
    if not bits[0]: env["GITHUB_EVENT_NAME"]="pull_request"
    if not bits[1]: env["GITHUB_REPOSITORY"]=e["repository"]["full_name"]="altsun/dependency-updater"
    if not bits[2]: e["repository"]["private"]=None
    if not bits[3]: e["repository"]["archived"]=True
    if not bits[4]: e["repository"]["fork"]=True
    if not bits[5]: env["GITHUB_REF"]="refs/heads/feature"
    if not bits[6]: e["repository"]["owner"]["login"]="external"
    if not bits[7]:
        if kind=="push": e["after"]="b"*40
        else: e["inputs"]={"source":"arbitrary"}
    return env,e


def fixtures(review=False):
    manifest=b'{"synthetic":"manifest"}\n'
    license_raw=b'{"synthetic":"license"}\n'
    bom=b'{"synthetic":"cyclonedx"}\n'
    hashes={"source-manifest.json":sha256(manifest).hexdigest(),
            "license.json":sha256(license_raw).hexdigest(),"cyclonedx.json":sha256(bom).hexdigest()}
    common={"repository":REPO,"source_commit":SHA,"source_tree":"b"*40,
            "source_snapshot_sha256":hashes["source-manifest.json"],"files":4,"source_bytes":100,
            "image":IMAGE,"platform_manifest":MANIFEST,"origin_matches_declaration":True,
            "remote_ownership_authenticated":False,**{k:False for k in FALSE}}
    before={**common,"status":"PREVIEW_ONLY","mode":"preview","scanner_invocations":0}
    after={**common,"mode":"manual-local","local_image_id":ID,
           "image_identity_mode":"legacy-config-id","pinned_config_digest":ID,
           "config_digest_observation":"inspect_id","source_manifest_sha256":hashes["source-manifest.json"],
           "license_expression_classification":"opaque_marker_heuristic","purl_structure_scope":"conservative_versioned_subset",
           "verified_files":4,"report_digest_verified_files":4,"source_only_ignored_empty_files":0,
           "declared_packages":1,"unversioned_first_party_roots":0,
           "sbom_components":1,"unknown_file_licenses":1 if review else 0,
           "unknown_package_licenses":0,"unknown_sbom_licenses":0,"license_alerts":0,
           "status":"REVIEW_REQUIRED" if review else "SCOPED_RECEIPT_VALIDATED",
           "license_json_sha256":hashes["license.json"],"cyclonedx_json_sha256":hashes["cyclonedx.json"],
           "untrusted_extra":"DO_NOT_PUBLISH_SYNTHETIC"}
    return before,after,(2 if review else 0),hashes,{"license.json":license_raw,"cyclonedx.json":bom,
                                                   "source-manifest.json":manifest}


def receipt_world(review,bits):
    before,after,rc,hashes,_=fixtures(review)
    if not bits[0]: before["status"]="HOLD"
    if not bits[1]: after["source_commit"]="c"*40
    if not bits[2]: after["source_tree"]="c"*40
    if not bits[3]: after["security_pass"]=True
    if not bits[4]: after["local_image_id"]="different"
    if not bits[5]:
        # Preserve split consistency so the old total/source mutant remains isolated.
        after["verified_files"]=3
        after["report_digest_verified_files"]=3
    if not bits[6]: rc=0 if review else 2
    if not bits[7]: hashes["license.json"]="d"*64
    return before,after,rc,hashes


def mutated(code,old,new):
    check(code.count(old)==1,old)
    return module(code.replace(old,new))


def cli_result(script,args,env=None):
    if env is None:
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
    return subprocess.run([sys.executable,"-I","-B",str(script),*args],
                          env=env,capture_output=True,check=False,timeout=20)


# Independently inventoried reason groups from the immutable manual runner's
# source branches. These are expected categories, not workflow-derived outputs.
EXPECTED_RUNNER_GROUPS = {
    "source": (
        "unsupported_path",
        "sensitive_path",
        "archive_path",
        "local_git_unavailable",
        "bad_object_id",
        "object_size",
        "object_bound",
        "object_digest",
        "tree_encoding",
        "path_collision",
        "unsupported_tree_mode",
        "source_declaration",
        "repository_path",
        "repository_root",
        "origin_declaration_mismatch",
        "commit_tree",
        "tree_depth",
        "tree_count",
        "path_bound",
        "file_count",
        "archive_content",
        "empty_source",
        "manual_execution_confirmation",
    ),
    "image": (
        "local_linux_docker_required",
        "pinned_image_unavailable",
        "image_identity",
    ),
    "scan": (
        "snapshot_changed",
        "snapshot_mount_path",
        "scan_process_failed",
        "container_cleanup_unverified",
    ),
    "receipt": (
        "duplicate_json_field",
        "nonfinite_json",
        "report_bound",
        "report_shape",
        "license_shape",
        "license_headers",
        "license_runs",
        "license_files",
        "license_file_shape",
        "license_path",
        "license_file_error",
        "license_incomplete",
        "license_file_digest",
        "license_alert",
        "license_file_coverage",
        "license_dependencies",
        "license_relations",
        "license_packages",
        "package_purl",
        "package_identity",
        "package_paths",
        "sbom_format",
        "sbom_tool",
        "sbom_root",
        "sbom_ref",
        "sbom_components",
        "sbom_purl",
        "sbom_identity",
        "sbom_license",
        "sbom_license_mismatch",
        "sbom_package_coverage",
        "sbom_dependencies",
        "sbom_dependency_ref",
        "sbom_dependency_coverage",
        "output_destination",
    ),
    "runner": ("local_input_or_receipt_unavailable",),
}


def diagnostic_checks(proj, project_code, project_file, root):
    expected = {
        why: category for category, reasons in EXPECTED_RUNNER_GROUPS.items() for why in reasons
    }
    # Independent AST inventory catches a missing or invented literal enum.
    runner = ast.parse((ROOT / "scripts/report-scancode-license.py").read_text(encoding="utf-8"))
    literals = {"local_input_or_receipt_unavailable"}
    for node in ast.walk(runner):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        index = {"require": 1, "Hold": 0, "list_field": 2, "text_field": 2}.get(node.func.id)
        if index is not None and len(node.args) > index:
            arg = node.args[index]
            if isinstance(arg, ast.Constant) and type(arg.value) is str:
                literals.add(arg.value)
    check(set(expected) == literals, "pinned runner reason inventory")
    check(proj.RUNNER_REASONS == expected, "reason category inventory")

    def hold(why):
        return {"status": "HOLD", "reason": why, **{k: False for k in FALSE}}

    for why, category in expected.items():
        check(proj.runner_hold(hold(why), 2) == (category, why), "all enum witnesses")
    worlds = positive = fp = fn = 0
    reps = (
        "source_declaration",
        "image_identity",
        "scan_process_failed",
        "license_file_digest",
        "local_input_or_receipt_unavailable",
    )
    for why in reps:
        for bits in product((False, True), repeat=4):
            data, rc = hold(why), 2
            if not bits[0]:
                rc = 0
            if not bits[1]:
                data["extra"] = "DO_NOT_PUBLISH_SYNTHETIC"
            if not bits[2]:
                data["security_pass"] = 0
            if not bits[3]:
                data["reason"] = "DO_NOT_PUBLISH_SYNTHETIC"
            actual = reason(lambda data=data, rc=rc: proj.runner_hold(data, rc)) == "PASS"
            want = all(bits)
            worlds += 1
            positive += int(actual)
            fp += int(actual and not want)
            fn += int(want and not actual)
    check((worlds, positive, fp, fn) == (80, 5, 0, 0), "diagnostic finite oracle")
    flag_controls = 0
    for key in FALSE:
        for value in (True, 0, None):
            data = hold("image_identity")
            data[key] = value
            check(reason(lambda data=data: proj.runner_hold(data, 2)) == "runner_hold_envelope")
            flag_controls += 1
        data = hold("image_identity")
        data.pop(key)
        check(reason(lambda data=data: proj.runner_hold(data, 2)) == "runner_hold_envelope")
        flag_controls += 1
    check(proj.runner_hold({"status": "REVIEW_REQUIRED"}, 2) is None)
    check(proj.runner_hold({"status": "SCOPED_RECEIPT_VALIDATED"}, 0) is None)

    # The actual CLI must preserve only safe diagnostic tokens in stderr
    # and a synthetic summary, even when no output directory was created.
    pre = root / "diagnostic-preview.json"
    scan = root / "diagnostic-stdout.json"
    summary = root / "diagnostic-summary"
    absent = root / "diagnostic-no-output"
    before, _, _, _, _ = fixtures()
    pre.write_text(json.dumps(before), encoding="utf-8")
    env = {**os.environ, "GITHUB_STEP_SUMMARY": str(summary)}
    actual = 0

    def cli(raw, rc, stage, category, why):
        (pre if stage == "preview" else scan).write_bytes(raw)
        args = [stage, REPO, SHA, str(rc), str(pre)]
        if stage == "final":
            args += [str(scan), str(absent)]
        summary.write_bytes(b"")
        r = cli_result(project_file, args, env)
        line = f"ScanCode HOLD diagnostic ({category}:{why})."
        check(
            r.returncode == 2
            and not r.stdout
            and r.stderr.decode().strip() == line
            and summary.read_text(encoding="utf-8").strip() == line,
            "actual diagnostic output",
        )
        check(b"DO_NOT_PUBLISH_SYNTHETIC" not in r.stderr and not absent.exists())

    for why in reps:
        cli(json.dumps(hold(why)).encode(), 2, "final", expected[why], why)
        actual += 1
    # Invalid runner envelope, wrong exit, malformed/duplicate JSON, unknown reason.
    invalid = [
        (
            json.dumps({**hold("image_identity"), "extra": "DO_NOT_PUBLISH_SYNTHETIC"}).encode(),
            2,
            "runner_hold_envelope",
        ),
        (
            json.dumps({**hold("image_identity"), "security_pass": 0}).encode(),
            2,
            "runner_hold_envelope",
        ),
        (json.dumps(hold("image_identity")).encode(), 0, "runner_hold_envelope"),
        (json.dumps(hold("DO_NOT_PUBLISH_SYNTHETIC")).encode(), 2, "runner_hold_envelope"),
        (json.dumps({**hold("image_identity"), "reason": []}).encode(), 2, "runner_hold_envelope"),
        (b'{"status":"HOLD","status":"DO_NOT_PUBLISH_SYNTHETIC"}', 2, "receipt_json"),
        (b"{broken DO_NOT_PUBLISH_SYNTHETIC", 2, "receipt_json"),
        (json.dumps({"status": "REVIEW_REQUIRED"}).encode(), 2, "output_set"),
    ]
    for raw, rc, why in invalid:
        cli(raw, rc, "final", "projection", why)
        actual += 1
    cli(
        json.dumps(hold("source_declaration")).encode(),
        2,
        "preview",
        "source",
        "source_declaration",
    )
    actual += 1
    # Invalid or absent preview cannot establish final runner attribution.
    pre.write_text("{}", encoding="utf-8")
    cli(json.dumps(hold("image_identity")).encode(), 2, "final", "projection", "receipt_source")
    actual += 1

    # Actual source mutants target each envelope guard and category routing.
    mutants = 0
    for old, new, data, rc in [
        ("type(rc) is int and rc == 2", "True", hold("image_identity"), 0),
        ("set(data) == HOLD_FIELDS", "True", {**hold("image_identity"), "extra": 1}, 2),
        (
            "all(data[key] is False for key in FALSE_FLAGS)",
            "True",
            {**hold("image_identity"), "security_pass": 0},
            2,
        ),
    ]:
        check(reason(lambda data=data, rc=rc: proj.runner_hold(data, rc)) == "runner_hold_envelope")
        check(mutated(project_code, old, new).runner_hold(data, rc) == ("image", "image_identity"))
        mutants += 1
    old = "type(reason) is str and reason in RUNNER_REASONS"
    changed = project_code.replace(old, "True", 1).replace(
        "return RUNNER_REASONS[reason], reason",
        'return RUNNER_REASONS.get(reason, "runner"), reason',
        1,
    )
    check(
        reason(lambda: proj.runner_hold(hold("DO_NOT_PUBLISH_SYNTHETIC"), 2))
        == "runner_hold_envelope"
    )
    check(
        module(changed).runner_hold(hold("DO_NOT_PUBLISH_SYNTHETIC"), 2)
        == ("runner", "DO_NOT_PUBLISH_SYNTHETIC")
    )
    mutants += 1
    check(
        mutated(project_code, '("image", (', '("scan", (').runner_hold(hold("image_identity"), 2)
        == ("scan", "image_identity")
    )
    mutants += 1

    # Publication guard itself has an independent known answer for arbitrary tokens.
    def emitted(m):
        buffer = io.StringIO()
        with redirect_stderr(buffer), patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
            check(m.emit_hold("runner", "DO_NOT_PUBLISH_SYNTHETIC") == 2)
        return buffer.getvalue()

    check(emitted(proj) == "ScanCode HOLD diagnostic (projection:projection_unavailable).\n")
    weak = mutated(project_code, "RUNNER_REASONS.get(reason) == stage", "True")
    check("DO_NOT_PUBLISH_SYNTHETIC" in emitted(weak))
    mutants += 1
    return {
        "diagnostic_enum_witnesses": len(expected),
        "diagnostic_worlds": worlds,
        "diagnostic_admitted": positive,
        "diagnostic_fp": fp,
        "diagnostic_fn": fn,
        "diagnostic_flag_controls": flag_controls,
        "diagnostic_actual_cli_controls": actual,
        "diagnostic_mutants": mutants,
    }


# Independent literal contract: two observations, never interchangeable.
IDENTITY_KEYS = (
    "image_identity_mode", "local_image_id", "pinned_config_digest",
    "config_digest_observation",
)
IDENTITY_ROWS = (
    ("legacy-config-id",
     "sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a",
     "sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a",
     "inspect_id"),
    ("containerd-platform-manifest",
     "sha256:3713bfe86a7f0ca6c6d4d26475b30c4abe259e08cc3ea607a485126e1a6210a3",
     "sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a",
     "pinned_manifest_binding"),
)


def identity_checks(proj, project_code, project_file, root):
    missing = object()
    invalid = ("unknown", None, False, 1, [], missing)
    axes = (
        (IDENTITY_ROWS[0][0], IDENTITY_ROWS[1][0], *invalid),
        (IDENTITY_ROWS[0][1], IDENTITY_ROWS[1][1], *invalid),
        (IDENTITY_ROWS[0][2], IDENTITY_ROWS[1][1], *invalid),
        (IDENTITY_ROWS[0][3], IDENTITY_ROWS[1][3], *invalid),
    )

    def apply(data, values):
        for key, value in zip(IDENTITY_KEYS, values):
            if value is missing:
                data.pop(key, None)
            else:
                data[key] = value

    worlds = admitted = fp = fn = 0
    for review in (False, True):
        for values in product(*axes):
            before, after, rc, hashes, _ = fixtures(review)
            check(not any(key in before for key in IDENTITY_KEYS))
            apply(after, values)
            expected = values in IDENTITY_ROWS
            seen = reason(lambda: proj.project(before, after, REPO, SHA, rc, hashes, "e"*64))
            admitted += int(seen == "PASS")
            fp += int(seen == "PASS" and not expected)
            fn += int(seen != "PASS" and expected)
            worlds += 1
            check(seen == ("PASS" if expected else "scan_identity"), "exact identity")
    check((worlds, admitted, fp, fn) == (8192, 4, 0, 0))

    # Each semantic tuple component matters on the relevant observation branch.
    mutants = [
        ('pinned == IMAGE_ID', 0, 2, IDENTITY_ROWS[1][1]),
        ('mode == "legacy-config-id"', 0, 0, "unknown"),
        ('observed == IMAGE_ID', 0, 1, IDENTITY_ROWS[1][1]),
        ('observation == "inspect_id"', 0, 3, IDENTITY_ROWS[1][3]),
        ('mode == "containerd-platform-manifest"', 1, 0, "unknown"),
        ('observed == MANIFEST', 1, 1, IDENTITY_ROWS[0][1]),
        ('observation == "pinned_manifest_binding"', 1, 3, IDENTITY_ROWS[0][3]),
    ]
    for guard, row, index, changed in mutants:
        before, after, rc, hashes, _ = fixtures()
        values = list(IDENTITY_ROWS[row])
        values[index] = changed
        apply(after, values)
        check(reason(lambda: proj.project(before, after, REPO, SHA, rc, hashes, "e"*64))
              == "scan_identity", guard)
        weak = mutated(project_code, guard, "True")
        check(reason(lambda: weak.project(before, after, REPO, SHA, rc, hashes, "e"*64))
              == "PASS", guard)

    # Exercise both valid statuses and both modes through the real inline CLI
    # with synthetic files, matching malformed envelopes, and stdout-only drift.
    work = root / "identity-cli"
    work.mkdir()
    pre, stdout, output = work/"preview.json", work/"stdout.json", work/"output"
    output.mkdir()
    positives = negatives = 0
    for review, row in product((False, True), range(len(IDENTITY_ROWS))):
        before, after, rc, _, artifacts = fixtures(review)
        apply(after, IDENTITY_ROWS[row])
        pre.write_text(json.dumps(before), encoding="utf-8")
        for name, content in artifacts.items():
            (output/name).write_bytes(content)
        argv = ["final", REPO, SHA, str(rc), str(pre), str(stdout), str(output)]

        def run(receipt, envelope):
            (output/"receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
            stdout.write_text(json.dumps(envelope), encoding="utf-8")
            return cli_result(project_file, argv)

        result = run(after, after)
        check(result.returncode == 0 and not result.stderr)
        published = json.loads(result.stdout)
        check(tuple(published[key] for key in IDENTITY_KEYS) == IDENTITY_ROWS[row])
        check(published["status"] == after["status"] and all(published[key] is False for key in FALSE))
        check(b"DO_NOT_PUBLISH_SYNTHETIC" not in result.stdout)
        positives += 1
        for idx, value in (
            (0, "unknown"), (1, IDENTITY_ROWS[1-row][1]),
            (2, IDENTITY_ROWS[1][1]), (3, IDENTITY_ROWS[1-row][3]),
            (0, missing), (1, None), (2, False), (3, []),
        ):
            bad = dict(after)
            values = list(IDENTITY_ROWS[row])
            values[idx] = value
            apply(bad, values)
            result = run(bad, bad)
            check(result.returncode == 2 and not result.stdout and result.stderr.strip() ==
                  b"ScanCode HOLD diagnostic (projection:scan_identity).")
            negatives += 1
        other = dict(after)
        apply(other, IDENTITY_ROWS[1-row])
        result = run(after, other)
        check(result.returncode == 2 and not result.stdout and result.stderr.strip() ==
              b"ScanCode HOLD diagnostic (projection:stdout_receipt_mismatch).")
        negatives += 1
    check((positives, negatives) == (4, 36))
    return {"image_identity_worlds": worlds, "image_identity_admitted": admitted,
            "image_identity_fp": fp, "image_identity_fn": fn,
            "image_identity_mutants": len(mutants), "image_identity_cli_positive": positives,
            "image_identity_cli_negative": negatives}


def zero_projection_checks(proj, project_code, project_file, root):
    # Independent, typed labelled domain. Exact int 0 differs from bool False
    # and float 0.0. With no package observations the only admitted status
    # is REVIEW_REQUIRED/2 even when every observed license is known.
    missing = object()
    field_names = ("declared_packages", "sbom_components", "unknown_package_licenses",
                   "unknown_sbom_licenses")
    values = {"zero": 0, "one": 1, "bool": False, "float": 0.0,
              "null": None, "missing": missing}
    labels = tuple(values)
    zero_rows = {("zero","zero","zero","zero", "REVIEW_REQUIRED",2)}
    # Nonzero observations are separate valid possibilities. Known package and
    # component counts match; either unknown count is bounded by one.
    one_rows = {
        ("one","one","zero","zero","SCOPED_RECEIPT_VALIDATED",0),
        ("one","one","zero","one","REVIEW_REQUIRED",2),
        ("one","one","one","zero","REVIEW_REQUIRED",2),
        ("one","one","one","one","REVIEW_REQUIRED",2),
    }
    one_file_unknown = {
        ("one","one","zero","zero","REVIEW_REQUIRED",2),
        ("one","one","zero","one","REVIEW_REQUIRED",2),
        ("one","one","one","zero","REVIEW_REQUIRED",2),
        ("one","one","one","one","REVIEW_REQUIRED",2),
    }

    def apply(after, counts):
        for key, val in zip(field_names, counts):
            if val is missing:
                after.pop(key, None)
            else:
                after[key] = val

    def fixture(row, unknown_file, counts, status, rc):
        before, after, _, hashes, artifacts = fixtures(unknown_file > 0)
        after.update(zip(IDENTITY_KEYS, IDENTITY_ROWS[row]))
        apply(after, counts)
        after["status"] = status
        return before, after, rc, hashes, artifacts

    worlds = admitted = fp = fn = review_zero = normal_one = 0
    for row, unknown_file in product(range(len(IDENTITY_ROWS)), (0,1)):
        expected = zero_rows | (one_file_unknown if unknown_file else one_rows)
        for count_labels in product(labels, repeat=4):
            counts = tuple(values[x] for x in count_labels)
            for status, rc in product(("REVIEW_REQUIRED","SCOPED_RECEIPT_VALIDATED"), (0,2)):
                before, after, rc, hashes, _ = fixture(row, unknown_file, counts, status, rc)
                want = (*count_labels,status,rc) in expected
                seen = reason(lambda:proj.project(before,after,REPO,SHA,rc,hashes,"e"*64))
                actual = seen == "PASS"
                worlds += 1
                admitted += int(actual)
                fp += int(actual and not want)
                fn += int(want and not actual)
                if actual:
                    check(proj.project(before,after,REPO,SHA,rc,hashes,"e"*64)["status"] == status)
                    review_zero += int(count_labels[0] == "zero")
                    normal_one += int(count_labels[0] == "one")
    check((worlds,admitted,fp,fn,review_zero,normal_one) == (20736,20,0,0,4,16))

    # Actual source mutants. The empty source package set must never promote
    # to scoped-valid or alias a false/float count; mismatched counts remain HOLD.
    mutated_cases = [
        ('after["declared_packages"] == after["sbom_components"]',"True",
         (0,1,0,0),"REVIEW_REQUIRED",2,"scan_counts"),
        ('after["unknown_package_licenses"] <= after["declared_packages"]',"True",
         (0,0,1,0),"REVIEW_REQUIRED",2,"scan_counts"),
        ('after["unknown_sbom_licenses"] <= after["sbom_components"]',"True",
         (0,0,0,1),"REVIEW_REQUIRED",2,"scan_counts"),
        ('type(value) is int and 0 <= value <= bound',
         'isinstance(value,int) and 0 <= value <= bound',
         (False,0,0,0),"REVIEW_REQUIRED",2,"scan_counts"),
        ('or not after["declared_packages"]','or False',
         (0,0,0,0),"SCOPED_RECEIPT_VALIDATED",0,"scan_status"),
    ]
    for old, new, counts, status, rc, why in mutated_cases:
        before, after, rc, hashes, _ = fixture(0,0,counts,status,rc)
        check(reason(lambda:proj.project(before,after,REPO,SHA,rc,hashes,"e"*64))==why)
        weak = mutated(project_code,old,new)
        check(reason(lambda:weak.project(before,after,REPO,SHA,rc,hashes,"e"*64))=="PASS",old)

    # Direct actual inline CLI: synthetic raw artifacts, both identity modes
    # and both no-unknown/unknown-file observations. All authority flags false.
    work = root/"zero-count-cli"
    work.mkdir()
    pre, stdout, output = work/"preview.json", work/"stdout.json", work/"output"
    output.mkdir()
    positives = negatives = 0
    for row, unknown_file in product(range(len(IDENTITY_ROWS)), (0,1)):
        before, after, rc, _, artifacts = fixture(row,unknown_file,(0,0,0,0),"REVIEW_REQUIRED",2)
        pre.write_text(json.dumps(before),encoding="utf-8")
        for name, content in artifacts.items():
            (output/name).write_bytes(content)

        def run(receipt, envelope, code):
            (output/"receipt.json").write_text(json.dumps(receipt),encoding="utf-8")
            stdout.write_text(json.dumps(envelope),encoding="utf-8")
            argv = ["final",REPO,SHA,str(code),str(pre),str(stdout),str(output)]
            return cli_result(project_file,argv)

        actual = run(after,after,rc)
        check(actual.returncode==0 and not actual.stderr)
        published = json.loads(actual.stdout)
        check(published["status"]=="REVIEW_REQUIRED" and
              all(type(published[k]) is int and published[k]==0 for k in field_names))
        check(published["unknown_file_licenses"]==unknown_file and
              all(published[k] is False for k in FALSE))
        check(b"DO_NOT_PUBLISH_SYNTHETIC" not in actual.stdout)
        positives += 1
        for counts,status,code,why in (
            ((0,1,0,0),"REVIEW_REQUIRED",2,"scan_counts"),
            ((1,0,0,0),"REVIEW_REQUIRED",2,"scan_counts"),
            ((0,0,1,0),"REVIEW_REQUIRED",2,"scan_counts"),
            ((0,0,0,1),"REVIEW_REQUIRED",2,"scan_counts"),
            ((False,0,0,0),"REVIEW_REQUIRED",2,"scan_counts"),
            ((0,0.0,0,0),"REVIEW_REQUIRED",2,"scan_counts"),
            ((0,0,missing,0),"REVIEW_REQUIRED",2,"scan_counts"),
            ((0,0,0,None),"REVIEW_REQUIRED",2,"scan_counts"),
            ((0,0,0,0),"SCOPED_RECEIPT_VALIDATED",0,"scan_status"),
            ((0,0,0,0),"REVIEW_REQUIRED",0,"scan_status"),
        ):
            bad = dict(after)
            apply(bad,counts)
            bad["status"]=status
            result = run(bad,bad,code)
            check(result.returncode==2 and not result.stdout and result.stderr.strip()==
                  ("ScanCode HOLD diagnostic (projection:"+why+").").encode())
            negatives += 1
        aliased = dict(after, declared_packages=False)
        check(aliased==after and type(aliased["declared_packages"]) is bool)
        result = run(after,aliased,rc)
        check(result.returncode==2 and not result.stdout and result.stderr.strip()==
              b"ScanCode HOLD diagnostic (projection:stdout_receipt_mismatch).")
        negatives += 1
    check((positives,negatives)==(4,44))
    return {"zero_projection_worlds":worlds,"zero_projection_admitted":admitted,
            "zero_projection_fp":fp,"zero_projection_fn":fn,
            "zero_projection_zero_admits":review_zero,"zero_projection_one_admits":normal_one,
            "zero_projection_mutants":len(mutated_cases),"zero_projection_cli_positive":positives,
            "zero_projection_cli_negative":negatives}


def first_party_projection_checks(proj, project_code, project_file, root):
    # Literal independently derived contract for a count-only observation.
    # The label domain preserves JSON boolean/integer/float distinctions.
    missing = object()
    roots = {"zero": 0, "one": 1, "two": 2, "negative": -1,
             "bool_zero": False, "bool_one": True, "float_zero": 0.0,
             "float_one": 1.0, "string_zero": "0", "string_one": "1",
             "null": None, "missing": missing}
    scopes = {"versioned": "conservative_versioned_subset",
              "plus": "conservative_versioned_subset_plus_unversioned_private_root",
              "other": "unsupported", "null": None, "missing": missing, "bool": False}
    count_pairs = {(0, "zero"), (1, "zero"), (2, "zero"),
                   (1, "one"), (2, "one")}
    shapes = {(0, "zero", "versioned"), (1, "zero", "versioned"),
              (2, "zero", "versioned"), (1, "one", "plus"), (2, "one", "plus")}

    def field(after, key, val):
        if val is missing:
            after.pop(key, None)
        else:
            after[key] = val

    def fixture(row, unknown_file, packages, root_label, scope_label, status, rc):
        before, after, _, hashes, artifacts = fixtures(bool(unknown_file))
        after.update(zip(IDENTITY_KEYS, IDENTITY_ROWS[row]))
        after.update(declared_packages=packages, sbom_components=packages, status=status)
        field(after, "unversioned_first_party_roots", roots[root_label])
        field(after, "purl_structure_scope", scopes[scope_label])
        # A root identifier is intentionally not within the projection contract.
        after["unversioned_root_identity"] = "DO_NOT_PUBLISH_SYNTHETIC_ROOT"
        return before, after, rc, hashes, artifacts

    worlds = admitted = fp = fn = one = zero = 0
    reasons = {}
    for row, unknown_file, packages, root_label, scope_label, status, rc in product(
            range(len(IDENTITY_ROWS)), (0, 1), (0, 1, 2), roots, scopes,
            ("REVIEW_REQUIRED", "SCOPED_RECEIPT_VALIDATED"), (0, 2)):
        before, after, code, hashes, _ = fixture(
            row, unknown_file, packages, root_label, scope_label, status, rc)
        if (packages, root_label) not in count_pairs:
            expected_reason = "scan_counts"
        elif (packages, root_label, scope_label) not in shapes:
            expected_reason = "receipt_scope"
        else:
            wanted = ("REVIEW_REQUIRED", 2)
            if packages in (1, 2) and root_label == "zero" and unknown_file == 0:
                wanted = ("SCOPED_RECEIPT_VALIDATED", 0)
            expected_reason = "PASS" if (status, rc) == wanted else "scan_status"
        actual_reason = reason(lambda: proj.project(before, after, REPO, SHA, code,
                                                     hashes, "e"*64))
        want, actual = expected_reason == "PASS", actual_reason == "PASS"
        fp += int(actual and not want)
        fn += int(want and not actual)
        worlds += 1
        admitted += int(actual)
        reasons[actual_reason] = reasons.get(actual_reason, 0) + 1
        check(actual_reason == expected_reason, "first-party exact reason")
        if actual:
            published = proj.project(before, after, REPO, SHA, code, hashes, "e"*64)
            check(type(published["unversioned_first_party_roots"]) is int
                  and published["unversioned_first_party_roots"] == roots[root_label]
                  and published["purl_structure_scope"] == scopes[scope_label]
                  and "unversioned_root_identity" not in published
                  and all(published[k] is False for k in FALSE))
            one += int(root_label == "one")
            zero += int(root_label == "zero")
    check((worlds, admitted, fp, fn, one, zero) == (3456, 20, 0, 0, 8, 12))
    check(set(reasons) == {"scan_counts", "receipt_scope", "scan_status", "PASS"})

    # Each targeted mutation weakens the exact embedded implementation, and a
    # corresponding independently chosen case is wrongly accepted.
    mutant_cases = [
        ('type(value) is int and 0 <= value <= bound',
         'isinstance(value,int) and 0 <= value <= bound',
         (1, "bool_one", "plus", "REVIEW_REQUIRED", 2), "scan_counts"),
        ('after["unversioned_first_party_roots"] in (0, 1)', "True",
         (2, "two", "versioned", "REVIEW_REQUIRED", 2), "scan_counts"),
        ('after["unversioned_first_party_roots"] <= after["declared_packages"]', "True",
         (0, "one", "plus", "REVIEW_REQUIRED", 2), "scan_counts"),
        ('after.get("purl_structure_scope") == scope', "True",
         (1, "one", "versioned", "REVIEW_REQUIRED", 2), "receipt_scope"),
        ('or after["unversioned_first_party_roots"]', "or False",
         (1, "one", "plus", "SCOPED_RECEIPT_VALIDATED", 0), "scan_status"),
    ]
    for old, new, case, why in mutant_cases:
        before, after, rc, hashes, _ = fixture(0, 0, *case)
        check(reason(lambda: proj.project(before, after, REPO, SHA, rc, hashes, "e"*64))
              == why)
        weak = mutated(project_code, old, new)
        check(reason(lambda: weak.project(before, after, REPO, SHA, rc, hashes, "e"*64))
              == "PASS", old)

    work = root / "first-party-projection-cli"
    work.mkdir()
    pre, stdout, output = work/"preview.json", work/"stdout.json", work/"output"
    output.mkdir()
    positive = negative = 0

    def run(before, after, envelope, code, artifacts):
        pre.write_text(json.dumps(before), encoding="utf-8")
        stdout.write_text(json.dumps(envelope), encoding="utf-8")
        (output/"receipt.json").write_text(json.dumps(after), encoding="utf-8")
        for name, raw in artifacts.items():
            (output/name).write_bytes(raw)
        return cli_result(project_file, ["final", REPO, SHA, str(code),
                                         str(pre), str(stdout), str(output)])

    def hold(result, why):
        check(result.returncode == 2 and not result.stdout and result.stderr.strip() ==
              ("ScanCode HOLD diagnostic (projection:"+why+").").encode())

    for row, unknown_file, root_label in product(range(len(IDENTITY_ROWS)), (0, 1), ("zero", "one")):
        scope_label = "plus" if root_label == "one" else "versioned"
        expected = ("SCOPED_RECEIPT_VALIDATED", 0) if root_label == "zero" and not unknown_file else (
            "REVIEW_REQUIRED", 2)
        before, after, rc, _, artifacts = fixture(row, unknown_file, 1, root_label,
                                                   scope_label, *expected)
        result = run(before, after, after, rc, artifacts)
        check(result.returncode == 0 and not result.stderr)
        pub = json.loads(result.stdout)
        check(pub["status"] == expected[0]
              and type(pub["unversioned_first_party_roots"]) is int
              and pub["unversioned_first_party_roots"] == roots[root_label]
              and pub["purl_structure_scope"] == scopes[scope_label]
              and "unversioned_root_identity" not in pub
              and b"DO_NOT_PUBLISH_SYNTHETIC" not in result.stdout
              and all(pub[k] is False for k in FALSE))
        positive += 1

    for row in range(len(IDENTITY_ROWS)):
        cases = [
            (1, "missing", "plus", "REVIEW_REQUIRED", 2, "scan_counts"),
            (1, "bool_one", "plus", "REVIEW_REQUIRED", 2, "scan_counts"),
            (1, "float_one", "plus", "REVIEW_REQUIRED", 2, "scan_counts"),
            (1, "negative", "plus", "REVIEW_REQUIRED", 2, "scan_counts"),
            (2, "two", "plus", "REVIEW_REQUIRED", 2, "scan_counts"),
            (0, "one", "plus", "REVIEW_REQUIRED", 2, "scan_counts"),
            (1, "one", "missing", "REVIEW_REQUIRED", 2, "receipt_scope"),
            (1, "one", "versioned", "REVIEW_REQUIRED", 2, "receipt_scope"),
            (1, "one", "other", "REVIEW_REQUIRED", 2, "receipt_scope"),
            (1, "zero", "plus", "SCOPED_RECEIPT_VALIDATED", 0, "receipt_scope"),
            (1, "one", "plus", "SCOPED_RECEIPT_VALIDATED", 0, "scan_status"),
            (1, "one", "plus", "REVIEW_REQUIRED", 0, "scan_status"),
        ]
        for *case, why in cases:
            before, after, rc, _, artifacts = fixture(row, 0, *case)
            hold(run(before, after, after, rc, artifacts), why)
            negative += 1
        before, after, rc, _, artifacts = fixture(row, 0, 1, "one", "plus",
                                                   "REVIEW_REQUIRED", 2)
        for alias in (True, 1.0):
            envelope = dict(after, unversioned_first_party_roots=alias)
            check(envelope == after and type(alias) is not int)
            hold(run(before, after, envelope, rc, artifacts), "stdout_receipt_mismatch")
            negative += 1
    check((positive, negative) == (8, 28))
    return {"first_party_projection_worlds": worlds,
            "first_party_projection_admitted": admitted,
            "first_party_projection_fp": fp, "first_party_projection_fn": fn,
            "first_party_projection_one_admits": one, "first_party_projection_zero_admits": zero,
            "first_party_projection_reason_counts": reasons,
            "first_party_projection_mutants": len(mutant_cases),
            "first_party_projection_cli_positive": positive,
            "first_party_projection_cli_negative": negative}


def empty_file_projection_checks(proj, project_code, project_file, root):
    # Independent known-answer triples for two source inventories. Keep typed
    # labels separate: Python bool/float equality may otherwise alias an int.
    missing = object()
    fields = ("report_digest_verified_files", "source_only_ignored_empty_files",
              "unknown_file_licenses")
    values = {"0": 0, "1": 1, "2": 2, "3": 3, "4": 4, "5": 5,
              "negative": -1, "bool": False, "float": 0.0,
              "null": None, "missing": missing}
    rows = {
        2: {("2","0","0"), ("2","0","1"), ("2","0","2"),
            ("1","1","1"), ("1","1","2"), ("0","2","2")},
        4: {("4","0","0"), ("4","0","1"), ("4","0","2"), ("4","0","3"),
            ("4","0","4"), ("3","1","1"), ("3","1","2"), ("3","1","3"),
            ("3","1","4"), ("2","2","2"), ("2","2","3"), ("2","2","4"),
            ("1","3","3"), ("1","3","4"), ("0","4","4")},
    }
    scoped = {2: ("2","0","0"), 4: ("4","0","0")}
    statuses = ("REVIEW_REQUIRED", "SCOPED_RECEIPT_VALIDATED")

    def fixture(row, total, labels, status, rc):
        before, after, _, hashes, artifacts = fixtures()
        before["files"] = total
        after.update(files=total, verified_files=total, status=status)
        after.update(zip(IDENTITY_KEYS, IDENTITY_ROWS[row]))
        for key, label in zip(fields, labels):
            value = values[label]
            if value is missing:
                after.pop(key, None)
            else:
                after[key] = value
        after["ignored_empty_path"] = "DO_NOT_PUBLISH_SYNTHETIC_EMPTY_PATH"
        return before, after, rc, hashes, artifacts

    worlds = admitted = fp = fn = source_only_admits = scoped_admits = 0
    reasons = {}
    for row, total, measured, ignored, unknown, status, rc in product(
            range(len(IDENTITY_ROWS)), (2,4), values, values,
            ("0","1","2","3","4","5"), statuses, (0,2)):
        labels = (measured, ignored, unknown)
        if labels not in rows[total]:
            expected = "scan_counts"
        else:
            known = labels == scoped[total]
            expected = "PASS" if (status,rc) == (
                ("SCOPED_RECEIPT_VALIDATED",0) if known else ("REVIEW_REQUIRED",2)) else "scan_status"
        before, after, code, hashes, _ = fixture(row,total,labels,status,rc)
        fn_result = lambda: proj.project(before,after,REPO,SHA,code,hashes,"e"*64)
        seen = reason(fn_result)
        actual = seen == "PASS"
        want = expected == "PASS"
        worlds += 1
        admitted += int(actual)
        fp += int(actual and not want)
        fn += int(want and not actual)
        reasons[seen] = reasons.get(seen,0)+1
        check(seen == expected, "empty-file count/status reason")
        if actual:
            published = fn_result()
            check(all(type(published[k]) is int and published[k] == after[k] for k in fields)
                  and "ignored_empty_path" not in published
                  and all(published[k] is False for k in FALSE))
            source_only_admits += int(ignored != "0")
            scoped_admits += int(status == "SCOPED_RECEIPT_VALIDATED")
    check((worlds,admitted,fp,fn,source_only_admits,scoped_admits) == (11616,42,0,0,26,4))
    check(reasons == {"scan_counts": 11448, "scan_status":126, "PASS":42})

    # Real extracted source mutations. Source-only => REVIEW_REQUIRED follows
    # from source-only <= unknown and the existing unknown-license status
    # condition. Do not add a redundant OR whose removal cannot be detected.
    mutant_cases = [
        ('type(value) is int and 0 <= value <= bound',
         'isinstance(value,int) and 0 <= value <= bound',
         ("2","bool","0"), "SCOPED_RECEIPT_VALIDATED",0),
        ('type(value) is int and 0 <= value <= bound',
         'type(value) in (int,float) and 0 <= value <= bound',
         ("float","2","2"), "REVIEW_REQUIRED",2),
        ('type(value) is int and 0 <= value <= bound',
         'type(value) is int and value <= bound',
         ("3","negative","0"), "SCOPED_RECEIPT_VALIDATED",0),
        ('after["verified_files"] == after["report_digest_verified_files"] + after["source_only_ignored_empty_files"]',
         "True", ("1","0","0"), "SCOPED_RECEIPT_VALIDATED",0),
        ('after["source_only_ignored_empty_files"] <= after["unknown_file_licenses"]',
         "True", ("1","1","0"), "SCOPED_RECEIPT_VALIDATED",0),
        ('after["unknown_file_licenses"] <= after["verified_files"]',
         "True", ("1","1","3"), "REVIEW_REQUIRED",2),
    ]
    for old,new,labels,status,rc in mutant_cases:
        before, after, code, hashes, _ = fixture(0,2,labels,status,rc)
        check(reason(lambda:proj.project(before,after,REPO,SHA,code,hashes,"e"*64))=="scan_counts")
        weak = mutated(project_code,old,new)
        check(reason(lambda:weak.project(before,after,REPO,SHA,code,hashes,"e"*64))=="PASS",old)

    work = root / "empty-file-projection-cli"
    work.mkdir()
    pre, stdout, output = work/"preview.json", work/"stdout.json", work/"output"
    output.mkdir()

    def run(before, after, envelope, code, artifacts):
        pre.write_text(json.dumps(before),encoding="utf-8")
        stdout.write_text(json.dumps(envelope),encoding="utf-8")
        (output/"receipt.json").write_text(json.dumps(after),encoding="utf-8")
        for name, raw in artifacts.items():
            (output/name).write_bytes(raw)
        return cli_result(project_file, ["final",REPO,SHA,str(code),str(pre),str(stdout),str(output)])

    def hold(result, why):
        check(result.returncode==2 and not result.stdout and result.stderr.strip()==
              ("ScanCode HOLD diagnostic (projection:"+why+").").encode())

    positives = negatives = 0
    for row in range(len(IDENTITY_ROWS)):
        for labels,status,rc in (
            (("2","0","0"),"SCOPED_RECEIPT_VALIDATED",0),
            (("2","0","1"),"REVIEW_REQUIRED",2),
            # Exact count-shape of the separately observed synthetic pilot.
            (("1","1","1"),"REVIEW_REQUIRED",2),
            (("0","2","2"),"REVIEW_REQUIRED",2),
        ):
            before, after, code, _, artifacts = fixture(row,2,labels,status,rc)
            result = run(before,after,after,code,artifacts)
            check(result.returncode==0 and not result.stderr)
            pub=json.loads(result.stdout)
            check(pub["status"]==status and all(type(pub[k]) is int and pub[k]==after[k] for k in fields)
                  and b"DO_NOT_PUBLISH_SYNTHETIC" not in result.stdout
                  and all(pub[k] is False for k in FALSE))
            positives += 1
        # Match the complete aggregate pilot shape (not its deleted raw bytes):
        # 2 files = 1 measured + 1 source-only, 1 unknown, zero packages.
        before,after,code,_,artifacts=fixture(row,2,("1","1","1"),"REVIEW_REQUIRED",2)
        after.update(declared_packages=0,sbom_components=0)
        result=run(before,after,after,code,artifacts)
        check(result.returncode==0 and not result.stderr)
        pub=json.loads(result.stdout)
        check(pub["status"]=="REVIEW_REQUIRED" and pub["declared_packages"]==pub["sbom_components"]==0
              and all(type(pub[k]) is int and pub[k]==after[k] for k in fields)
              and b"DO_NOT_PUBLISH_SYNTHETIC" not in result.stdout
              and all(pub[k] is False for k in FALSE))
        positives += 1
        for labels,status,rc,why in (
            (("missing","1","1"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("1","missing","1"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("null","1","1"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("1","null","1"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("negative","3","3"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("3","negative","0"),"SCOPED_RECEIPT_VALIDATED",0,"scan_counts"),
            (("bool","2","2"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("2","bool","0"),"SCOPED_RECEIPT_VALIDATED",0,"scan_counts"),
            (("float","2","2"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("2","float","0"),"SCOPED_RECEIPT_VALIDATED",0,"scan_counts"),
            (("1","0","0"),"SCOPED_RECEIPT_VALIDATED",0,"scan_counts"),
            (("2","1","1"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("1","1","0"),"SCOPED_RECEIPT_VALIDATED",0,"scan_counts"),
            (("1","1","3"),"REVIEW_REQUIRED",2,"scan_counts"),
            (("1","1","1"),"SCOPED_RECEIPT_VALIDATED",0,"scan_status"),
            (("1","1","1"),"REVIEW_REQUIRED",0,"scan_status"),
        ):
            before,after,code,_,artifacts=fixture(row,2,labels,status,rc)
            hold(run(before,after,after,code,artifacts),why)
            negatives += 1
        before,after,code,_,artifacts=fixture(row,2,("1","1","1"),"REVIEW_REQUIRED",2)
        for key in fields[:2]:
            for alias in (True,1.0):
                envelope=dict(after,**{key:alias})
                check(envelope==after and type(alias) is not int)
                hold(run(before,after,envelope,code,artifacts),"stdout_receipt_mismatch")
                negatives += 1
    check((positives,negatives)==(10,40))
    return {"empty_file_projection_worlds":worlds, "empty_file_projection_admitted":admitted,
            "empty_file_projection_fp":fp, "empty_file_projection_fn":fn,
            "empty_file_projection_source_only_admits":source_only_admits,
            "empty_file_projection_scoped_admits":scoped_admits,
            "empty_file_projection_reason_counts":reasons,
            "empty_file_projection_mutants":len(mutant_cases),
            "empty_file_projection_cli_positive":positives, "empty_file_projection_cli_negative":negatives}


def main():
    raw=WORKFLOW.read_text(encoding="utf-8")
    gate_code,project_code,gate_shell,scan_shell=verify_wiring(raw)
    gate,proj=module(gate_code),module(project_code)
    check(gate.ALLOWED==REPOS)
    gate_worlds=gate_positive=gate_fp=gate_fn=0
    for event_name in ("push","workflow_dispatch"):
        for bits in product((False,True),repeat=8):
            env,payload=gate_world(event_name,bits)
            expected=all(bits)
            seen=reason(lambda:gate.evaluate(env,payload))=="PASS"
            gate_fp+=int(seen and not expected); gate_fn+=int(expected and not seen)
            gate_positive+=int(seen);gate_worlds+=1
    check((gate_worlds,gate_positive,gate_fp,gate_fn)==(512,2,0,0))
    for r in REPOS:
        for kind in ("push","workflow_dispatch"):
            check(gate.evaluate(*event(kind,r)))
    env,payload=event("workflow_dispatch");payload["ref"]="refs/heads/main";payload["inputs"]={}
    check(gate.evaluate(env,payload))
    env,payload=event("push");payload["repository"].pop("visibility")
    check(gate.evaluate(env,payload),"typed private false sufficient when visibility absent")
    gate_controls=0
    for key, value in [("private",True),("private",None),("private",0),("private","false"),
                        ("archived",None),("disabled",True),("fork",True),("visibility",None)]:
        env,payload=event("push");payload["repository"][key]=value
        check(reason(lambda:gate.evaluate(env,payload))=="public_active_only")
        gate_controls+=1
    for key in ("private","archived","disabled","fork"):
        env,payload=event("push");payload["repository"].pop(key)
        check(reason(lambda:gate.evaluate(env,payload))=="public_active_only")
        gate_controls+=1
    for r in ("altsun/dependency-updater","altsun/agent-ops","altsun/relationships",
              "altsun/manga-reader","altsun/manga-translator","external/forklens"):
        check(reason(lambda:gate.evaluate(*event("push",r)))=="repository")
        gate_controls+=1
    for kind in ("schedule","pull_request","pull_request_target","workflow_run","repository_dispatch"):
        env,payload=event("push");env["GITHUB_EVENT_NAME"]=kind
        check(reason(lambda:gate.evaluate(env,payload))=="event");gate_controls+=1
    controls=[
        ("event_repository",lambda e,p:p["repository"].update(full_name="external/forklens")),
        ("event_repository",lambda e,p:p["repository"].pop("owner")),
        ("default_branch",lambda e,p:p["repository"].update(default_branch="fork-main")),
        ("default_branch",lambda e,p:e.update(GITHUB_REF_TYPE="tag")),
        ("default_branch",lambda e,p:e.update(GITHUB_REF="refs/tags/main")),
        ("source_sha",lambda e,p:e.update(GITHUB_SHA="0"*40)),
        ("source_sha",lambda e,p:e.update(GITHUB_SHA="main")),
        ("push_binding",lambda e,p:p.update(after="c"*40)),
        ("push_binding",lambda e,p:p.update(deleted=True)),
        ("push_binding",lambda e,p:p.pop("deleted")),
    ]
    for expected,alter in controls:
        env,payload=event("push");alter(env,payload)
        check(reason(lambda:gate.evaluate(env,payload))==expected);gate_controls+=1
    for alter in (lambda p:p.update(inputs={"sha":"attacker"}),lambda p:p.pop("inputs"),
                  lambda p:p.update(ref="feature"),lambda p:p.update(inputs=[])):
        env,payload=event("workflow_dispatch");alter(payload)
        check(reason(lambda:gate.evaluate(env,payload))=="dispatch_binding");gate_controls+=1

    proj_worlds=proj_positive=proj_fp=proj_fn=0
    for review in (False,True):
        for bits in product((False,True),repeat=8):
            before,after,rc,hashes=receipt_world(review,bits)
            expected=all(bits)
            seen=reason(lambda:proj.project(before,after,REPO,SHA,rc,hashes,"e"*64))=="PASS"
            proj_fp+=int(seen and not expected);proj_fn+=int(expected and not seen)
            proj_positive+=int(seen);proj_worlds+=1
    check((proj_worlds,proj_positive,proj_fp,proj_fn)==(512,2,0,0))
    projection_controls=0
    for key in FALSE:
        before,after,rc,hashes,_=fixtures()
        after[key]=True
        check(reason(lambda:proj.project(before,after,REPO,SHA,rc,hashes,"e"*64))=="receipt_authority")
        projection_controls+=1
    for i,expected in enumerate(("preview_status","receipt_source","preview_source_mismatch","receipt_authority",
                                  "scan_identity","scan_counts","scan_status","artifact_binding")):
        bits=[True]*8;bits[i]=False
        before,after,rc,hashes=receipt_world(False,bits)
        check(reason(lambda:proj.project(before,after,REPO,SHA,rc,hashes,"e"*64))==expected)
        projection_controls+=1
    for alter,expected in [
        (lambda x:x.update(unknown_file_licenses=5),"scan_counts"),
        (lambda x:x.update(declared_packages=True),"scan_counts"),
        (lambda x:x.pop("spdx_syntax_verified"),"receipt_authority"),
        (lambda x:x.update(source_manifest_sha256="f"*64),"manifest_binding"),
        (lambda x:x.update(status="PASS"),"scan_status"),
        (lambda x:x.update(license_expression_classification="verified_spdx"),"receipt_scope"),
    ]:
        before,after,rc,hashes,_=fixtures()
        alter(after)
        check(reason(lambda:proj.project(before,after,REPO,SHA,rc,hashes,"e"*64))==expected)
        projection_controls+=1

    killed=0
    gate_mutants=[
        ('meta.get("private") is False',"True",lambda e,p:p["repository"].update(private=True)),
        ("repo in ALLOWED","True",lambda e,p:(e.update(GITHUB_REPOSITORY="altsun/dependency-updater"),
                                             p["repository"].update(full_name="altsun/dependency-updater"))),
        ('payload.get("after") == sha',"True",lambda e,p:p.update(after="c"*40)),
        ('meta.get("default_branch") == "main"',"True",lambda e,p:p["repository"].update(default_branch="feature")),
    ]
    for old,new,alter in gate_mutants:
        env,payload=event("push");alter(env,payload)
        check(reason(lambda:gate.evaluate(env,payload))!="PASS")
        check(reason(lambda:mutated(gate_code,old,new).evaluate(env,payload))=="PASS",old)
        killed+=1
    for old,new,i in [
        ('all(data.get(key) is False for key in FALSE_FLAGS)',"True",3),
        ('after["verified_files"] == after["files"]',"True",5),
        ('rc == (2 if needs_review else 0)',"True",6),
        ('artifacts == expected',"True",7),
    ]:
        bits=[True]*8;bits[i]=False
        before,after,rc,hashes=receipt_world(False,bits)
        check(reason(lambda:proj.project(before,after,REPO,SHA,rc,hashes,"e"*64))!="PASS")
        check(reason(lambda:mutated(project_code,old,new).project(before,after,REPO,SHA,rc,hashes,"e"*64))=="PASS",old)
        killed+=1
    wiring_mutants=[
        ("  workflow_call:","  push:"),
        ('ref: ${{ github.sha }}','ref: main'),
        ('ref: '+RUNNER_SHA,'ref: main'),
        (RUNNER_BLOB,"0"*40),
        ("f01bfe36e8249c95b3cca463101006009c5b42d0","0"*40),
        ("558578e51bca341a0afa0075f192e8dab258d099","0"*40),
        ('  contents: read','  contents: write'),
        ('"$preview_rc" "$scratch/preview.json" || hold preview',
         '"$preview_rc" "$scratch/preview.json" || true'),
        ('cat "$scratch/sanitized.json" >> "$GITHUB_STEP_SUMMARY"',
         'cat "$scratch/scan.json" >> "$GITHUB_STEP_SUMMARY"'),
        ('docker pull --platform linux/amd64 "$image"','docker pull --platform linux/amd64 latest'),
    ]
    for old,new in wiring_mutants:
        check(old in raw)
        try: verify_wiring(raw.replace(old,new,1))
        except AssertionError: killed+=1
        else: raise AssertionError("wiring mutant survived")

    # Execute the actual inline Python entry points with disposable synthetic
    # event and receipt files. Never execute workflow shell, GitHub or Docker.
    with tempfile.TemporaryDirectory(prefix="synthetic-hosted-scancode-") as temp:
        root=Path(temp)
        gate_file=root/"gate.py";gate_file.write_text(gate_code,encoding="utf-8")
        project_file=root/"project.py";project_file.write_text(project_code,encoding="utf-8")
        actual_gate=[]
        for kind,valid in (("push",True),("workflow_dispatch",True),("push",False)):
            env,payload=event(kind)
            if not valid: payload["repository"]["private"]=None
            path=root/"event.json";path.write_text(json.dumps(payload),encoding="utf-8")
            all_env={**os.environ,**env,"GITHUB_EVENT_PATH":str(path),
                     "GITHUB_STEP_SUMMARY":str(root/"summary")}
            r=cli_result(gate_file,[],all_env)
            check(r.returncode==(0 if valid else 2) and not r.stderr)
            actual_gate.append(r.returncode)
        actual_projection=[]
        typed_alias_controls=0
        typed_alias_mutant_exits=[]
        alias_old="canonical(stdout_data) == canonical(after)"
        check(project_code.count(alias_old)==1)
        alias_mutant=root/"projection-alias-mutant.py"
        alias_mutant.write_text(project_code.replace(alias_old,"stdout_data == after"),encoding="utf-8")
        for review in (False,True):
            before,after,rc,hashes,artifacts=fixtures(review)
            pre=root/"preview.json";pre.write_text(json.dumps(before),encoding="utf-8")
            stdout=root/"stdout.json";stdout.write_text(json.dumps(after),encoding="utf-8")
            output=root/"output";output.mkdir(exist_ok=True)
            for name,content in artifacts.items(): (output/name).write_bytes(content)
            (output/"receipt.json").write_text(json.dumps(after),encoding="utf-8")
            r=cli_result(project_file,["preview",REPO,SHA,"0",str(pre)])
            check(r.returncode==0 and not r.stdout and not r.stderr);actual_projection.append(r.returncode)
            argv=["final",REPO,SHA,str(rc),str(pre),str(stdout),str(output)]
            r=cli_result(project_file,argv)
            check(r.returncode==0 and not r.stderr and b"DO_NOT_PUBLISH_SYNTHETIC" not in r.stdout)
            projected=json.loads(r.stdout)
            check(projected["status"]==after["status"] and projected["receipt_sha256"]==
                  sha256((output/"receipt.json").read_bytes()).hexdigest())
            check("untrusted_extra" not in projected and all(projected[k] is False for k in FALSE))
            check(set(projected)=={"status","source_commit","source_tree","source_manifest_sha256",
                                  "source_bytes","files","verified_files","report_digest_verified_files",
                                  "source_only_ignored_empty_files","declared_packages","sbom_components",
                                  "unversioned_first_party_roots",
                                  "unknown_file_licenses","unknown_package_licenses","unknown_sbom_licenses",
                                  "license_alerts","license_json_sha256","cyclonedx_json_sha256","receipt_sha256",
                                  "image","platform_manifest","image_identity_mode","local_image_id",
                                  "pinned_config_digest","config_digest_observation","license_expression_classification",
                                  "purl_structure_scope",*FALSE})
            actual_projection.append(r.returncode)
            # independently changed raw bytes, wrong stdout, unexpected output file
            (output/"license.json").write_bytes(b"changed")
            r=cli_result(project_file,argv);check(r.returncode==2 and not r.stdout);actual_projection.append(2)
            (output/"license.json").write_bytes(artifacts["license.json"])
            stdout.write_text(json.dumps({**after,"unexpected":1}),encoding="utf-8")
            r=cli_result(project_file,argv);check(r.returncode==2 and not r.stdout);actual_projection.append(2)
            for key,value in (("declared_packages",True),("source_bytes",100.0),("security_pass",0)):
                # Ordinary Python dictionary equality treats these types as equal.
                aliased={**after,key:value}
                check(aliased==after and type(aliased[key]) is not type(after[key]))
                stdout.write_text(json.dumps(aliased),encoding="utf-8")
                r=cli_result(project_file,argv)
                check(r.returncode==2 and not r.stdout,"typed stdout alias")
                actual_projection.append(2);typed_alias_controls+=1
                if key=="declared_packages":
                    r=cli_result(alias_mutant,argv)
                    check(r.returncode==0 and json.loads(r.stdout)["status"]==after["status"],"alias mutant")
                    typed_alias_mutant_exits.append(r.returncode)
            stdout.write_text(json.dumps(after),encoding="utf-8")
            (output/"extra").write_bytes(b"synthetic")
            r=cli_result(project_file,argv);check(r.returncode==2 and not r.stdout);actual_projection.append(2)
            (output/"extra").unlink()
        check(typed_alias_controls==6 and typed_alias_mutant_exits==[0,0])
        killed+=1
        diagnostics = diagnostic_checks(proj, project_code, project_file, root)
        identities = identity_checks(proj, project_code, project_file, root)
        zero_counts = zero_projection_checks(proj, project_code, project_file, root)
        first_party = first_party_projection_checks(proj, project_code, project_file, root)
        empty_files = empty_file_projection_checks(proj, project_code, project_file, root)
        bash=shutil.which("bash") if sys.platform!="win32" else None
        if bash is not None:
            for script in (gate_shell,scan_shell):
                r=subprocess.run([bash,"-n"],input=script.encode(),capture_output=True,check=False)
                check(r.returncode==0,r.stderr)
    print(json.dumps({**diagnostics,**identities,**zero_counts,**first_party,**empty_files,"gate_worlds":gate_worlds,"gate_admitted":gate_positive,"gate_fp":gate_fp,"gate_fn":gate_fn,
                      "projection_worlds":proj_worlds,"projection_admitted":proj_positive,"projection_fp":proj_fp,
                      "projection_fn":proj_fn,"gate_reason_controls":gate_controls,
                      "projection_reason_controls":projection_controls,"mutants":killed,
                      "actual_gate_cli_exits":actual_gate,"actual_projection_cli_exits":actual_projection,
                      "typed_alias_cli_controls":typed_alias_controls,"typed_alias_mutant_cli_exits":typed_alias_mutant_exits,
                      "bash_syntax_checked":bash is not None,"docker_invocations":0,"hosted_runs":0},sort_keys=True))


if __name__=="__main__":
    main()
