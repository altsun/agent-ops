#!/usr/bin/env python3
"""Independent bounded synthetic checks; no image invocation, fetch, or external scanner."""
import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types

HERE=Path(__file__).resolve().parent
RUNNER=HERE.parents[1]/"scripts"/"report-scancode-license.py"
PURL="pkg:npm/synthetic-license@1.0.0"
FIXTURE={"package.json":b'{"name":"synthetic-license","version":"1.0.0","license":"MIT"}\n',
         "src/hello.js":b"// SPDX-License-Identifier: MIT\n"}
FLAGS=("security_pass","legal_compliance_pass","dependency_completeness_verified",
       "vulnerabilities_scanned","remote_source_authenticated","upload_performed",
       "actual_repo_scan_authorized_by_receipt","spdx_syntax_verified")


def check(ok, message="verification invariant"):
    if not ok:
        raise AssertionError(message)


def load():
    spec=importlib.util.spec_from_file_location("scancode_manual_candidate",RUNNER)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bytes_(obj):
    return json.dumps(obj,separators=(",",":"),sort_keys=True).encode("utf-8")


def h(raw):
    return sha256(raw).hexdigest()


def git(root,*args,input=None):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM="1",GIT_TERMINAL_PROMPT="0",
               GIT_ALLOW_PROTOCOL="",GIT_NO_LAZY_FETCH="1")
    result=subprocess.run(["git","-C",str(root),*args],input=input,env=env,
                          capture_output=True,check=False,timeout=20)
    check(result.returncode==0,result.stderr.decode(errors="replace"))
    return result.stdout


def make_repo(path):
    path.mkdir()
    git(path,"init","-q")
    git(path,"config","user.name","synthetic-fixture")
    git(path,"config","user.email","synthetic@example.invalid")
    git(path,"config","commit.gpgSign","false")
    git(path,"config","core.autocrlf","false")
    git(path,"remote","add","origin","https://github.com/altsun/synthetic-license.git")
    for name,raw in FIXTURE.items():
        file=path/name
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(raw)
    git(path,"add","--","package.json","src/hello.js")
    git(path,"commit","-q","-m","synthetic base")
    return git(path,"rev-parse","HEAD").decode().strip()


def oracle_manifest(root,commit,fixture=FIXTURE):
    # Independent expected blob identity from Git ls-tree + literal fixture bytes.
    raw=git(root,"ls-tree","-r","-z",commit)
    seen={}
    for entry in raw.split(b"\0"):
        if not entry: continue
        metadata,name=entry.split(b"\t",1)
        mode,kind,oid=metadata.decode().split(" ")
        check(kind=="blob")
        seen[name.decode()]=(mode,oid)
    check(set(seen)==set(fixture))
    return [{"path":name,"git_mode":seen[name][0],"git_blob":seen[name][1],
             "sha256":h(content),"size":len(content)}
            for name,content in sorted(fixture.items())]


def reports(manifest):
    r={"headers":[{"tool_name":"ScanCode.io","tool_version":"38.6.2","messages":[],
                    "runs":[{"pipeline_name":"scan_codebase","status":"success","task_exitcode":0,
                             "scancodeio_version":"38.6.2","selected_steps":None,"selected_groups":None}]}],
       "files":[{"path":row["path"],"type":"file","status":"scanned","size":row["size"],
                 "sha256":row["sha256"],"detected_license_expression_spdx":"MIT",
                 "compliance_alert":"","is_archive":False} for row in manifest],
       "packages":[{"purl":PURL,"name":"synthetic-license","version":"1.0.0",
                    "datafile_paths":["package.json"],"missing_resources":[],"modified_resources":[],
                    "declared_license_expression_spdx":"MIT","compliance_alert":""}],
       "dependencies":[],"relations":[]}
    b={"bomFormat":"CycloneDX","specVersion":"1.6","version":1,
       "metadata":{"tools":[{"name":"ScanCode.io","version":"38.6.2"}],
                   "component":{"bom-ref":"root"}},
       "components":[{"purl":PURL,"bom-ref":"component","name":"synthetic-license",
                      "version":"1.0.0","licenses":[{"expression":"MIT"}]}],
       "dependencies":[{"ref":"root","dependsOn":["component"]},{"ref":"component","dependsOn":[]}]}
    return r,b


def exc_reason(fn):
    try:
        fn()
    except ValueError as error:
        return str(error)
    return "PASS"


def result(m,r,b,manifest):
    return exc_reason(lambda:m.validate_reports(bytes_(r),bytes_(b),manifest))


def access_flags(receipt):
    check(all(receipt[k] is False for k in FLAGS),"authority drift")


def make_world(r,b,bits):
    r,b=deepcopy(r),deepcopy(b)
    if not bits[0]: r["headers"][0]["tool_version"]="0"
    if not bits[1]: r["headers"][0]["runs"][0]["status"]="failure"
    if not bits[2]: r["files"].pop()
    if not bits[3]: r["files"][0]["sha256"]="0"*64
    if not bits[4]: r["files"][0]["status"]="ignored"
    if not bits[5]: b["components"][0]["purl"]="pkg:npm/different@1.0.0"
    if not bits[6]: b["specVersion"]="1.5"
    if not bits[7]: b["dependencies"][0]["dependsOn"]=["unbound"]
    return r,b


def mutant(source,old,new):
    check(source.count(old)==1,old)
    m=types.ModuleType("mutant")
    m.__file__=str(RUNNER)
    exec(compile(source.replace(old,new),str(RUNNER),"exec"),m.__dict__)
    return m


def cli(root,commit,optimized,extra=()):
    args=[sys.executable,"-I","-B"]
    if optimized: args.append("-O")
    args += [str(RUNNER),"--repository","altsun/synthetic-license","--checkout",str(root),
             "--sha",commit,*extra]
    result=subprocess.run(args,capture_output=True,check=False,timeout=90)
    check(not result.stderr,result.stderr)
    receipt=json.loads(result.stdout)
    access_flags(receipt)
    return result.returncode,receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-dir",type=Path,help="Optional exact previously produced synthetic outputs")
    options=parser.parse_args()
    m=load()
    with tempfile.TemporaryDirectory(prefix="synthetic-license-test-") as d:
        tmp=Path(d).resolve()
        root=tmp/"repo"
        commit=make_repo(root)
        expected=oracle_manifest(root,commit)
        prepared=m.prepare(root,"altsun/synthetic-license",commit)
        summary,manifest,files=prepared
        check(manifest==expected and summary["source_tree"]==git(root,"rev-parse",commit+"^{tree}").decode().strip())
        check(summary["source_snapshot_sha256"]==h(bytes_(expected)+b"\n"))
        check({k:v[2] for k,v in files.items()}==FIXTURE)
        # Working tree changes/untracked files are not in the exact object snapshot.
        (root/"src/hello.js").write_bytes(b"uncommitted\n")
        (root/"untracked").write_bytes(b"untracked\n")
        check(m.prepare(root,"altsun/synthetic-license",commit)==prepared)
        clean=(root/"src/hello.js").read_bytes()
        one=cli(root,commit,False)
        two=cli(root,commit,True)
        check(one==two and one[0]==0 and one[1]["status"]=="PREVIEW_ONLY"
              and one[1]["scanner_invocations"]==0)
        incomplete=cli(root,commit,False,("--execute-local",))
        check(incomplete[0]==2 and incomplete[1]["reason"]=="manual_execution_confirmation")
        check((root/"src/hello.js").read_bytes()==clean and (root/"untracked").exists())

        source_controls=0
        for repo,sha,reason in [("someone/other",commit,"source_declaration"),
                                ("altsun/other",commit,"origin_declaration_mismatch"),
                                ("altsun/synthetic-license","main","source_declaration"),
                                ("altsun/synthetic-license","0"*40,"local_git_unavailable")]:
            check(exc_reason(lambda:m.prepare(root,repo,sha))==reason,reason)
            source_controls+=1
        bad_commits={}
        # Git object fixtures (not filesystem symlink creation, works on Windows).
        for name,mode,reason in [("link","120000","unsupported_tree_mode"),
                                 ("module","160000","unsupported_tree_mode"),
                                 (".env.local","100644","sensitive_path"),
                                 ("fixture.zip","100644","archive_path"),
                                 ("local.env","100644","sensitive_path"),
                                 (".docker","100644","sensitive_path")]:
            git(root,"reset","--hard",commit)
            oid=commit if mode=="160000" else git(root,"hash-object","-w","--stdin",input=b"synthetic").decode().strip()
            git(root,"update-index","--add","--cacheinfo",f"{mode},{oid},{name}")
            git(root,"commit","-q","-m","synthetic invalid")
            bad=git(root,"rev-parse","HEAD").decode().strip()
            bad_commits[name]=bad
            check(exc_reason(lambda:m.prepare(root,"altsun/synthetic-license",bad))==reason,(name,reason))
            source_controls+=1
        git(root,"reset","--hard",commit)
        check(m.prepare(root,"altsun/synthetic-license",commit)==prepared)
        check(exc_reason(lambda:list(m.tree_entries(b"100644 .git\0"+b"x"*20)))=="sensitive_path")
        check(exc_reason(lambda:list(m.tree_entries(b"100644 Name\0"+b"x"*20+b"100644 name\0"+b"y"*20)))=="path_collision")
        source_controls+=2

        r,b=reports(manifest)
        worlds=admitted=fp=fn=0
        # Independent expected oracle declares only all-eight-good worlds admissible.
        for bits in product((False,True),repeat=8):
            rr,bb=make_world(r,b,bits)
            want=all(bits)
            seen=result(m,rr,bb,manifest)=="PASS"
            fp+=int(seen and not want); fn+=int(want and not seen)
            admitted+=int(seen); worlds+=1
        check((worlds,admitted,fp,fn)==(256,1,0,0))
        reasons=["license_headers","license_runs","license_file_coverage","license_file_digest",
                 "license_incomplete","sbom_purl","sbom_format","sbom_dependency_ref"]
        for i,reason in enumerate(reasons):
            bits=[True]*8;bits[i]=False
            rr,bb=make_world(r,b,bits)
            check(result(m,rr,bb,manifest)==reason,(i,reason))
        more=[
            ("license_path",lambda rr,bb:rr["files"].append(deepcopy(rr["files"][0]))),
            ("license_path",lambda rr,bb:rr["files"][0].update(path="../outside")),
            ("license_file_error",lambda rr,bb:rr["files"][0].update(scan_errors=["synthetic"])),
            ("license_shape",lambda rr,bb:rr["files"][0].pop("detected_license_expression_spdx")),
            ("package_paths",lambda rr,bb:rr["packages"][0].update(missing_resources=["x"])),
            ("package_paths",lambda rr,bb:rr["packages"][0].update(datafile_paths=["missing"])),
            ("sbom_package_coverage",lambda rr,bb:bb["components"].clear()),
            ("sbom_license_mismatch",lambda rr,bb:bb["components"][0]["licenses"][0].update(expression="Apache-2.0")),
            ("sbom_dependency_coverage",lambda rr,bb:bb["dependencies"].pop()),
            ("sbom_dependencies",lambda rr,bb:bb["dependencies"][1].update(dependsOn="not-array")),
            ("license_runs",lambda rr,bb:rr["headers"][0]["runs"][0].update(selected_steps=["scan_for_files"])),
        ]
        for reason,alter in more:
            rr,bb=deepcopy(r),deepcopy(b);alter(rr,bb)
            check(result(m,rr,bb,manifest)==reason,reason)
        check(exc_reason(lambda:m.decode(b'{"files":[],"files":[]}'))=="duplicate_json_field")
        check(exc_reason(lambda:m.decode(b'{"x":NaN}'))=="nonfinite_json")
        malformed_purls=("pkg:","pkg:npm/","pkg:npm/a@","pkg:npm/a@1%Q0",
                         "pkg:npm/a@1.0.0?foo=x","pkg:npm/%2F@1.0.0",
                         "pkg:npm/a@2.0.0","pkg:npm/../a@1.0.0")
        def set_both_purls(value):
            rr,bb=deepcopy(r),deepcopy(b)
            rr["packages"][0]["purl"]=value;bb["components"][0]["purl"]=value
            return rr,bb
        for value in malformed_purls:
            rr,bb=set_both_purls(value)
            check(result(m,rr,bb,manifest)=="package_purl",value)
        rr,bb=set_both_purls("pkg:npm/%40synthetic/synthetic-license@1.0.0")
        check(result(m,rr,bb,manifest)=="PASS")
        rr=deepcopy(r);rr["files"][0]["detected_license_expression_spdx"]=""
        unknown=m.validate_reports(bytes_(rr),bytes_(b),manifest)
        check(unknown["status"]=="REVIEW_REQUIRED" and unknown["unknown_file_licenses"]==1)
        leaf=deepcopy(b);leaf["dependencies"][1].pop("dependsOn")
        check(m.validate_reports(bytes_(r),bytes_(leaf),manifest)["status"]=="SCOPED_RECEIPT_VALIDATED")
        known=m.validate_reports(bytes_(r),bytes_(b),manifest)
        check(known["status"]=="SCOPED_RECEIPT_VALIDATED")
        check(known["verified_files"]==2 and known["declared_packages"]==known["sbom_components"]==1)
        check(known["license_expression_classification"]=="opaque_marker_heuristic"
              and known["purl_structure_scope"]=="conservative_versioned_subset")

        calls=[]
        def fake(snapshot,sbom):
            seen={p.relative_to(snapshot).as_posix():p.read_bytes()
                  for p in snapshot.rglob("*") if p.is_file()}
            check(seen==FIXTURE)
            calls.append(sbom)
            args=m.docker_args(snapshot,"synthetic",sbom)
            # Explicit command oracle, not merely a substring test.
            expected_tail=[m.IMAGE,"run","scan_codebase","/codedrop"]+(["--format","cyclonedx"] if sbom else [])
            check(args==["docker","--host","unix:///var/run/docker.sock","run","--rm","--name","synthetic",
                         "--pull","never","--platform","linux/amd64","--network","none","--cap-drop","ALL",
                         "--security-opt","no-new-privileges","--pids-limit","256","--memory","3g","--cpus","2",
                         "--mount",f"type=bind,source={snapshot},target=/codedrop,readonly",*expected_tail])
            return bytes_(b if sbom else r)
        out=tmp/"new-local"
        receipt=m.run(prepared,out,scanner=fake,image_check=lambda:None,temp_parent=tmp)
        access_flags(receipt)
        check(calls==[False,True] and receipt["status"]=="SCOPED_RECEIPT_VALIDATED")
        check({p.name for p in out.iterdir()}=={"license.json","cyclonedx.json","source-manifest.json","receipt.json"})
        check(h((out/"license.json").read_bytes())==receipt["license_json_sha256"])
        check(h((out/"cyclonedx.json").read_bytes())==receipt["cyclonedx_json_sha256"])
        check(exc_reason(lambda:m.run(prepared,out,scanner=fake,image_check=lambda:None,temp_parent=tmp))=="output_destination")
        def mutate_snapshot(snapshot,sbom):
            (snapshot/"package.json").write_bytes(b"changed")
            return bytes_(r)
        rejected=tmp/"rejected"
        check(exc_reason(lambda:m.run(prepared,rejected,scanner=mutate_snapshot,image_check=lambda:None,
                                       temp_parent=tmp))=="snapshot_changed")
        check(not rejected.exists())
        def failed_scan(snapshot,sbom):
            raise m.Hold("scan_process_failed")
        check(exc_reason(lambda:m.run(prepared,rejected,scanner=failed_scan,image_check=lambda:None,
                                       temp_parent=tmp))=="scan_process_failed")
        check(not rejected.exists())

        source=RUNNER.read_text(encoding="utf-8")
        mutations=[
            ("seen==set(expected)","True",2),
            ('(row["size"],row.get("sha256")) == expected[path]',"True",3),
            ('row.get("status") in SCANNED',"True",4),
            ('bom.get("specVersion")=="1.6"',"True",6),
            ('all(type(r) is str and r in refs for r in edges)',"True",7),
        ]
        killed=0
        for old,new,i in mutations:
            bits=[True]*8;bits[i]=False
            rr,bb=make_world(r,b,bits)
            check(result(m,rr,bb,manifest)!="PASS")
            check(result(mutant(source,old,new),rr,bb,manifest)=="PASS",old)
            killed+=1
        for old,new,fixture_name in [
                ('not low.startswith((".env", "id_rsa", "id_ed25519", "id_dsa", "id_ecdsa"))', "True", ".env.local"),
                ('mode in (b"40000",b"100644",b"100755")', "True", "link")]:
            candidate=mutant(source,old,new)
            bad=bad_commits[fixture_name]
            check(exc_reason(lambda:m.prepare(root,"altsun/synthetic-license",bad))!="PASS")
            result_bad=candidate.prepare(root,"altsun/synthetic-license",bad)
            check(fixture_name in result_bad[2],fixture_name)
            killed+=1
        # Same-size corrupt Git object bytes: independently known mismatch with
        # its pinned OID. Fake read introduced only inside this synthetic test.
        def fake_git(_root,args):
            return b"9" if args[:2]==["cat-file","-s"] else b"synthetic"
        check(exc_reason(lambda:m.git_object(root,"blob","0"*40,100))!="PASS")
        corrupt_subject=mutant(source,"object_id(kind,raw) == oid","True")
        actual_subject=load();actual_subject.git=fake_git;corrupt_subject.git=fake_git
        check(exc_reason(lambda:actual_subject.git_object(root,"blob","0"*40,100))=="object_digest")
        check(corrupt_subject.git_object(root,"blob","0"*40,100)==b"synthetic")
        killed+=1
        rr,bb=set_both_purls("pkg:")
        check(result(m,rr,bb,manifest)=="package_purl")
        check(result(mutant(source,"conservative_purl(purl,version)","True"),rr,bb,manifest)=="PASS")
        killed+=1
        mod=mutant(source,'"security_pass":False','"security_pass":True')
        try: access_flags(mod.authority({}))
        except AssertionError as error: check(str(error)=="authority drift")
        else: raise AssertionError("authority mutant survived")
        killed+=1
        # Exact prior synthetic pilot output replay: known lengths/digests independently
        # supplied by the pilot, not generated by the candidate. No new image run.
        pilot=False
        if options.pilot_dir is not None:
            raws=[(options.pilot_dir/name).read_bytes() for name in ("results.json","bom.json")]
            check([h(x) for x in raws]==["9ada0e2e087eb7287e19a0ae37002b1576290aa37d467248d8d089acfc2b6c89",
                                         "bed938c2c87d28d355624b0a77862ad4aeaab4bfd2624dd501c90b8ec8c70f69"])
            pm=[{"path":name,"size":size,"sha256":sha} for name,size,sha in [
                ("apache.py",48,"baac8637d9cf5d1e62b6b6b0c7e992ff5088280230f4e292859cacc9fc04a843"),
                ("mit.js",57,"fa7a99a67cee7920da1aca5291c84f23ece87d5886a113e87e4a0317a15c70a3"),
                ("package.json",81,"abd4a51d014391dbf4b35b929fbb013818ec9af49cb68d1b7615e8fed06decfe"),
                ("unknown.py",10,"b7286676d4708b372b1aa8922455b9070ca83d565120add116ceb6d3a1272314")]]
            p=m.validate_reports(*raws,pm)
            check(p["verified_files"]==4 and p["declared_packages"]==p["sbom_components"]==1
                  and p["unknown_file_licenses"]==2 and p["status"]=="REVIEW_REQUIRED")
            pilot=True
        print(json.dumps({"worlds":worlds,"admitted":admitted,"fp":fp,"fn":fn,
                          "report_reason_controls":len(reasons)+len(more)+2+len(malformed_purls),
                          "source_reason_controls":source_controls,"mutants":killed,
                          "fake_scans":len(calls),"real_docker_invocations":0,
                          "actual_preview_cli_exits":[one[0],two[0],incomplete[0]],
                          "prior_synthetic_pilot_replayed":pilot},sort_keys=True))


if __name__=="__main__":
    main()
