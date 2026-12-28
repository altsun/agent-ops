"""Offline #72 -> #147 exact-blob preview; synthetic fixture adoption only."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = "cf45125c85b0ed0639bea990ed99b67ebdc015d8"
OLD = "4f6957050757cabefcaa8bbd474034783169bade"
RULE = "catalog/rules/core/verification.md"
CONTRACT = "src/agentops/contract.py"


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def main():
    if not __debug__:
        raise RuntimeError("verification requires assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--exact-target", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(HERE))
    import preview_shared_verification as preview
    import test_preview as fixture
    preview.no_git_network()
    preview.source_guard(args.exact_target.resolve(), SOURCE)
    print("PASS exact clean #147 source guard")
    with tempfile.TemporaryDirectory(prefix="reviewer-revision-") as scratch:
        base = Path(scratch).resolve()
        source, projects, data, temp = [base / x for x in ("catalog", "projects", "data", "temp")]
        for folder in (source, projects, data, temp):
            folder.mkdir()
        os.environ["XDG_DATA_HOME"] = str(data)
        os.environ["LOCALAPPDATA"] = str(data)
        fixture._CHILD_ENV = fixture.child_environment(os.environ, data, temp)
        def get(rev, rel):
            return preview.git_bytes(args.reference.resolve(), "show", f"{rev}:{rel}")
        def put(rel, content):
            p = source / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
        old_rule, new_rule = get(OLD, RULE), get(SOURCE, RULE)
        old_contract, new_contract = get(OLD, CONTRACT), get(SOURCE, CONTRACT)
        require(preview.blob_id(old_rule) == "602d23439274c945c731b8397d90ca74af8e62cf", "old rule")
        require(preview.blob_id(new_rule) == "50035f0dd5e8453e4c2f9b0d0dd5508f4b05aa85", "new rule")
        require(preview.blob_id(new_contract) == "44955bedf818cbe17bdd78e402f1e127817f9309", "new contract")
        for path in preview.RENDERER_BLOBS:
            put(path, get(OLD, path))
        put(RULE, old_rule)
        put(".gitattributes", b"* text eol=lf\n")
        put("config/defaults.yaml", b"rules:\n  include: [core/verification, core/coding]\nskills: {}\n")
        put("catalog/rules/core/coding.md", b"# Synthetic coding\n")
        put("catalog/profiles/default.yaml", b"rules: {}\nskills: {}\n")
        if sys.platform == "win32":
            put("src/platformdirs.py", ("from pathlib import Path\n"
                "def user_data_path(appname, *, appauthor):\n"
                "    assert appname == 'agentops' and appauthor is False\n"
                f"    return Path({str(data)!r}) / 'agentops'\n").encode())
        fixture.git(source, "init")
        fixture.git(source, "config", "core.autocrlf", "false")
        old = fixture.commit(source)
        sys.path.insert(0, str(source / "src"))
        from agentops import catalog
        require(catalog.user_data_path("agentops", appauthor=False).resolve().is_relative_to(data), "storage isolation")
        def create(name, *, sync=True, excluded=False, pin=None):
            p=projects / name
            p.mkdir()
            manifest={"schema_version":1,"project":{"id":"00000000-0000-4000-8000-000000000000","slug":name}}
            if excluded: manifest["rules"]={"exclude":["core/verification"]}
            if pin: manifest["catalog"]={"ref":pin}
            (p/".agentops.yaml").write_bytes(json.dumps(manifest).encode())
            (p/"AGENTS.md").write_bytes(b"# Synthetic manual\r\n")
            if sync: catalog.distribute(p,catalog.resolve(source,p),dry_run=False,adopt=True)
            return p
        clean=create("clean",pin=old)
        drift=create("drift")
        (drift/"AGENTS.md").write_bytes((drift/"AGENTS.md").read_bytes().replace(b"# Synthetic coding",b"# changed"))
        missing=create("missing")
        next((missing/".agentops/snapshots").glob("*.json")).unlink()
        no_lock=create("no-lock",sync=False)
        optout=create("optout",excluded=True)
        optout_missing=create("optout-missing",excluded=True)
        next((optout_missing/".agentops/snapshots").glob("*.json")).unlink()
        optout_no_lock=create("optout-no-lock",sync=False,excluded=True)
        duplicate=create("duplicate")
        with (duplicate/"AGENTS.md").open("ab") as f: f.write(old_rule.replace(b"\n",b"\r\n"))
        baseline=create("baseline",excluded=True)
        manifest=json.loads((baseline/".agentops.yaml").read_bytes())
        manifest.pop("rules")
        (baseline/".agentops.yaml").write_bytes(json.dumps(manifest).encode())
        unknown=create("unknown")
        unknown_optout=create("unknown-optout",excluded=True)
        wrong=create("wrong-history",excluded=True)
        absent=create("absent-history",excluded=True)
        # Real readable commit with a different rule; unknown commit remains absent.
        (source/RULE).unlink()
        absent_commit=fixture.commit(source)
        put(RULE,b"# Not the reviewed predecessor\n")
        wrong_commit=fixture.commit(source)
        def history(p, revision):
            lock_path=p/catalog.LOCK
            lock=json.loads(lock_path.read_bytes())
            snap_path=p/".agentops/snapshots"/(lock["config_revision"][7:]+".json")
            snap=json.loads(snap_path.read_bytes())
            for path,record in ((lock_path,lock),(snap_path,snap)):
                record["catalog_commit"]=revision
                path.write_bytes(json.dumps(record).encode())
        for p in (unknown, unknown_optout): history(p,"f"*40)
        history(wrong,wrong_commit)
        history(absent,absent_commit)
        put(RULE,new_rule)
        put(CONTRACT,new_contract)
        target=fixture.commit(source)
        current=create("current",pin=target)
        paths=[clean,drift,missing,no_lock,optout,optout_missing,optout_no_lock,duplicate,baseline,unknown,unknown_optout,wrong,absent,current]
        expected=[
            ("rule_update_preview",None),("blocked","drift"),("blocked","prior_snapshot_missing"),
            ("blocked","initial_sync_requires_separate_approval"),("opted_out",None),
            ("blocked","prior_snapshot_missing"),("blocked","initial_sync_requires_separate_approval"),
            ("blocked","duplicate_rule_in_manual_content"),("blocked","unrelated_managed_changes"),
            ("blocked","locked_catalog_history_unavailable"),("blocked","locked_catalog_history_unavailable"),
            ("blocked","locked_rule_history_unrecognized"),("blocked","locked_rule_history_unrecognized"),("already_current",None)]
        before=[fixture.tree(p) for p in paths]+[fixture.tree(source),fixture.tree(data)]
        def run(helper, selected):
            cp=fixture.child_run([sys.executable,"-I","-B",str(helper),"--catalog",str(source),
                "--expected-commit",target,"--include-diff","--",*map(str,selected)],capture_output=True,text=True,timeout=90)
            return cp.returncode,json.loads(cp.stdout)
        helper=HERE/"preview_shared_verification.py"
        rc,res=run(helper,paths)
        require(rc==2 and len(res["projects"])==len(expected),("exit",rc,res.get("fatal")))
        for report,(status,blocker) in zip(res["projects"],expected,strict=True):
            require(report["status"]==status and (blocker in report["blockers"] if blocker else not report["blockers"]),
                    (report["project"],status,blocker,report["status"],report["blockers"]))
            require(not report["applied"] and report["approval_required"],"preview only")
        report=res["projects"][0]
        require(report["prior_rule_verified"] and report["changed_outputs"]==["AGENTS.md"] and not report["unrelated_changes"],"eligible scope")
        old_snapshot=json.loads(next((clean/".agentops/snapshots").glob("*.json")).read_bytes())["files"]["AGENTS.md"]
        new_snapshot=json.loads(next((current/".agentops/snapshots").glob("*.json")).read_bytes())["files"]["AGENTS.md"]
        # Independent known-answer oracle: identical surrounding text on either side.
        old_parts=old_snapshot.split("\n"+old_rule.decode().rstrip()+"\n")
        new_parts=new_snapshot.split("\n"+new_rule.decode().rstrip()+"\n")
        require(len(old_parts)==len(new_parts)==2 and old_parts==new_parts,"exact frame")
        require(before==[fixture.tree(p) for p in paths]+[fixture.tree(source),fixture.tree(data)],"zero writes")
        print("PASS 14 native synthetic project worlds (3 eligible/opt-out, 11 blocked), exact frame, zero writes")
        # Targeted actual helper mutants: same fixture entrypoint and intended refusal.
        raw=helper.read_text()
        mutants=[
            ('require(report["snapshot"] == "verified", "prior_snapshot_missing")','pass',optout_missing),
            ('require(bool(lock), "initial_sync_requires_separate_approval")','pass',optout_no_lock),
            ('raise Blocked("locked_catalog_history_unavailable") from None','return None',unknown_optout),
            ('require(digest in (RULE_TRANSITIONS[target_blob], target_blob),\n                "locked_rule_history_unrecognized")','pass',wrong),
            ('eligible_sections = (files["AGENTS.md"],) if target_blob == REVIEWER_RULE_BLOB else (','eligible_sections = (files["AGENTS.md"], baseline["files"]["AGENTS.md"]) if target_blob == REVIEWER_RULE_BLOB else (',baseline),
        ]
        for index,(needle,replacement,p) in enumerate(mutants):
            require(raw.count(needle)==1,("mutation site",index))
            candidate=base/f"mutant-{index}.py"
            mutated=raw.replace(needle,replacement)
            if index==0:
                second='require(report["snapshot"] != "missing", "prior_snapshot_missing")'
                require(mutated.count(second)==1,"second snapshot guard")
                mutated=mutated.replace(second,"pass")
            candidate.write_bytes(mutated.encode())
            rc,mresult=run(candidate,[p])
            require(rc in (0,2) and len(mresult.get("projects",[]))==1,("unrelated mutant failure",index))
            actual=mresult["projects"][0]
            expected_status,expected_blocker=expected[paths.index(p)]
            require(actual["status"]!=expected_status or expected_blocker not in actual["blockers"],("surviving mutant",index))
        require(before==[fixture.tree(p) for p in paths]+[fixture.tree(source),fixture.tree(data)],"mutation zero writes")
        print("PASS 5 actual source mutants rejected by the fixture oracle")
        # Independent pairing controls: either revision's rule with the other
        # renderer contract is invalid even in a clean committed fixture.
        for rule, contract in ((new_rule,old_contract),(old_rule,new_contract)):
            put(RULE,rule)
            put(CONTRACT,contract)
            mismatch=fixture.commit(source)
            try:
                preview.source_guard(source,mismatch)
            except preview.Blocked as error:
                require(str(error)=="unexpected_renderer_blob","wrong refusal")
            else:
                raise RuntimeError("cross-version renderer accepted")
        print("PASS 2 clean cross-version renderer pairing refusals")
        # Reuse the established finite frame and gate models explicitly.
        fixture.model_check(preview)
        fixture.model_check_upgrade(preview)
    return 0


if __name__ == "__main__":
    sys.exit(main())
