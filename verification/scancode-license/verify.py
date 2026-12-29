#!/usr/bin/env python3
"""Independent bounded synthetic checks; no image invocation, fetch, or external scanner."""
import argparse
from copy import deepcopy
from hashlib import sha1, sha256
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


def image_identity_checks(m, source):
    # Independent known identities, not derived from runner constants.
    index_id = "sha256:dd342bf85034c1c273ab3796de7504121ac4e6ab050059b13ef38433ab1ed024"
    child_id = "sha256:3713bfe86a7f0ca6c6d4d26475b30c4abe259e08cc3ea607a485126e1a6210a3"
    config_id = "sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a"
    image = "ghcr.io/aboutcode-org/scancode.io@" + index_id
    index_media = "application/vnd.oci.image.index.v1+json"
    child_media = "application/vnd.oci.image.manifest.v1+json"
    wrong = "sha256:" + "f"*64

    index_raw = (HERE/"oci/index.json").read_bytes()
    child_raw = (HERE/"oci/amd64-manifest.json").read_bytes()
    check(len(index_raw)==1630 and "sha256:"+h(index_raw)==index_id)
    check(len(child_raw)==2781 and "sha256:"+h(child_raw)==child_id)
    index, child = json.loads(index_raw), json.loads(child_raw)
    matches = [x for x in index["manifests"] if x.get("platform",{}).get("os")=="linux"
               and x.get("platform",{}).get("architecture")=="amd64"]
    check(len(matches)==1 and matches[0]["digest"]==child_id and matches[0]["size"]==2781)
    check(child["config"]["digest"]==config_id and child["config"]["size"]==10592)
    m.verify_manifest_binding(index_raw, child_raw)
    m.local_manifest_binding()

    def row(oid, descriptor=None):
        result = {"Id":oid, "RepoDigests":[image], "Os":"linux", "Architecture":"amd64",
                  "Config":{"User":"app"}}
        if descriptor is not None: result["Descriptor"] = descriptor
        return [result]
    def desc(oid, media, size):
        return {"digest":oid,"mediaType":media,"size":size}
    def legacy(): return row(config_id)
    def root(): return row(index_id, desc(index_id,index_media,1630))
    def selected(): return row(child_id, desc(child_id,child_media,2781))
    def invoke(module, index_rows, child_rows, binding=True):
        calls=[]
        def read(platform):
            calls.append("selected" if platform else "index")
            return child_rows if platform else index_rows
        def bind():
            calls.append("binding")
            if not binding: raise module.Hold("image_identity")
            module.verify_manifest_binding(index_raw,child_raw)
        try:
            value=module.verify_image_identity(read,bind)
        except module.Hold as error:
            return str(error),calls
        return value,calls

    check(invoke(m,legacy(),None)==(("legacy-config-id",config_id),["index"]))
    check(invoke(m,root(),selected())==
          (("containerd-platform-manifest",child_id),["index","binding","selected"]))
    prefix=["docker","--host","unix:///var/run/docker.sock","image","inspect"]
    check(m.inspect_args(False)==prefix+[image])
    check(m.inspect_args(True)==prefix+["--platform","linux/amd64",image])
    check(m.image_receipt("legacy-config-id",config_id)==
          {"image_identity_mode":"legacy-config-id","local_image_id":config_id,
           "pinned_config_digest":config_id,"config_digest_observation":"inspect_id"})
    check(m.image_receipt("containerd-platform-manifest",child_id)==
          {"image_identity_mode":"containerd-platform-manifest","local_image_id":child_id,
           "pinned_config_digest":config_id,"config_digest_observation":"pinned_manifest_binding"})
    for mode,oid in (("legacy-config-id",child_id),("containerd-platform-manifest",config_id),
                     ("other",config_id),("containerd-platform-manifest",index_id)):
        check(exc_reason(lambda: m.image_receipt(mode,oid))=="image_identity")

    # Two separately declared finite domains; legacy 6 independent axes,
    # containerd 11 axes. Independent oracle only admits all-valid tuples.
    worlds=admitted=fp=fn=0
    for mode,axis_count in (("legacy",6),("containerd",11)):
        for bits in product((False,True),repeat=axis_count):
            a,b,binding=(legacy(),None,True) if mode=="legacy" else (root(),selected(),True)
            if not bits[0]: a[0]["RepoDigests"]=["foreign@"+index_id]
            if not bits[1]: a[0]["Architecture"]="arm64"
            if not bits[2]: a[0]["Config"]["User"]="root"
            if not bits[3]: a[0]["Id"]=wrong
            if mode=="legacy":
                if not bits[4]: a[0]["Descriptor"]=desc(index_id,index_media,1630)
                if not bits[5]: a=[]
            else:
                if not bits[4]: a[0]["Descriptor"]["digest"]=wrong
                if not bits[5]: binding=False
                if not bits[6]: b[0]["Id"]=wrong
                if not bits[7]: b[0]["Descriptor"]["digest"]=wrong
                if not bits[8]: b[0]["RepoDigests"]=["foreign@"+index_id]
                if not bits[9]: b[0]["Os"]="windows"
                if not bits[10]: b[0]["Config"]["User"]="root"
            seen,_=invoke(m,a,b,binding)
            actual=type(seen) is tuple
            want=all(bits)
            worlds+=1; admitted+=int(actual)
            fp+=int(actual and not want); fn+=int(want and not actual)
    check((worlds,admitted,fp,fn)==(2112,2,0,0),"image identity finite oracle")

    # Reason-specific independently declared descriptor and raw digest negatives.
    descriptor_controls=[
        (lambda i,c:i.update(schemaVersion=True)),
        (lambda i,c:i.update(mediaType="wrong")),
        (lambda i,c:i.update(manifests=[])),
        (lambda i,c:i["manifests"].append(deepcopy(matches[0]))),
        (lambda i,c:next(x for x in i["manifests"] if x["digest"]==child_id).update(digest=wrong)),
        (lambda i,c:next(x for x in i["manifests"] if x["digest"]==child_id).update(size=2781.0)),
        (lambda i,c:next(x for x in i["manifests"] if x["digest"]==child_id).update(mediaType="wrong")),
        (lambda i,c:next(x for x in i["manifests"] if x["digest"]==child_id)["platform"].update(variant="unknown")),
        (lambda i,c:c.update(schemaVersion=True)),
        (lambda i,c:c.update(mediaType="wrong")),
        (lambda i,c:c["config"].update(digest=wrong)),
        (lambda i,c:c["config"].update(size=10592.0)),
        (lambda i,c:c["config"].update(mediaType="wrong")),
    ]
    for alter in descriptor_controls:
        i,c=deepcopy(index),deepcopy(child); alter(i,c)
        check(exc_reason(lambda:m.manifest_relationship(i,c))=="image_identity")
    # Same-length changes outside the selected relationship isolate digest checks.
    other = next(x["digest"] for x in index["manifests"] if x["digest"]!=child_id)
    layer = child["layers"][0]["digest"]
    def tamper(raw,value):
        old=value.encode()
        replacement=old[:-1]+(b"a" if old[-1:]!=b"a" else b"b")
        check(raw.count(old)==1)
        return raw.replace(old,replacement)
    bad_index=tamper(index_raw,other)
    bad_child=tamper(child_raw,layer)
    check(len(bad_index)==len(index_raw) and len(bad_child)==len(child_raw))
    m.manifest_relationship(json.loads(bad_index),child)
    m.manifest_relationship(index,json.loads(bad_child))
    check(exc_reason(lambda:m.verify_manifest_binding(bad_index,child_raw))=="image_identity")
    check(exc_reason(lambda:m.verify_manifest_binding(index_raw,bad_child))=="image_identity")

    inspect_controls=[
        (lambda a,b:a.append(deepcopy(a[0]))),
        (lambda a,b:a[0].update(RepoDigests=[image,False])),
        (lambda a,b:a[0].update(Descriptor=None)),
        (lambda a,b:a[0]["Descriptor"].update(size=1630.0)),
        (lambda a,b:a[0]["Descriptor"].update(mediaType=child_media)),
        (lambda a,b:b[0].update(Descriptor=None)),
        (lambda a,b:b[0]["Descriptor"].update(size=2781.0)),
        (lambda a,b:b[0]["Descriptor"].update(mediaType=index_media)),
        (lambda a,b:b[0].update(Id=config_id)),
        (lambda a,b:b[0].update(Id=index_id)),
        (lambda a,b:b[0].update(Architecture="arm64")),
        (lambda a,b:b[0].update(Config="app")),
    ]
    for alter in inspect_controls:
        a,b=root(),selected(); alter(a,b)
        check(invoke(m,a,b)[0]=="image_identity")

    killed=0
    for snippet, i,c in [
        ('"sha256:" + digest(index_raw) == INDEX_DIGEST',bad_index,child_raw),
        ('"sha256:" + digest(child_raw) == MANIFEST',index_raw,bad_child),
    ]:
        mutant(source,snippet,"True").verify_manifest_binding(i,c); killed+=1
    wrong_config=deepcopy(child); wrong_config["config"]["digest"]=wrong
    mutant(source,'config.get("digest") == IMAGE_ID',"True").manifest_relationship(index,wrong_config)
    killed+=1
    cases=[
        ('index.get("Id") == INDEX_DIGEST',lambda a,b:a[0].update(Id=wrong)),
        ('exact_descriptor(index, INDEX_MEDIA, INDEX_DIGEST, INDEX_SIZE)',
         lambda a,b:a[0]["Descriptor"].update(digest=wrong)),
        ('selected.get("Id") == MANIFEST',lambda a,b:b[0].update(Id=wrong)),
        ('exact_descriptor(selected, MANIFEST_MEDIA, MANIFEST, MANIFEST_SIZE)',
         lambda a,b:b[0]["Descriptor"].update(digest=wrong)),
        ('IMAGE in row["RepoDigests"]',lambda a,b:b[0].update(RepoDigests=[])),
        ('row.get("Architecture") == "amd64"',lambda a,b:b[0].update(Architecture="arm64")),
        ('row["Config"].get("User") == "app"',lambda a,b:b[0]["Config"].update(User="root")),
    ]
    for snippet,alter in cases:
        a,b=root(),selected(); alter(a,b)
        check(invoke(m,a,b)[0]=="image_identity")
        check(type(invoke(mutant(source,snippet,"True"),a,b)[0]) is tuple); killed+=1
    check(invoke(m,root(),selected(),False)[0]=="image_identity")
    skipped=mutant(source,"    binding_check()","    pass")
    check(type(invoke(skipped,root(),selected(),False)[0]) is tuple); killed+=1
    return {"image_worlds":worlds,"image_admitted":admitted,"image_fp":fp,"image_fn":fn,
            "image_descriptor_controls":len(descriptor_controls)+2,
            "image_inspect_controls":len(inspect_controls),"image_receipt_controls":4,
            "image_mutants":killed,"image_real_inspects":0}


def zero_component_checks(m, source, manifest, prepared, tmp):
    # Literal independent shape oracle, not derived from list_field or
    # validator branches. Only these nine package/component/root/dependency
    # observations can constitute complete structural evidence in the domain.
    expected = {
        ("zero", "omitted", "valid", "exact"),
        ("zero", "omitted", "valid", "leaf-omitted"),
        ("zero", "empty", "valid", "exact"),
        ("zero", "empty", "valid", "leaf-omitted"),
        ("one", "one", "valid", "exact"),
        ("one", "one", "valid", "leaf-omitted"),
        # Root references are opaque IDs: a coherent rename is valid,
        # while either side renamed alone is a reference mismatch.
        ("zero", "omitted", "wrong-ref", "wrong-root"),
        ("zero", "empty", "wrong-ref", "wrong-root"),
        ("one", "one", "wrong-ref", "wrong-root"),
    }
    axes = (
        ("zero", "one", "missing", "null", "object", "bad-row"),
        ("omitted", "empty", "one", "null", "object", "bool", "bad-row", "wrong-purl"),
        ("valid", "missing", "null", "wrong-ref"),
        ("exact", "leaf-omitted", "missing", "null", "empty", "wrong-root", "duplicate", "unbound"),
    )

    def fixture(world):
        packages, components, root, edges = world
        rr, bb = reports(manifest)
        if packages == "zero":
            rr["packages"] = []
        elif packages == "missing":
            del rr["packages"]
        elif packages != "one":
            rr["packages"] = {"null": None, "object": {}, "bad-row": [None]}[packages]
        # Dependency structure is declared independently for the expected
        # package-set cardinality, not inferred from supplied SBOM components.
        if packages != "one":
            bb["dependencies"] = [{"ref": "root", "dependsOn": []}]
        if components == "omitted":
            del bb["components"]
        elif components == "wrong-purl":
            bb["components"][0]["purl"] = "pkg:npm/other@1.0.0"
        elif components != "one":
            bb["components"] = {"empty": [], "null": None, "object": {},
                                "bool": False, "bad-row": [None]}[components]
        if root == "missing":
            del bb["metadata"]["component"]
        elif root == "null":
            bb["metadata"]["component"] = None
        elif root == "wrong-ref":
            bb["metadata"]["component"]["bom-ref"] = "other-root"
        if edges == "leaf-omitted":
            bb["dependencies"][-1].pop("dependsOn")
        elif edges == "missing":
            del bb["dependencies"]
        elif edges == "null":
            bb["dependencies"] = None
        elif edges == "empty":
            bb["dependencies"] = []
        elif edges == "wrong-root":
            bb["dependencies"][0]["ref"] = "other-root"
        elif edges == "duplicate":
            bb["dependencies"].append(deepcopy(bb["dependencies"][0]))
        elif edges == "unbound":
            bb["dependencies"][0]["dependsOn"] = ["unbound"]
        return rr, bb

    worlds = admitted = fp = fn = review = validated = 0
    for world in product(*axes):
        rr, bb = fixture(world)
        want = world in expected
        actual = result(m, rr, bb, manifest) == "PASS"
        worlds += 1
        admitted += int(actual)
        fp += int(actual and not want)
        fn += int(want and not actual)
        if actual:
            receipt = m.validate_reports(bytes_(rr), bytes_(bb), manifest)
            expected_count = 0 if world[0] == "zero" else 1
            expected_status = "REVIEW_REQUIRED" if expected_count == 0 else "SCOPED_RECEIPT_VALIDATED"
            check(receipt["status"] == expected_status)
            check(receipt["declared_packages"] == receipt["sbom_components"] == expected_count)
            check(receipt["verified_files"] == len(manifest))
            check(receipt["unknown_file_licenses"] == receipt["unknown_package_licenses"] ==
                  receipt["unknown_sbom_licenses"] == receipt["license_alerts"] == 0)
            review += int(expected_count == 0)
            validated += int(expected_count == 1)
    check((worlds, admitted, fp, fn, review, validated) == (1536, 9, 0, 0, 6, 3))

    controls = [
        (("one", "omitted", "valid", "exact"), "sbom_components"),
        (("one", "empty", "valid", "exact"), "sbom_package_coverage"),
        (("zero", "null", "valid", "exact"), "sbom_components"),
        (("zero", "object", "valid", "exact"), "sbom_components"),
        (("zero", "bool", "valid", "exact"), "sbom_components"),
        (("zero", "bad-row", "valid", "exact"), "sbom_components"),
        (("zero", "one", "valid", "exact"), "sbom_purl"),
        (("missing", "omitted", "valid", "exact"), "license_packages"),
        (("null", "omitted", "valid", "exact"), "license_packages"),
        (("object", "omitted", "valid", "exact"), "license_packages"),
        (("bad-row", "omitted", "valid", "exact"), "license_packages"),
        (("zero", "omitted", "missing", "exact"), "sbom_root"),
        (("zero", "omitted", "null", "exact"), "sbom_root"),
        (("zero", "omitted", "wrong-ref", "exact"), "sbom_dependency_ref"),
        (("zero", "omitted", "valid", "missing"), "sbom_dependencies"),
        (("zero", "omitted", "valid", "null"), "sbom_dependencies"),
        (("zero", "omitted", "valid", "empty"), "sbom_dependency_coverage"),
        (("zero", "omitted", "valid", "wrong-root"), "sbom_dependency_ref"),
        (("zero", "omitted", "valid", "duplicate"), "sbom_dependency_ref"),
        (("zero", "omitted", "valid", "unbound"), "sbom_dependency_ref"),
    ]
    for world, reason in controls:
        rr, bb = fixture(world)
        check(result(m, rr, bb, manifest) == reason, (world, reason))

    # Exact validator mutations, including the omission guard's redundant
    # reason-specific defense and preservation of the independent set coverage.
    rr, bb = fixture(("one", "omitted", "valid", "exact"))
    weak = mutant(source, 'require(not packages,"sbom_components")', 'pass')
    check(result(weak, rr, bb, manifest) == "sbom_package_coverage")
    reason_mutants = 1
    rr, bb = fixture(("zero", "null", "valid", "exact"))
    weak = mutant(source, 'if "components" not in bom:', 'if bom.get("components") is None:')
    check(result(weak, rr, bb, manifest) == "PASS")
    killed = 1
    rr, bb = fixture(("zero", "object", "valid", "exact"))
    weak = mutant(source, 'component_rows = list_field(bom,"components","sbom_components")',
                  'component_rows = bom.get("components") or []')
    check(result(weak, rr, bb, manifest) == "PASS")
    killed += 1
    rr, bb = fixture(("one", "empty", "valid", "exact"))
    bb["dependencies"] = [{"ref":"root","dependsOn":[]}]
    check(result(m, rr, bb, manifest) == "sbom_package_coverage")
    weak = mutant(source, "set(components)==set(packages)", "True")
    check(result(weak, rr, bb, manifest) == "PASS")
    killed += 1
    rr, bb = fixture(("one", "omitted", "valid", "exact"))
    bb["dependencies"] = [{"ref":"root","dependsOn":[]}]
    check(result(m, rr, bb, manifest) == "sbom_components")
    weakened = source.replace('require(not packages,"sbom_components")', 'pass')
    check(weakened != source and weakened.count("set(components)==set(packages)") == 1)
    weak = mutant(weakened, "set(components)==set(packages)", "True")
    check(result(weak, rr, bb, manifest) == "PASS")
    killed += 1
    rr, bb = fixture(("zero", "omitted", "valid", "empty"))
    weak = mutant(source, "dep_refs==refs", "True")
    check(result(weak, rr, bb, manifest) == "PASS")
    killed += 1
    rr, bb = fixture(("zero", "omitted", "valid", "exact"))
    weak = mutant(source, "or alerts or not packages or unversioned_purl is not None",
                  "or alerts or unversioned_purl is not None")
    check(weak.validate_reports(bytes_(rr), bytes_(bb), manifest)["status"] == "SCOPED_RECEIPT_VALIDATED")
    killed += 1
    # Full local wrapper, using only a mocked scanner and image observation.
    calls = []
    def fake(snapshot, sbom):
        check({p.relative_to(snapshot).as_posix():p.read_bytes()
               for p in snapshot.rglob("*") if p.is_file()} == FIXTURE)
        calls.append(sbom)
        return bytes_(bb if sbom else rr)
    output = tmp/"new-zero-components"
    receipt = m.run(prepared, output, scanner=fake,
                    image_check=lambda:("containerd-platform-manifest",m.MANIFEST),temp_parent=tmp)
    access_flags(receipt)
    check(calls == [False, True] and receipt["status"] == "REVIEW_REQUIRED")
    check(receipt["declared_packages"] == receipt["sbom_components"] == 0)
    check(receipt["verified_files"] == len(manifest))
    check(h((output/"cyclonedx.json").read_bytes()) == receipt["cyclonedx_json_sha256"])
    check(json.loads((output/"receipt.json").read_bytes()) == receipt)
    return {"zero_shape_worlds":worlds,"zero_shape_admitted":admitted,
            "zero_shape_fp":fp,"zero_shape_fn":fn,"zero_shape_review_required":review,
            "zero_shape_validated":validated,"zero_shape_reason_controls":len(controls),
            "zero_shape_mutants":killed,"zero_shape_reason_mutants":reason_mutants,
            "zero_shape_fake_scans":len(calls)}


def replay_zero_pilot(m, path):
    # Known answer raw artifact hashes and source manifest independent of
    # candidate, from the earlier owner-authorized actual synthetic exports.
    sample = (41, "f98b2411c24b983af10ccd56f8a27bba0fadc5a179b7c5b882ad1a1b72d1441c")
    fixtures = (
        ("plain", (4940, "a220d02cf29b9f6ea2eeca5d6882f3f505fa419284c2ddf211863e2d899ec5f6"),
         (1190, "49ee8c9c14a72a2b625f0fd98f0592549c84d938828c16b74dd3629c01f56e14"),
         [("sample.py", *sample)]),
        ("pep621", (12694, "1d6b67604ba02f2bcf87252ca1b1ea2051ce4c28374cc97f3de6d5690fc1fdec"),
         (1190, "8c439a927813c017bae24608c9d67c10ce320562ab8a5865a34ea43e95938184"),
         [("LICENSE",29,"f58783d38481ddcedebde2b7909d322fc272c80ce387e1d3679a29e356d6a00b"),
          ("README.md",20,"51b263384a396b5770af000c06f434a817fa28f5f60b5b9096aa585cd7f9aaef"),
          ("pyproject.toml",391,"8660c11a67962dc174e7fc03f82df2abd528a442c794450053f5908873a74876"),
          ("src/demo_retry/__init__.py",*sample)]),
    )
    outcomes = []
    for name, license_identity, bom_identity, rows in fixtures:
        raw, bom = [(path/name/file).read_bytes() for file in ("json.json","cyclonedx.json")]
        check((len(raw),h(raw)) == license_identity and (len(bom),h(bom)) == bom_identity)
        rr, bb = json.loads(raw), json.loads(bom)
        check(rr["packages"] == rr["dependencies"] == [] and "components" not in bb)
        check(len(bb["dependencies"]) == 1 and
              bb["dependencies"][0]["ref"] == bb["metadata"]["component"]["bom-ref"])
        manifest = [{"path":p,"size":size,"sha256":sha} for p,size,sha in rows]
        receipt = m.validate_reports(raw,bom,manifest)
        check(receipt["status"] == "REVIEW_REQUIRED")
        check(receipt["declared_packages"] == receipt["sbom_components"] == 0)
        check(receipt["verified_files"] == len(rows))
        outcomes.append({"fixture":name,"verified_files":len(rows),
                         "unknown_file_licenses":receipt["unknown_file_licenses"],
                         "status":receipt["status"]})
    return outcomes


def unversioned_root_checks(m,source,tmp):
    name = "synthetic-license"
    bare = "pkg:npm/synthetic-license"
    missing = object()
    known = ("nolock","lock")
    source_states = (*known,"absent","tamper","mode","public","versioned",
                     "lock-name","lock-root-version","lock-missing")
    version_states = ("empty","missing","null","false","space","numeric")
    purl_states = ("bare","wrong-name","qualified","versioned")
    sbom_states = ("empty","missing","null","versioned")
    path_states = ("root","nested","multi")
    graph_states = ("root-edge","no-edge")
    expected_rows = {(state,"empty","bare","empty","root","root-edge") for state in known}

    def provenance(state):
        declaration={"name":name,"private":True}
        lock={"name":name,"lockfileVersion":3,"packages":{"":{"name":name}}}
        if state=="public": declaration["private"]=False
        if state=="versioned": declaration["version"]="0.1.0"
        if state=="lock-name": lock["name"]="other"
        if state=="lock-root-version": lock["packages"][""]["version"]="0.1.0"
        rows={"package.json":bytes_(declaration)+b"\n",
              "nested/package.json":b'{"name":"nested","private":true}\n',
              "sample.js":b"// SPDX-License-Identifier: MIT\n"}
        if state in ("lock","lock-name","lock-root-version","lock-missing"):
            rows["package-lock.json"]=bytes_(lock)+b"\n"
        files={}
        manifest=[]
        for path,raw in sorted(rows.items()):
            mode="100755" if state=="mode" and path=="package.json" else "100644"
            oid=sha1(f"blob {len(raw)}\0".encode()+raw,usedforsecurity=False).hexdigest()
            files[path]=(mode,oid,raw)
            manifest.append({"path":path,"git_mode":mode,"git_blob":oid,"size":len(raw),"sha256":h(raw)})
        if state=="tamper":
            mode,oid,raw=files["package.json"]
            files["package.json"]=(mode,oid,raw+b" ")
        if state=="lock-missing": files.pop("package-lock.json")
        return manifest,None if state=="absent" else files

    def fixture(world):
        state,rv,pv,cv,path_state,graph=world
        manifest,files=provenance(state)
        rr,bb=reports(manifest)
        row=rr["packages"][0]
        row["datafile_paths"]={"root":["package.json"],"nested":["nested/package.json"],
                               "multi":["package.json","nested/package.json"]}[path_state]
        purl={"bare":bare,"wrong-name":"pkg:npm/other","qualified":bare+"?x=y",
              "versioned":bare+"@1.0.0"}[pv]
        row["purl"]=bb["components"][0]["purl"]=purl
        values={"empty":"","missing":missing,"null":None,"false":False,"space":" ",
                "numeric":0,"versioned":"1.0.0"}
        for obj,val in ((row,values[rv]),(bb["components"][0],values[cv])):
            if val is missing:
                obj.pop("version")
            else:
                obj["version"]=val
        if graph=="no-edge":
            bb["dependencies"][0]["dependsOn"]=[]
        return rr,bb,manifest,files

    def validate(rr,bb,manifest,files,subject=m):
        return subject.validate_reports(bytes_(rr),bytes_(bb),manifest,source_files=files)

    worlds=admitted=fp=fn=0
    for world in product(source_states,version_states,purl_states,sbom_states,path_states,graph_states):
        rr,bb,manifest,files=fixture(world)
        want=world in expected_rows
        actual=exc_reason(lambda:validate(rr,bb,manifest,files))=="PASS"
        worlds+=1;admitted+=int(actual)
        fp+=int(actual and not want);fn+=int(want and not actual)
        if actual:
            result=validate(rr,bb,manifest,files)
            check(result["status"]=="REVIEW_REQUIRED"
                  and result["unversioned_first_party_roots"]==1
                  and result["declared_packages"]==result["sbom_components"]==1
                  and result["purl_structure_scope"]=="conservative_versioned_subset_plus_unversioned_private_root")
    check((worlds,admitted,fp,fn)==(5760,2,0,0))

    base=("lock","empty","bare","empty","root","root-edge")
    controls=[]
    for state in source_states:
        if state not in known:
            controls.append(((state,*base[1:]),"package_identity"))
    for mode in ("missing","null","false","numeric"):
        controls.append(((base[0],mode,*base[2:]),"package_identity"))
    controls.append(((base[0],"space",*base[2:]),"package_purl"))
    for purl in ("wrong-name","qualified","versioned"):
        controls.append(((base[0],base[1],purl,*base[3:]),"package_identity"))
    for state in ("missing","null","versioned"):
        controls.append(((*base[:3],state,*base[4:]),"sbom_identity"))
    for path_state in ("nested","multi"):
        controls.append(((*base[:4],path_state,base[5]),"package_identity"))
    controls.append(((*base[:5],"no-edge"),"sbom_dependency_ref"))
    for world,why in controls:
        rr,bb,manifest,files=fixture(world)
        check(exc_reason(lambda:validate(rr,bb,manifest,files))==why,(world,why))

    # Additional direct source-binding negatives, using internally consistent
    # synthetic receipts where possible; no actual Git/registry identity inference.
    def replace_source(rr,manifest,files,path,raw):
        mode,_,_=files[path]
        oid=sha1(f"blob {len(raw)}\0".encode()+raw,usedforsecurity=False).hexdigest()
        files[path]=(mode,oid,raw)
        row=next(x for x in manifest if x["path"]==path)
        row.update(git_blob=oid,size=len(raw),sha256=h(raw))
        rr_file=next(x for x in rr["files"] if x["path"]==path)
        rr_file.update(size=len(raw),sha256=h(raw))

    extra_controls=0
    for raw,path in [
        (b'{"name":"synthetic-license","private":true,"private":false}',"package.json"),
        (b'{"name":"synthetic-license","private":1}',"package.json"),
        (b'{"name":"other","private":true}',"package.json"),
        (b'{"name":"synthetic-license","private":true,"version":null}',"package.json"),
        (b'{"name":"synthetic-license","lockfileVersion":3,"version":"","packages":{"":{"name":"synthetic-license"}}}',"package-lock.json"),
        (b'{"name":"synthetic-license","lockfileVersion":2,"packages":{"":{"name":"synthetic-license"}}}',"package-lock.json"),
        (b'{"name":"synthetic-license","lockfileVersion":3,"packages":{"":{"name":"other"}}}',"package-lock.json"),
        (b'{"name":"synthetic-license","lockfileVersion":3,"packages":{"":{"name":"synthetic-license","version":null}}}',"package-lock.json"),
    ]:
        rr,bb,manifest,files=fixture(base)
        replace_source(rr,manifest,files,path,raw)
        check(exc_reason(lambda:validate(rr,bb,manifest,files))=="package_identity")
        extra_controls+=1
    rr,bb,manifest,files=fixture(base)
    mode,_,raw=files["package.json"]
    fake_oid="1"*40
    files["package.json"]=(mode,fake_oid,raw)
    next(x for x in manifest if x["path"]=="package.json")["git_blob"]=fake_oid
    check(exc_reason(lambda:validate(rr,bb,manifest,files))=="package_identity")
    extra_controls+=1
    fake_oid_case=(rr,bb,manifest,files)
    rr,bb,manifest,files=fixture(base)
    root_row=next(x for x in manifest if x["path"]=="package.json")
    root_row["sha256"]="f"*64
    next(x for x in rr["files"] if x["path"]=="package.json")["sha256"]="f"*64
    check(exc_reason(lambda:validate(rr,bb,manifest,files))=="package_identity")
    extra_controls+=1
    fake_sha_case=(rr,bb,manifest,files)
    rr,bb,manifest,files=fixture(base)
    manifest.append(deepcopy(next(x for x in manifest if x["path"]=="package.json")))
    check(exc_reason(lambda:validate(rr,bb,manifest,files))=="package_identity")
    extra_controls+=1
    rr,bb,manifest,files=fixture(base)
    files["npm-shrinkwrap.json"]=files["package-lock.json"]
    check(exc_reason(lambda:validate(rr,bb,manifest,files))=="package_identity")
    extra_controls+=1
    rr,bb,manifest,files=fixture(base)
    rr["packages"].append(deepcopy(rr["packages"][0]))
    check(exc_reason(lambda:validate(rr,bb,manifest,files))=="package_identity")
    extra_controls+=1

    # Preserve strict versioned dependency identity alongside the single root.
    rr,bb,manifest,files=fixture(base)
    child=deepcopy(rr["packages"][0])
    child.update(purl="pkg:npm/child@1.2.3",name="child",version="1.2.3",
                 datafile_paths=["package-lock.json"])
    rr["packages"].append(child)
    c=deepcopy(bb["components"][0])
    c.update(purl=child["purl"],name=child["name"],version=child["version"])
    c["bom-ref"]="child"
    bb["components"].append(c)
    bb["dependencies"].append({"ref":"child","dependsOn":[]})
    bb["dependencies"][1]["dependsOn"]=["child"]
    both=validate(rr,bb,manifest,files)
    check(both["declared_packages"]==both["sbom_components"]==2 and
          both["unversioned_first_party_roots"]==1 and both["status"]=="REVIEW_REQUIRED")
    child["version"]=""
    c["version"]=""
    check(exc_reason(lambda:validate(rr,bb,manifest,files))=="package_identity")
    extra_controls+=1

    # Actual source mutants: source identity, declaration, paths, direct root
    # binding and status. Max-one guard is a reason-specific redundant defense.
    cases=[
        ('declaration.get("private") is True',"True",("public",*base[1:])),
        ('"version" not in declaration',"True",("versioned",*base[1:])),
        ('"version" not in root',"True",("lock-root-version",*base[1:])),
        ('purl == "pkg:npm/" + name',"True",(*base[:2],"wrong-name",*base[3:])),
        ('paths == ["package.json"]',"True",(*base[:4],"nested",base[5])),
        ('components[unversioned_purl] in root_edges',"True",(*base[:5],"no-edge")),
    ]
    killed=0
    for old,new,world in cases:
        rr,bb,manifest,files=fixture(world)
        check(exc_reason(lambda:validate(rr,bb,manifest,files))!="PASS",old)
        weak=mutant(source,old,new)
        check(exc_reason(lambda:validate(rr,bb,manifest,files,weak))=="PASS",old)
        killed+=1
    for old,case in (('object_id("blob",raw) == oid',fake_oid_case),
                     ('digest(raw) == row.get("sha256")',fake_sha_case)):
        weak=mutant(source,old,"True")
        check(exc_reason(lambda:validate(*case,weak))=="PASS",old)
        killed+=1
    rr,bb,manifest,files=fixture(base)
    weak=mutant(source,"or alerts or not packages or unversioned_purl is not None",
                "or alerts or not packages")
    check(validate(rr,bb,manifest,files,weak)["status"]=="SCOPED_RECEIPT_VALIDATED")
    killed+=1
    rr,bb,manifest,files=fixture(base)
    rr["packages"].append(deepcopy(rr["packages"][0]))
    weak=mutant(source,'require(unversioned_purl is None,"package_identity")','pass')
    check(exc_reason(lambda:validate(rr,bb,manifest,files,weak))=="package_purl")
    reason_mutants=1

    # Actual local wrapper using only synthetic source files and fake scanner;
    # independent source producer is a disposable Git repository.
    rr,bb,manifest,files=fixture(base)
    repo=tmp/"unversioned-repo"; repo.mkdir()
    git(repo,"init","-q")
    for key,val in (("user.name","synthetic"),("user.email","synthetic@example.invalid"),
                    ("commit.gpgSign","false"),("core.autocrlf","false"),
                    ("remote.origin.url","https://github.com/altsun/synthetic-license.git")):
        git(repo,"config",key,val)
    for path,(_,_,raw) in files.items():
        target=repo/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    git(repo,"add","--",*files)
    git(repo,"commit","-q","-m","synthetic unversioned")
    commit=git(repo,"rev-parse","HEAD").decode().strip()
    prepared=m.prepare(repo,"altsun/synthetic-license",commit)
    check(prepared[1]==manifest and prepared[2]==files)
    calls=[]
    def fake(snapshot,sbom):
        check({x.relative_to(snapshot).as_posix():x.read_bytes()
               for x in snapshot.rglob("*") if x.is_file()}=={k:v[2] for k,v in files.items()})
        calls.append(sbom)
        return bytes_(bb if sbom else rr)
    out=tmp/"new-unversioned"
    receipt=m.run(prepared,out,scanner=fake,
                  image_check=lambda:("containerd-platform-manifest",m.MANIFEST),temp_parent=tmp)
    access_flags(receipt)
    check(calls==[False,True] and receipt["status"]=="REVIEW_REQUIRED"
          and receipt["unversioned_first_party_roots"]==1
          and receipt["declared_packages"]==receipt["sbom_components"]==1)
    check(json.loads((out/"receipt.json").read_bytes())==receipt)
    return {"unversioned_worlds":worlds,"unversioned_admitted":admitted,"unversioned_fp":fp,
            "unversioned_fn":fn,"unversioned_reason_controls":len(controls)+extra_controls,
            "unversioned_mutants":killed,"unversioned_reason_mutants":reason_mutants,
            "unversioned_fake_scans":len(calls)}


def replay_unversioned_pilot(m,path):
    common=("sample.js",52,"4be3e984a3b84007ff5e7c54070c77b4b775ae2963ad7638ff4099531acde7ea")
    fixtures=(
        ("unversioned",(14812,"568c5ce217c39ff82f5d4e0c1956576d4d7f74fdecc507bfafd213f609de21f4"),
         (1996,"5e1f7d9b5e0d9b048e031e3835cdebe67ff5fce5a2343ceec164676dea342338"),
         [("package-lock.json",305,"7b41134f02e26347094530c36e65ca8639a804a3bed915df766f1ef8da610ba8"),
          ("package.json",95,"857754e450c6753abef05e9a611f63d296b2cd84dd68d486ba0aeb5bd5ce1895"),common]),
        ("versioned",(15102,"84de4c4aa4fd4ce7258072b59501b60390a370ad79b3077ed4aba5d775c40038"),
         (2200,"4849b2708ecfc2af895200c7c438584030798401acb770ce44d796eabc198849"),
         [("package-lock.json",345,"005d919519b45dc8ad3fe07bac344e368afac11348f99ce5911f55b9f6787d11"),
          ("package.json",115,"b611883a003a324ff449bb42876a3a967802bd6e7341da582502993480364636"),common]),
    )
    outputs=[]
    for name,li,bi,rows in fixtures:
        raw,bom=[(path/name/file).read_bytes() for file in ("json.json","cyclonedx.json")]
        check((len(raw),h(raw))==li and (len(bom),h(bom))==bi)
        manifest=[];files={}
        for p,size,sha in rows:
            source=(path/name/"input"/p).read_bytes()
            check((len(source),h(source))==(size,sha))
            oid=sha1(f"blob {size}\0".encode()+source,usedforsecurity=False).hexdigest()
            files[p]=("100644",oid,source)
            manifest.append({"path":p,"size":size,"sha256":sha,"git_mode":"100644","git_blob":oid})
        declaration=json.loads(files["package.json"][2]); lock=json.loads(files["package-lock.json"][2])
        version="" if name=="unversioned" else "0.1.0"
        check(("version" not in declaration)==(name=="unversioned"))
        check(("version" not in lock and "version" not in lock["packages"][""])==(name=="unversioned"))
        rr,bb=json.loads(raw),json.loads(bom)
        purl="pkg:npm/synthetic-private-app"+("@0.1.0" if version else "")
        check(len(rr["packages"])==len(bb["components"])==1)
        check((rr["packages"][0]["name"],rr["packages"][0]["version"],rr["packages"][0]["purl"],
               rr["packages"][0]["datafile_paths"])==("synthetic-private-app",version,purl,["package.json"]))
        check((bb["components"][0]["name"],bb["components"][0]["version"],
               bb["components"][0]["purl"])==("synthetic-private-app",version,purl))
        root=bb["metadata"]["component"]["bom-ref"]; child=bb["components"][0]["bom-ref"]
        deps={row["ref"]:row.get("dependsOn",[]) for row in bb["dependencies"]}
        check(deps=={root:[child],child:[]} and len(rr["dependencies"])==2)
        result=m.validate_reports(raw,bom,manifest,source_files=files)
        check(result["verified_files"]==3 and result["declared_packages"]==result["sbom_components"]==1)
        check(result["unversioned_first_party_roots"]==int(name=="unversioned"))
        if name=="unversioned": check(result["status"]=="REVIEW_REQUIRED")
        outputs.append({"fixture":name,"verified_files":3,"packages":1,
                        "unversioned_first_party_roots":result["unversioned_first_party_roots"],
                        "status":result["status"],"unknown_file_licenses":result["unknown_file_licenses"]})
    return outputs


def empty_file_checks(m,source,tmp):
    # Independent known-answer table: status observations are ordinary scanned
    # or explicit ignored-empty-file for the mathematical empty byte string
    # with the exact null/blank exporter sentinel.
    # The expected digest is literal, independent of runner digest().
    empty_sha="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    check(h(b"")==empty_sha)
    fixture={**FIXTURE,"docs/.nojekyll":b""}
    root=tmp/"empty-repo"
    old=make_repo(root)
    check(len(old)==40)
    (root/"docs").mkdir()
    (root/"docs/.nojekyll").write_bytes(b"")
    git(root,"add","--","docs/.nojekyll")
    git(root,"commit","-q","-m","synthetic empty file")
    commit=git(root,"rev-parse","HEAD").decode().strip()
    expected=oracle_manifest(root,commit,fixture)
    prepared=m.prepare(root,"altsun/synthetic-license",commit)
    check(prepared[1]==expected)
    report,bom=reports(expected)
    path="docs/.nojekyll"
    def find(r):
        return next(row for row in r["files"] if row["path"]==path)
    # Each axis uses a fixed known-answer set, not the runner status set.
    # "missing" is represented by omission, not a JSON string.
    absent=object()
    statuses=["scanned","application-package","ignored-empty-file","ignored",None,absent]
    expressions=["MIT","",None]
    world_count=admitted=review=fp=fn=0
    for is_empty,status,size,sha,archive,errors,expression in product(
            (True,False), statuses,(0,1,None,False,absent),
            (empty_sha,h(b"x"),"","f"*64,None,absent),
            (False,True,None,absent), (None,["synthetic"]), expressions):
        # The source consists of either zero bytes or the single byte x.
        rows=deepcopy(expected)
        source_row=next(row for row in rows if row["path"]==path)
        source_row.update(size=0 if is_empty else 1,sha256=empty_sha if is_empty else h(b"x"))
        r=deepcopy(report)
        row=find(r)
        for key,value in (("status",status),("size",size),("sha256",sha),
                          ("is_archive",archive),("scan_errors",errors),
                          ("detected_license_expression_spdx",expression)):
            if value is absent: row.pop(key,None)
            else: row[key]=value
        # Explicit known-answer status table keyed by fixture byte identity;
        # integer shape is a separate typed field, bool is not numeric.
        allowed=(("scanned","application-package","ignored-empty-file")
                 if is_empty else ("scanned","application-package"))
        exact_pair=((0,empty_sha) if is_empty else (1,h(b"x")))
        reported=(size is None and sha=="") if status=="ignored-empty-file" else (
                  type(size) is int and (size,sha)==exact_pair)
        want=(status in allowed and reported and archive is False
              and errors is None and expression in ("MIT",""))
        try:
            receipt=m.validate_reports(bytes_(r),bytes_(bom),rows)
        except m.Hold:
            actual=False
        else:
            actual=True
            if want:
                skipped=int(status=="ignored-empty-file")
                unknown=int(skipped or expression=="")
                check((receipt["verified_files"],receipt["report_digest_verified_files"],
                       receipt["source_only_ignored_empty_files"],receipt["unknown_file_licenses"],
                       receipt["status"])==
                      (3,3-skipped,skipped,unknown,
                       "REVIEW_REQUIRED" if unknown else "SCOPED_RECEIPT_VALIDATED"))
                review+=int(receipt["status"]=="REVIEW_REQUIRED")
        world_count+=1; admitted+=int(actual)
        fp+=int(actual and not want); fn+=int(want and not actual)
    check((world_count,admitted,review,fp,fn)==(8640,10,6,0,0))

    valid=deepcopy(report)
    find(valid).update(status="ignored-empty-file",size=None,sha256="",
                       detected_license_expression_spdx="")
    check(m.validate_reports(bytes_(valid),bytes_(bom),expected)["status"]=="REVIEW_REQUIRED")
    controls=[
        ("license_incomplete",lambda r:find(r).update(status="ignored")),
        ("license_incomplete",lambda r:find(r).pop("status")),
        ("license_incomplete",lambda r:find(r).update(status=None)),
        ("license_incomplete",lambda r:find(r).update(is_archive=None)),
        ("license_incomplete",lambda r:find(r).pop("is_archive")),
        ("license_file_error",lambda r:find(r).update(is_archive=True)),
        ("license_file_error",lambda r:find(r).update(scan_errors=["synthetic"])),
        ("license_file_digest",lambda r:find(r).update(size=0)),
        ("license_file_digest",lambda r:find(r).update(size=0,sha256=empty_sha)),
        ("license_file_digest",lambda r:find(r).pop("size")),
        ("license_file_digest",lambda r:find(r).update(size=False)),
        ("license_file_digest",lambda r:find(r).update(size=1)),
        ("license_file_digest",lambda r:find(r).update(sha256=None)),
        ("license_file_digest",lambda r:find(r).update(sha256=empty_sha)),
        ("license_file_digest",lambda r:find(r).pop("sha256")),
        ("license_file_digest",lambda r:find(r).update(sha256="f"*64)),
        ("license_path",lambda r:find(r).update(path="docs/wrong")),
        ("license_path",lambda r:r["files"].append(deepcopy(find(r)))),
        ("license_file_coverage",lambda r:r["files"].remove(find(r))),
        ("license_shape",lambda r:find(r).update(detected_license_expression_spdx=None)),
    ]
    for reason,alter in controls:
        r=deepcopy(valid); alter(r)
        check(result(m,r,bom,expected)==reason,reason)
    nonempty=deepcopy(expected)
    next(row for row in nonempty if row["path"]==path).update(size=1,sha256=h(b"x"))
    r=deepcopy(valid)  # exact sentinel cannot establish identity of a nonempty file
    check(result(m,r,bom,nonempty)=="license_incomplete")
    # Status-only and identity-only acceptances are both forbidden. Mutants
    # exercise the actual validator with one reason-specific witness each.
    cases=[
        ('expected[path] == (0, digest(b""))',"True",r,nonempty,"license_incomplete"),
        ('row.get("status") == "ignored-empty-file"','row.get("status") in ("ignored-empty-file","ignored")',
         deepcopy(valid),expected,"license_incomplete"),
        ('"size" in row and row["size"] is None','row.get("size") is None',
         deepcopy(valid),expected,"license_file_digest"),
        ('row["size"] is None','True',deepcopy(valid),expected,"license_file_digest"),
        ('row["sha256"] == ""','True',deepcopy(valid),expected,"license_file_digest"),
    ]
    find(cases[1][2]).update(status="ignored")
    find(cases[2][2]).pop("size")
    find(cases[3][2]).update(size=0)
    find(cases[4][2]).update(sha256="f"*64)
    for before,after,r,rows,reason in cases:
        check(result(m,r,bom,rows)==reason)
        check(result(mutant(source,before,after),r,bom,rows)=="PASS",before)
    known=deepcopy(valid);find(known).update(detected_license_expression_spdx="MIT")
    correct=m.validate_reports(bytes_(known),bytes_(bom),expected)
    check(correct["unknown_file_licenses"]==correct["source_only_ignored_empty_files"]==1
          and correct["report_digest_verified_files"]==2
          and correct["status"]=="REVIEW_REQUIRED")
    wrong=mutant(source,"unknown_expression or ignored_empty","unknown_expression")
    wrong_receipt=wrong.validate_reports(bytes_(known),bytes_(bom),expected)
    check(wrong_receipt["status"]=="SCOPED_RECEIPT_VALIDATED")
    wrong=mutant(source,"source_only_ignored_empty_files += int(ignored_empty)",
                 "source_only_ignored_empty_files += 0")
    wrong_receipt=wrong.validate_reports(bytes_(known),bytes_(bom),expected)
    check(wrong_receipt["source_only_ignored_empty_files"]==0)
    wrong=mutant(source,"len(seen)-source_only_ignored_empty_files","len(seen)")
    wrong_receipt=wrong.validate_reports(bytes_(known),bytes_(bom),expected)
    check(wrong_receipt["report_digest_verified_files"]==3)
    fake_calls=[]
    def fake(snapshot,sbom):
        check({f.relative_to(snapshot).as_posix():f.read_bytes()
               for f in snapshot.rglob("*") if f.is_file()}==fixture)
        fake_calls.append(sbom)
        return bytes_(bom if sbom else valid)
    receipt=m.run(prepared,tmp/"empty-receipt",scanner=fake,
                  image_check=lambda:("legacy-config-id",m.IMAGE_ID),temp_parent=tmp)
    access_flags(receipt)
    check(fake_calls==[False,True] and receipt["verified_files"]==3
          and receipt["source_only_ignored_empty_files"]==receipt["unknown_file_licenses"]==1
          and receipt["report_digest_verified_files"]==2
          and receipt["status"]=="REVIEW_REQUIRED")
    return {"empty_file_worlds":world_count,"empty_file_admitted":admitted,
            "empty_file_review_required":review,"empty_file_fp":fp,"empty_file_fn":fn,
            "empty_file_reason_controls":len(controls)+1,"empty_file_mutants":8,
            "empty_file_fake_scans":len(fake_calls)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-dir",type=Path,help="Optional exact previously produced synthetic outputs")
    parser.add_argument("--zero-pilot-dir",type=Path,help="Optional exact previously produced zero-discovered synthetic outputs")
    parser.add_argument("--unversioned-pilot-dir",type=Path,help="Optional exact prior synthetic npm root outputs")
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
        receipt=m.run(prepared,out,scanner=fake,image_check=lambda:("legacy-config-id",m.IMAGE_ID),temp_parent=tmp)
        access_flags(receipt)
        check(calls==[False,True] and receipt["status"]=="SCOPED_RECEIPT_VALIDATED")
        check(receipt["image_identity_mode"]=="legacy-config-id"
              and receipt["local_image_id"]==m.IMAGE_ID and receipt["pinned_config_digest"]==m.IMAGE_ID
              and receipt["config_digest_observation"]=="inspect_id")
        check({p.name for p in out.iterdir()}=={"license.json","cyclonedx.json","source-manifest.json","receipt.json"})
        check(h((out/"license.json").read_bytes())==receipt["license_json_sha256"])
        containerd_calls=[]
        def fake_containerd(snapshot,sbom):
            seen={p.relative_to(snapshot).as_posix():p.read_bytes()
                  for p in snapshot.rglob("*") if p.is_file()}
            check(seen==FIXTURE)
            containerd_calls.append(sbom)
            return bytes_(b if sbom else r)
        alternate=m.run(prepared,tmp/"new-containerd",scanner=fake_containerd,
                        image_check=lambda:("containerd-platform-manifest",m.MANIFEST),
                        temp_parent=tmp)
        access_flags(alternate)
        check(containerd_calls==[False,True] and alternate["status"]=="SCOPED_RECEIPT_VALIDATED")
        check(alternate["image_identity_mode"]=="containerd-platform-manifest"
              and alternate["local_image_id"]==m.MANIFEST
              and alternate["pinned_config_digest"]==m.IMAGE_ID
              and alternate["config_digest_observation"]=="pinned_manifest_binding")
        check(h((out/"cyclonedx.json").read_bytes())==receipt["cyclonedx_json_sha256"])
        check(exc_reason(lambda:m.run(prepared,out,scanner=fake,image_check=lambda:("legacy-config-id",m.IMAGE_ID),temp_parent=tmp))=="output_destination")
        def mutate_snapshot(snapshot,sbom):
            (snapshot/"package.json").write_bytes(b"changed")
            return bytes_(r)
        rejected=tmp/"rejected"
        check(exc_reason(lambda:m.run(prepared,rejected,scanner=mutate_snapshot,image_check=lambda:("legacy-config-id",m.IMAGE_ID),
                                       temp_parent=tmp))=="snapshot_changed")
        check(not rejected.exists())
        def failed_scan(snapshot,sbom):
            raise m.Hold("scan_process_failed")
        check(exc_reason(lambda:m.run(prepared,rejected,scanner=failed_scan,image_check=lambda:("legacy-config-id",m.IMAGE_ID),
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
        image_results=image_identity_checks(m,source)
        zero_results=zero_component_checks(m,source,manifest,prepared,tmp)
        zero_pilot = replay_zero_pilot(m,options.zero_pilot_dir) if options.zero_pilot_dir else []
        unversioned_results=unversioned_root_checks(m,source,tmp)
        unversioned_pilot=replay_unversioned_pilot(m,options.unversioned_pilot_dir) if options.unversioned_pilot_dir else []
        empty_results=empty_file_checks(m,source,tmp)
        print(json.dumps({**image_results,**zero_results,**unversioned_results,**empty_results,
                          "unversioned_pilot_replayed":unversioned_pilot,
                          "zero_pilot_replayed":zero_pilot,"worlds":worlds,"admitted":admitted,"fp":fp,"fn":fn,
                          "report_reason_controls":len(reasons)+len(more)+2+len(malformed_purls),
                          "source_reason_controls":source_controls,"mutants":killed,
                          "fake_scans":len(calls),"containerd_fake_scans":len(containerd_calls),"real_docker_invocations":0,
                          "actual_preview_cli_exits":[one[0],two[0],incomplete[0]],
                          "prior_synthetic_pilot_replayed":pilot},sort_keys=True))


if __name__=="__main__":
    main()
