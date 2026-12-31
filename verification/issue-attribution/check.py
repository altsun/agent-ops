"""Independent bounded issue attribution oracle; no GitHub requests or writes."""
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import types

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("policy.py")
PR = ROOT / "verification/pr-attribution/policy.py"
TARGET = ("issue", "fictional-owner/example", 17)
OTHER = ("issue", "fictional-owner/example", 18)
UNRELATED = ["bug", "help wanted", "priority:high"]
CREATOR = [("primary-creator", {"agent": (" Mana ", True), "model": ("Model.X", True),
                                "harness": ("ChatGPT-Dot", True)}),
           ("reviewer", {"agent": ("Reviewer", True), "model": ("wrong", True)})]
UNKNOWN = [("reviewer", {"agent": ("Reviewer", True), "model": ("wrong", True)})]
E = frozenset(("agent-authored", "agent:mana", "model:model.x", "harness:chatgpt-dot"))
U = frozenset(("agent-authored", "model:unknown", "harness:unknown"))


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def subsets(values):
    seq = sorted(values)
    for bits in itertools.product((False, True), repeat=len(seq)):
        yield frozenset(x for x, bit in zip(seq, bits) if bit)


def verify(pr, adapter):
    worlds = fp = fn = 0
    counts = {}
    for observations, expected in ((CREATOR, E), (UNKNOWN, U),
                                    (CREATOR + CREATOR[:1], U)):
        for present, definitions, complete, may_apply, identity in itertools.product(
                subsets(expected), subsets(expected), (False, True), (False, True), (False, True)):
            missing = expected - present
            if not identity:
                want = ("HOLD", "target-unverified", ())
            elif not complete:
                want = ("HOLD", "snapshot-incomplete", ())
            elif not missing:
                want = ("PASS", "present", ())
            elif not may_apply:
                want = ("HOLD", "write-unavailable", ())
            elif not missing <= definitions:
                want = ("HOLD", "definition-unavailable", ())
            else:
                want = ("APPLY", "missing-only", tuple(sorted(missing)))
            labels = UNRELATED + sorted(present)
            original = labels[:]
            got = adapter(pr, "new-agent-issue", observations, labels, definitions, complete,
                          may_apply, TARGET, TARGET if identity else OTHER)
            worlds += 1
            fp += int(got[0] in ("PASS","APPLY") and want[0]=="HOLD")
            fn += int(got[0]=="HOLD" and want[0] in ("PASS","APPLY"))
            need(got == want and labels == original, "literal presence/attachment oracle")
            counts[got[0]] = counts.get(got[0], 0) + 1
            # Parity is a separate regression, not the independent oracle.
            if identity:
                need(got == pr.assess("new-agent-pr", observations, labels, definitions,
                                      complete, may_apply), "PR parity")
    controls = 0
    for scope in ("human","dependabot","external-contributor","historical-agent","unknown","new-agent-pr"):
        want = ("EXEMPT","outside-scope",()) if scope in (
            "human","dependabot","external-contributor","historical-agent") else ("HOLD","scope-unknown",())
        got = adapter(pr,scope,CREATOR,UNRELATED, E, True, True,TARGET,TARGET)
        need(got==want,"literal scope")
        controls += 1
    for malformed in (None, ("pr",TARGET[1],17), ("issue",TARGET[1],True),
                      ("issue",TARGET[1],17.0), ("issue",TARGET[1],0),
                      ("issue","other-owner/example",17), ("issue",TARGET[1],18),
                      ("issue","",17), ("issue",TARGET[1],17,1)):
        need(adapter(pr,"new-agent-issue",CREATOR,UNRELATED,E,True,True,TARGET,malformed)
             ==("HOLD","target-unverified",()),"wrong or malformed issue identity")
        controls += 1
    for malformed in (("pr",TARGET[1],17),("issue",TARGET[1],True),("issue",TARGET[1],17.0)):
        need(adapter(pr,"new-agent-issue",CREATOR,UNRELATED,E,True,True,malformed,malformed)
             ==("HOLD","target-unverified",()),"mutually invalid target identity")
        controls += 1
    for label in ("Agent-authored","agent:other","MODEL:unknown","harness","model:bad/model",
                  "agent-authored:other"," agent:mana "):
        need(adapter(pr,"new-agent-issue",CREATOR,UNRELATED+[label],E,True,True,TARGET,TARGET)
             ==("HOLD","reserved-conflict",()),"reserved conflict")
        controls += 1
    need(adapter(pr,"new-agent-issue",CREATOR,UNRELATED+["agent-authored"]*2,E,True,True,TARGET,TARGET)
         ==("HOLD","reserved-conflict",()),"duplicate conflict")
    controls += 1
    # Independent before/after readback fixtures; incomplete partial writes
    # never become presence. No invocation of any actual GitHub label action.
    apply=adapter(pr,"new-agent-issue",CREATOR,UNRELATED,E,True,True,TARGET,TARGET)
    need(apply==("APPLY","missing-only",tuple(sorted(E))),"initial missing only")
    for complete, present, target, want in (
        (False,E,TARGET,"HOLD"),(True,E-{"model:model.x"},TARGET,"HOLD"),
        (True,E,OTHER,"HOLD"),(True,E,TARGET,"PASS")):
        got=adapter(pr,"new-agent-issue",CREATOR,UNRELATED+sorted(present),[],complete,False,TARGET,target)
        need(got[0]==want,"actual readback decision")
        controls+=1
    need(worlds==3072 and fp==fn==0 and all(counts.get(k,0)>0 for k in ("PASS","APPLY","HOLD")),
         "bounded nonvacuity")
    return worlds,fp,fn,counts,controls


def verify_completion(pr, readback):
    # Independent explicit before/after model: all old unrelated labels must
    # survive; additions do not negate completion. Exact identity, complete
    # snapshots and expected final reserved set are independent requirements.
    extra=("bug","help wanted","priority:high")
    worlds=fp=fn=passed=0
    for old,new,bc,ac,bi,ai,complete_labels in itertools.product(
            subsets(extra),subsets(extra),(False,True),(False,True),(False,True),(False,True),(False,True)):
        before=["agent-authored",*sorted(old)]
        after=[*sorted(E if complete_labels else E-{"model:model.x"}),*sorted(new)]
        want=("PASS","preserved-and-present") if bc and ac and bi and ai and complete_labels and old<=new else (
            ("HOLD","before-unverified") if not bc or not bi else
            ("HOLD","after-unverified") if not ac or not ai or not complete_labels else
            ("HOLD","unrelated-label-loss"))
        got=readback(pr,"new-agent-issue",CREATOR,TARGET,TARGET if bi else OTHER,before,bc,
                     TARGET if ai else OTHER,after,ac)
        worlds+=1
        fp+=int(got[0]=="PASS" and want[0]=="HOLD")
        fn+=int(got[0]=="HOLD" and want[0]=="PASS")
        passed+=int(got[0]=="PASS")
        need(got==want,"literal before/after completion oracle")
    need((worlds,fp,fn,passed)==(2048,0,0,27),"completion nonvacuity")
    controls=0
    cases=(
        (UNRELATED,sorted(E),"new-agent-issue","unrelated-label-loss"),
        (UNRELATED,sorted(E)+UNRELATED+["new-task"],"new-agent-issue","preserved-and-present"),
        (["model:wrong"]+UNRELATED,sorted(E)+UNRELATED,"new-agent-issue","before-unverified"),
        (UNRELATED,sorted(E)+UNRELATED+["harness:wrong"],"new-agent-issue","after-unverified"),
        (UNRELATED,sorted(E)+UNRELATED,"unknown","before-unverified"),
        (UNRELATED,sorted(E)+UNRELATED+["bug"],"new-agent-issue","snapshot-malformed"),
        (None,sorted(E)+UNRELATED,"new-agent-issue","snapshot-malformed"),
        (UNRELATED,None,"new-agent-issue","snapshot-malformed"),
        (UNRELATED+[1],sorted(E)+UNRELATED,"new-agent-issue","snapshot-malformed"),
    )
    for before,after,scope,reason in cases:
        got=readback(pr,scope,CREATOR,TARGET,TARGET,before,True,TARGET,after,True)
        need(got==("PASS" if reason=="preserved-and-present" else "HOLD",reason),"literal completion control")
        controls+=1
    return worlds,fp,fn,passed,controls


def main():
    pr=load("pr_attribution",PR)
    module=load("issue_attribution",SOURCE)
    worlds,fp,fn,counts,controls=verify(pr,module.assess_issue)
    completion=verify_completion(pr,module.verify_readback)
    raw=SOURCE.read_text(encoding="utf-8")
    mutants=(
        ('and expected_target == observed_target','and True'),
        ('target[0] == "issue"','target[0] in ("issue","pr")'),
        ('type(target[2]) is int','isinstance(target[2], (int,float))'),
        ('if scope == "new-agent-issue":','if scope in ("new-agent-issue","new-agent-pr"):'),
        ('mapped = scope','mapped = "new-agent-pr"'),
        ('complete_snapshot, may_apply)\n','True, may_apply)\n'),
        ('complete_snapshot, may_apply)\n','complete_snapshot, True)\n'),
        ('mapped, observations, labels, definitions','mapped, observations, [], definitions'),
    )
    killed=0
    for old,new in mutants:
        need(raw.count(old)==1,"unique mutation anchor")
        obj=types.ModuleType("issue_mutant")
        exec(compile(raw.replace(old,new),"<issue mutant>","exec"),obj.__dict__)
        try:verify(pr,obj.assess_issue)
        except RuntimeError:killed+=1
        else:raise RuntimeError("surviving issue mutant: "+old)
    completion_mutants=(
        ("if not unrelated <= set(after_labels):","if False:"),
        ('if before[:2] not in (("PASS", "present"), ("HOLD", "write-unavailable")):',"if False:"),
        ('if after[:2] != ("PASS", "present"):',"if False:"),
        ("if not valid_snapshot(before_labels) or not valid_snapshot(after_labels):","if False:"),
    )
    completion_killed=0
    for old,new in completion_mutants:
        need(raw.count(old)==1,"unique completion mutation anchor")
        obj=types.ModuleType("completion_mutant")
        exec(compile(raw.replace(old,new),"<completion mutant>","exec"),obj.__dict__)
        try:verify_completion(pr,obj.verify_readback)
        except RuntimeError:completion_killed+=1
        else:raise RuntimeError("surviving completion mutant "+old)
    rule=(ROOT/"catalog/rules/core/git.md").read_text(encoding="utf-8")
    section=rule.split("## Agent-created issue attribution\n",1)[1].split("## Post-merge cleanup",1)[0]
    for anchor in ("agent-authored","model:unknown","harness:unknown","exact issue","HOLD",
                   "missing-only attachment","re-read","do not","verification/issue-attribution","every unrelated label","HOLD for any lost prior label"):
        need(anchor.lower() in section.lower(),"missing issue policy anchor")
    skill=(ROOT/"catalog/skills/github-pr-workflow/SKILL.md").read_text(encoding="utf-8")
    need("For a newly agent-created issue" in skill and "adopted core Git issue attribution rule" in skill
         and "opening agent-created issues" in skill and "create an issue" in skill,
         "skill routing anchor")
    print(json.dumps({"worlds":worlds,"FP":fp,"FN":fn,"counts":counts,"controls":controls,
                      "mutants_killed":killed,"completion_worlds":completion[0],"completion_FP":completion[1],
                      "completion_FN":completion[2],"completion_passed":completion[3],"completion_controls":completion[4],
                      "completion_mutants_killed":completion_killed,"survivors":0,"live_issues":0,"live_label_writes":0,
                      "policy_section_sha256":hashlib.sha256(section.encode()).hexdigest()},sort_keys=True))


if __name__=="__main__":
    main()
