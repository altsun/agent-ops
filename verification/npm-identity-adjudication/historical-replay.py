"""Optional read-only replay of previously retained, public exact record bytes."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

HERE=Path(__file__).resolve().parent

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

p=load(HERE/"adjudicate.py","identity_preview")
canonical_path=HERE.parent/"osv-report"/"report.py"
raw=canonical_path.read_bytes()
p.need(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="f61ddab0f115d1a2c05613cc263405bc603d0248",
       "canonical inventory source mismatch")
report=load(canonical_path,"canonical_inventory")
DOSS_DIGEST="ca81a306754316534bb276f21bfac0096dbc80ce345c2d503db8585d430f1687"
CACHED_ZIP="f8551b92992dddfd011bd74ce5149806d58e418697fc9ebfae124e4d3a93aa6b"
HOSTED_ZIP="3bb13d1cb42ad78816ea1ca55e6bf72b555686be72995e1f28a39beb660dd307"
MT="cc9dd932a00b7b26633cc3719b0f895ca5efa822"
MIRROR="abd00622066feb69095a6e9f744538a2f5cc2fe9"

def inventory(repo,rev,path,expected,pairs):
    mode=subprocess.check_output(["git","-C",str(repo),"ls-tree",rev,"--",path]).split()
    p.need(bool(mode) and mode[0]==b"100644","lock mode")
    raw=subprocess.check_output(["git","-C",str(repo),"show",rev+":"+path])
    p.need(p.sha(raw)==expected,"lock bytes")
    inventory=report.expected_inventory("package-lock.json",raw)
    p.need(len(inventory)==pairs,"lock count")
    return {name for name,version in inventory}

def replay(archive,mt_repo,mirror_repo):
    dossier=p.decode_record((HERE/"historical-dossier.json").read_bytes())
    meta=dossier["unresolved"]
    rows=meta["rows"]
    p.need(dossier["kind"]=="unresolved-identity-only" and dossier["commit"]==MT
           and dossier["archive_sha256"]==HOSTED_ZIP and dossier["records"]==235092
           and meta["count"]==len(rows)==122 and meta["truncated"] is False
           and meta["sha256"]==DOSS_DIGEST and p.sha(p.packed(sorted(rows,key=p.packed)))==DOSS_DIGEST,
           "historical dossier mismatch")
    expected={row["record_sha256"]:row for row in rows}
    p.need(len(expected)==122 and len({row["id_sha256"] for row in rows})==122,"duplicate dossier identity")
    locks=dossier["lock_sha256"]
    p.need(locks=={"root":"863dd424203f599f1741166c457952e69cb0b46c4adfce44cb501bedfafc89db",
                   "uploader":"b12a77b4a43a2817b2a918ec6c0538f0f08d0af7deda739f6a22ecf009b01388"},"hosted lock identity")
    nested="d2754995d9191b5a3805b97d2eb00c19475243a80bbc7b75a1abca8c32148dd2"
    p.need(dossier["observations"]["cached_archive_sha256"]==CACHED_ZIP
           and dossier["observations"]["mirror_commit"]==MIRROR
           and dossier["observations"]["mirror_lock_sha256"]==nested,"other provenance identity")
    # These prior immutable commits have byte-identical locks to hosted current
    # refs; exact byte hash, not checkout HEAD or local config, is the binding.
    mt_lock_rev="270059c3040bf14875b427979d05508002338fb7"
    mirror_lock_rev="f9ddacdd6816527290dcdb2478dfc9302a840c77"
    mt={"root":inventory(mt_repo,mt_lock_rev,"package-lock.json",locks["root"],26),
        "uploader":inventory(mt_repo,mt_lock_rev,"verification/release-auto-publisher/uploader/package-lock.json",locks["uploader"],136)}
    mir={"nested":inventory(mirror_repo,mirror_lock_rev,"tools/upstream/package-lock.json",nested,2)}
    mt_rows=[];mir_rows=[];matched=[];seen=set();records=0
    with archive.open("rb") as stream:
        p.need(0<archive.stat().st_size<=512*1024*1024,"archive cap")
        p.need(hashlib.file_digest(stream,"sha256").hexdigest()==CACHED_ZIP,"cached archive digest")
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            infos=z.infolist()
            p.need(0<len(infos)<=250000 and sum(i.file_size for i in infos)<=2*1024**3
                   and len({i.filename for i in infos})==len(infos),"archive inventory")
            for info in infos:
                name=info.filename
                p.need(not name.startswith(("/","\\")) and "\\" not in name and ":" not in name
                       and all(x not in ("",".","..") for x in name.rstrip("/").split("/")),"member path")
                if info.is_dir():continue
                p.need(name.endswith(".json") and 0<info.file_size<=16*1024**2,"member cap")
                with z.open(info) as f: raw=f.read(16*1024**2+1)
                p.need(len(raw)==info.file_size,"member byte count")
                records+=1
                digest=p.sha(raw)
                if digest not in expected:continue
                p.need(digest not in seen,"duplicate matched bytes")
                seen.add(digest)
                left=p.preview_row(raw,mt);right=p.preview_row(raw,mir)
                row=expected[digest]
                p.need(all(left[k]==right[k]==row[k] for k in ("id","id_sha256","record_sha256")),"exact record identity")
                matched.append(row);mt_rows.append(left);mir_rows.append(right)
    p.need(len(matched)==122 and records==235092 and seen==set(expected)
           and p.sha(p.packed(sorted(matched,key=p.packed)))==DOSS_DIGEST,"incomplete byte match")
    mt_receipt=p.receipt(mt_rows,CACHED_ZIP,locks,MT)
    mirror_receipt=p.receipt(mir_rows,CACHED_ZIP,{"nested":nested},MIRROR)
    holds=[row for row in mt_rows if any(s["status"]==p.HOLD for s in row["scopes"].values())]
    mirror_holds=[row for row in mir_rows if any(s["status"]==p.HOLD for s in row["scopes"].values())]
    print(p.packed({"matched":len(matched),"unmatched":len(expected)-len(matched),"cached_records":records,
          "dossier_digest":DOSS_DIGEST,"cached_archive_sha256":CACHED_ZIP,"hosted_archive_sha256":HOSTED_ZIP,
          "mt_counts":mt_receipt["counts"],"mirror_counts":mirror_receipt["counts"],
          "mt_receipt_digest":p.sha(p.packed(mt_receipt)),"mirror_receipt_digest":p.sha(p.packed(mirror_receipt)),
          "mt_holds":p.bound_rows(holds),"mirror_holds":p.bound_rows(mirror_holds),
          "gate_authority":False,"coverage_verified":False,"security_pass":False}).decode("ascii"))

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("--archive",type=Path,required=True)
    arg.add_argument("--mt-repo",type=Path,required=True)
    arg.add_argument("--mirror-repo",type=Path,required=True)
    args=arg.parse_args()
    try:replay(args.archive,args.mt_repo,args.mirror_repo)
    except (ValueError,OSError,RuntimeError,UnicodeError,zipfile.BadZipFile,subprocess.CalledProcessError):
        print("HOLD: historical replay unavailable or inconsistent")
        return 2
    return 0

if __name__=="__main__":sys.exit(main())
