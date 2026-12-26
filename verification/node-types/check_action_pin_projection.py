"""Independent parsed-YAML oracle for the reviewed five floating-pin replacements."""
import collections
import copy
import pathlib
import subprocess
import yaml

ROOT=pathlib.Path(__file__).resolve().parents[2]
BASE="db1bcba1cf0794a03d5490b7b473c0b172ee2550"
WORKFLOW=".github/workflows/ci.yml"
REPLACEMENTS={
 "actions/checkout@v7":"actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
 "astral-sh/setup-uv@v7":"astral-sh/setup-uv@37802adc94f370d6bfd71619e3f0bf239e1f3b78",
}
def require(q,m):
    if not q:raise RuntimeError(m)
class UniqueLoader(yaml.BaseLoader):
    pass
def unique_mapping(loader,node):
    result={}
    for kn,vn in node.value:
        k=loader.construct_object(kn)
        require(k not in result,"duplicate YAML key")
        result[k]=loader.construct_object(vn)
    return result
UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,unique_mapping)
def parse(s):return yaml.load(s,Loader=UniqueLoader)
def project(base):
    obj=copy.deepcopy(base)
    counts=collections.Counter()
    for job in obj["jobs"].values():
        for step in job.get("steps",[]):
            ref=step.get("uses")
            if ref in REPLACEMENTS:
                counts[ref]+=1
                step["uses"]=REPLACEMENTS[ref]
    require(counts=={"actions/checkout@v7":3,"astral-sh/setup-uv@v7":2},
            "unexpected initial scope")
    return obj
before=parse(subprocess.check_output(["git","-C",str(ROOT),"show",BASE+":"+WORKFLOW],text=True))
after=parse((ROOT/WORKFLOW).read_text())
expected=project(before)
require(expected==after,"workflow differs beyond reviewed action identities")
# Independent controls mutate parsed structures, not raw line matching.
negative=copy.deepcopy(after)
for job in negative["jobs"].values():
    for step in job.get("steps",[]):
        if step.get("uses")==REPLACEMENTS["actions/checkout@v7"]:
            step["uses"]="actions/checkout@v7"
            break
    else:continue
    break
require(negative!=expected,"floating pin control")
negative=copy.deepcopy(after)
job=next(iter(negative["jobs"].values()))
job["continue-on-error"]="true"
require(negative!=expected,"unrelated gate weakening control")
negative=copy.deepcopy(after)
job=next(j for j in negative["jobs"].values() if j.get("steps"))
job["steps"].append({"run":"echo unrelated"})
require(negative!=expected,"extra step control")
print("YAML projection exact: 5 uses substitutions, 3/3 independent controls; PyYAML",yaml.__version__)
