"""Opt-in full archive identity guard; no scanner, downloads, or consumer activation."""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import zipfile
from urllib.parse import unquote

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import report


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ad=load(HERE.parent/"npm-identity-adjudication"/"adjudicate.py","identity_preview")
LOCKS={"root":"package-lock.json","uploader":"verification/release-auto-publisher/uploader/package-lock.json",
       "nested":"tools/upstream/package-lock.json"}
MAX_ZIP=512*1024*1024
MAX_ROWS=128
MAX_ROWS_BYTES=65536
SHA=re.compile(r"[0-9a-f]{40}")
HEX=re.compile(r"[0-9a-f]{64}")


def need(ok,reason):
    if not ok:raise ValueError(reason)


def timestamp(value,now):
    if not report._osv_timestamp(value):
        return False
    return dt.datetime.fromisoformat(value.replace("Z","+00:00"))<=now


def topology(scopes):
    return set(scopes) in ({"root"},{"nested"},{"root","uploader"})


def inventory(repo,commit,scope,expected):
    path=LOCKS[scope]
    mode=subprocess.check_output(["git","--no-replace-objects","-C",str(repo),"ls-tree",commit,"--",path],timeout=10).split()
    need(len(mode)==4 and mode[0]==b"100644" and mode[1]==b"blob" and SHA.fullmatch(mode[2].decode("ascii"))
         and mode[3].decode("utf-8")==path,"lock mode identity")
    raw=subprocess.check_output(["git","--no-replace-objects","-C",str(repo),"cat-file","blob",mode[2].decode("ascii")],timeout=10)
    need(0<len(raw)<=report.MAX_RECEIPT and hashlib.sha1(f"blob {len(raw)}\0".encode()+raw,usedforsecurity=False).hexdigest()==mode[2].decode("ascii")
         and ad.sha(raw)==expected,"lock bytes")
    pins=report.expected_inventory("package-lock.json",raw)
    need(bool(pins),"lock inventory")
    return {n for n,v in pins},len(pins)


def ordinary_name(name):
    # Existing canonical lowercase lock-name spelling, not broad case folding.
    return (type(name) is str and 0<len(name)<=214 and report.NPM_NAME.fullmatch(name) is not None
            and all(part not in (".","..") for part in name.lstrip("@").split("/")))


def exact_decoded_purl(value,name):
    if type(value) is not str or not value.startswith("pkg:npm/"):
        return False
    raw=value[len("pkg:npm/"):]
    if re.search(r"%(?![0-9a-fA-F]{2})",raw) or any(ch in raw for ch in "?#"):
        return False
    try:
        decoded=unquote(raw,encoding="utf-8",errors="strict")
    except UnicodeError:
        return False
    # Exactly one decode. Double encoding leaves '%' and cannot be a
    # canonical lowercase name. No qualifiers, fragments or aliases.
    return ordinary_name(decoded) and decoded==name


def classify_entry(entry,names,folded):
    package=entry.get("package") if type(entry) is dict else None
    if type(package) is dict and package.get("ecosystem")=="npm":
        name=package.get("name")
        if ordinary_name(name):
            if "purl" in package:
                if not exact_decoded_purl(package["purl"],name):
                    return ad.HOLD,"npm-purl-conflict"
            elif not ad.valid_name(name):
                # Legacy lowercase leading punctuation needs an exact PURL;
                # this is narrower than old guard, not guessed normalization.
                return ad.HOLD,"malformed-npm-name"
            return (ad.DELEGATE,"ordinary-locked") if name in names else (ad.DISJOINT,"ordinary-disjoint")
    return ad.classify_entry(entry,names,folded)


def evaluate(fd,by_scope,now):
    scopes=ad.scope_names(by_scope)
    need(isinstance(now,dt.datetime) and now.tzinfo is not None,"clock")
    counts={s:{"disjoint_records":0,"delegate_records":0,"hold_records":0,"delegate_entries":0} for s in scopes}
    reasons={s:{} for s in scopes}; ids=set();records=withdrawn=0
    rows=[];row_bytes=2;hold_rows=0;row_digest=hashlib.sha256()
    with zipfile.ZipFile(fd) as z:
        infos=z.infolist()
        need(0<len(infos)<=report.MAX_DB_MEMBERS and sum(i.file_size for i in infos)<=report.MAX_DB_EXPANDED
             and len({i.filename for i in infos})==len(infos),"archive inventory")
        for info in infos:
            name=info.filename
            need(not name.startswith(("/","\\")) and "\\" not in name and ":" not in name
                 and all(x not in ("",".","..") for x in name.rstrip("/").split("/")),"archive member path")
            if info.create_system==3:
                mode=stat.S_IFMT(info.external_attr>>16)
                need(mode in (0,stat.S_IFDIR if info.is_dir() else stat.S_IFREG),"member type")
            need(not (info.flag_bits&1) and info.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),"member encoding")
            if info.is_dir():continue
            need(name.endswith(".json") and 0<info.file_size<=report.MAX_ADVISORY,"member size")
            with z.open(info) as member:raw=member.read(report.MAX_ADVISORY+1)
            need(len(raw)==info.file_size,"member bytes")
            record=ad.decode_record(raw)
            aid=record.get("id") if type(record) is dict else None
            need(type(aid) is str and 0<len(aid.encode("utf-8"))<=4096 and aid.strip()
                 and aid not in ids and timestamp(record.get("modified"),now),"record identity")
            ids.add(aid);records+=1
            affected=record.get("affected")
            need(type(affected) is list and 0<len(affected)<=4096,"affected shape")
            if "withdrawn" in record:
                need(timestamp(record["withdrawn"],now),"withdrawal")
                withdrawn+=1
                continue
            row_scopes={}
            for scope,(names,folded) in scopes.items():
                states=[classify_entry(entry,names,folded) for entry in affected]
                statuses={v for v,_ in states}
                delegate=sum(v==ad.DELEGATE for v,_ in states)
                counts[scope]["delegate_entries"]+=delegate
                state=ad.HOLD if ad.HOLD in statuses else ad.DELEGATE if ad.DELEGATE in statuses else ad.DISJOINT
                key={ad.HOLD:"hold_records",ad.DELEGATE:"delegate_records",ad.DISJOINT:"disjoint_records"}[state]
                counts[scope][key]+=1
                why=sorted({reason for verdict,reason in states if verdict==ad.HOLD})
                if why:
                    row_scopes[scope]={"status":"HOLD","reasons":why,"delegate_entries":delegate}
                    for reason in why:
                        reasons[scope][reason]=reasons[scope].get(reason,0)+1
            if row_scopes:
                row={"id":ad.public_id(aid),"id_sha256":ad.sha(aid.encode("utf-8")),
                     "record_sha256":ad.sha(raw),"scopes":row_scopes}
                packed=ad.packed(row)
                row_digest.update(packed+b"\n");hold_rows+=1
                if len(rows)<MAX_ROWS and row_bytes+len(packed)+1<=MAX_ROWS_BYTES:
                    rows.append(row);row_bytes+=len(packed)+1
    need(records>0 and records>withdrawn,"empty active archive")
    for c in counts.values():
        need(c["disjoint_records"]+c["delegate_records"]+c["hold_records"]==records-withdrawn,"coverage accounting")
    return {"records":records,"withdrawn":withdrawn,"counts":counts,"reasons":reasons,
            "hold_rows":{"count":hold_rows,"sha256":row_digest.hexdigest(),"truncated":len(rows)!=hold_rows,"rows":rows}}


def file_digest(fd):
    digest=hashlib.sha256()
    while True:
        block=fd.read(1024*1024)
        if not block:return digest.hexdigest()
        digest.update(block)


def run(repo,commit,archive,expected,lock_hashes,now,*,historical=False):
    need(type(commit) is str and SHA.fullmatch(commit) and commit!="0"*40 and HEX.fullmatch(expected),"identity input")
    need(type(lock_hashes) is dict and topology(lock_hashes) and all(type(v) is str and HEX.fullmatch(v) for v in lock_hashes.values()),"lock hashes")
    if not historical:
        need(subprocess.check_output(["git","--no-replace-objects","-C",str(repo),"rev-parse","HEAD"],timeout=10).decode().strip()==commit,"checkout identity")
    scopes={};pairs={}
    for scope,digest in lock_hashes.items():
        scopes[scope],pairs[scope]=inventory(repo,commit,scope,digest)
    with archive.open("rb") as fd:
        fd.seek(0,2);need(0<fd.tell()<=MAX_ZIP,"archive cap")
        fd.seek(0);need(file_digest(fd)==expected,"archive hash")
        fd.seek(0);obs=evaluate(fd,scopes,now)
        fd.seek(0);need(file_digest(fd)==expected,"archive drift")
    if not historical:
        need(subprocess.check_output(["git","--no-replace-objects","-C",str(repo),"rev-parse","HEAD"],timeout=10).decode().strip()==commit,"checkout drift")
    result={"status":"IDENTITY_COMPLETE" if not obs["hold_rows"]["count"] else "IDENTITY_HOLD",
            "commit":commit,"archive_sha256":expected,"lock_sha256":lock_hashes,"pairs":pairs,
            "historical":historical,**obs,"coverage_verified":False,"security_pass":False,"gate_authority":False}
    need(len(ad.packed(result))<=98304,"receipt cap")
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo",type=Path,required=True);parser.add_argument("--commit",required=True)
    parser.add_argument("--archive",type=Path,required=True);parser.add_argument("--archive-sha256",required=True)
    parser.add_argument("--root-sha256");parser.add_argument("--uploader-sha256");parser.add_argument("--nested-sha256")
    parser.add_argument("--historical",action="store_true")
    a=parser.parse_args();locks={s:getattr(a,s+"_sha256") for s in LOCKS if getattr(a,s+"_sha256") is not None}
    try:
        r=run(a.repo,a.commit,a.archive,a.archive_sha256,locks,dt.datetime.now(dt.timezone.utc),historical=a.historical)
    except (OSError,ValueError,UnicodeError,RuntimeError,RecursionError,zipfile.BadZipFile,subprocess.SubprocessError):
        print("IDENTITY_HOLD (invalid or incomplete input)")
        return 2
    print(ad.packed(r).decode("ascii"))
    return 0 if r["status"]=="IDENTITY_COMPLETE" and not a.historical else 2


if __name__=="__main__":sys.exit(main())
