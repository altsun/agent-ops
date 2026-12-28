"""Synthetic three-axis reporting preview; no provider or scanner authority."""
from itertools import product

def classify(workflow, metrics_ok, advisory, mutant=""):
    observed = {"success":"VERIFIED_SUCCESS","failure":"VERIFIED_FAILURE"}.get(workflow,"UNVERIFIED")
    metrics = "COMPLETE" if metrics_ok is True else "UNVERIFIED"
    security = {"MATCH","VERIFIED_NO_MATCH","UNVERIFIED","SCANNER_ERROR"}
    coverage = advisory[0] if len(advisory)==1 and advisory[0] in security else "UNVERIFIED"
    if mutant=="failure_is_coverage" and observed=="VERIFIED_FAILURE": coverage="VERIFIED_FAILURE"
    if mutant=="green_means_metrics" and observed=="VERIFIED_SUCCESS": metrics="COMPLETE"
    if mutant=="missing_line_clean" and not advisory: coverage="VERIFIED_NO_MATCH"
    if mutant=="duplicate_line_trusted" and advisory: coverage=advisory[0]
    return observed, metrics, coverage, False, False

def check():
    workflows=[("success","VERIFIED_SUCCESS"),("failure","VERIFIED_FAILURE"),("cancelled","UNVERIFIED"),(None,"UNVERIFIED")]
    receipts=[(True,"COMPLETE"),(False,"UNVERIFIED"),(None,"UNVERIFIED")]
    advisory=[((),"UNVERIFIED"),(("UNVERIFIED",),"UNVERIFIED"),(("MATCH",),"MATCH"),(("VERIFIED_NO_MATCH",),"VERIFIED_NO_MATCH"),(("SCANNER_ERROR",),"SCANNER_ERROR"),(("bogus",),"UNVERIFIED"),(("MATCH","MATCH"),"UNVERIFIED"),(("MATCH","UNVERIFIED"),"UNVERIFIED")]
    mutants=["failure_is_coverage","green_means_metrics","missing_line_clean","duplicate_line_trusted"]
    killed=set(); fp=fn=wrong=worlds=0
    for (w,ew),(m,em),(a,ea) in product(workflows,receipts,advisory):
        want=(ew,em,ea,False,False); got=classify(w,m,a); worlds+=1
        if got!=want:
            if any(x=="UNVERIFIED" and y!="UNVERIFIED" for x,y in zip(want,got)): fp+=1
            elif any(x!="UNVERIFIED" and y=="UNVERIFIED" for x,y in zip(want,got)): fn+=1
            else: wrong+=1
        for mutation in mutants:
            if classify(w,m,a,mutation)!=want:killed.add(mutation)
    literal=[("failure",False,("UNVERIFIED",),("VERIFIED_FAILURE","UNVERIFIED","UNVERIFIED",False,False)),
             ("success",False,(),("VERIFIED_SUCCESS","UNVERIFIED","UNVERIFIED",False,False)),
             ("failure",True,("SCANNER_ERROR",),("VERIFIED_FAILURE","COMPLETE","SCANNER_ERROR",False,False)),
             ("success",True,("VERIFIED_NO_MATCH",),("VERIFIED_SUCCESS","COMPLETE","VERIFIED_NO_MATCH",False,False))]
    for w,m,a,want in literal:
        if classify(w,m,a)!=want:raise AssertionError((w,m,a,want))
    if fp or fn or wrong or len(killed)!=len(mutants):raise AssertionError((fp,fn,wrong,killed))
    print(f"PASS {worlds} worlds, 4 literal witnesses, FP={fp} FN={fn} wrong={wrong}, {len(killed)}/{len(mutants)} mutants")

if __name__=="__main__":
    check()
