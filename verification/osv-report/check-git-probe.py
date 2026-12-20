"""Run only in a synthetic sandbox. No external repository inputs."""
import itertools, os, subprocess, tempfile, runpy, sys
from pathlib import Path
from collections import Counter
from hashlib import sha256
from git_probe import classify, REPO, PIN, shadow

if not __debug__:
    sys.exit("Assertions required")
base = runpy.run_path(str(Path(__file__).with_name("check-pypi-coverage.py")))
cov = base["coverage"]
digest = lambda x: sha256(x).hexdigest()


def model():
    # All topologically numbered DAGs on four nodes, Floyd-Warshall oracle.
    nodes = range(4)
    ids = ["%040x" % (i+1) for i in nodes]
    count = Counter()
    for bits in itertools.product((0,1), repeat=6):
        edges = [e for e,b in zip(itertools.combinations(nodes,2),bits) if b]
        graph = {ids[j]: ([ids[i] for i,k in edges if k==j], bytes([j])) for j in nodes}
        reach = [[i==j or (i,j) in edges for j in nodes] for i in nodes]
        for k,i,j in itertools.product(nodes, repeat=3):
            reach[i][j] |= reach[i][k] and reach[k][j]
        for i,f,c in itertools.product(nodes,repeat=3):
            expected = None
            if i!=f and reach[i][f]:
                expected = reach[i][c] and not reach[f][c]
            a,b,d = evidence(ids[c],bytes([c]))
            actual = classify(span(ids[i],ids[f]),a,b,d,graph)
            assert actual is expected
            count[actual] += 1
    assert len(count)==3
    print("DAG model",sum(count.values()),count)
    for g,o,h in itertools.product((True,False,None),(False,True),(False,True)):
        hit,gap = shadow(g,o,h)
        assert (not h or hit) and (g is not True or hit)
        assert hit == any([h,g is True])
        assert (not gap) == (g in (True,False) and not o)
    print("Shadow product 12/12")
    # Symmetry reduction: one unresolved entry per Git advisory is forced
    # by equality. Enumerate all placements of opaque versions on those entries.
    states = [s for s in itertools.product((0,1),repeat=10) if sum(s)==2]
    assert len(states)==45 and all(s.count(0)==8 for s in states)
    print("Overlap assignments 45/45")


def span(i,f):
    return dict(type="GIT",repo=REPO,events=[dict(introduced=i),dict(fixed=f)])


def evidence(c,source):
    inv = {n:digest(n.encode()+bytes([0])+source) for n in ("wheel","sdist")}
    return inv,{n:(*PIN,h) for n,h in inv.items()},{n:(REPO,c,h) for n,h in inv.items()}


def integration(tmp):
    def git(*args,data=b""):
        env = dict(PATH=os.environ["PATH"],HOME=tmp,GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="Fixture",GIT_COMMITTER_NAME="Fixture",
                   GIT_AUTHOR_EMAIL="test@example.invalid",GIT_COMMITTER_EMAIL="test@example.invalid",
                   GIT_AUTHOR_DATE="@1700000000 +0000",GIT_COMMITTER_DATE="@1700000000 +0000")
        return subprocess.check_output(["git",*args],input=data,cwd=tmp,env=env).decode().strip()
    git("init","-q","--object-format=sha1")
    ids=[]
    graph={}
    for n,parents in enumerate([[],[0],[1],[1],[2,3]]):
        src = ("source-%d"%n).encode()
        blob = git("hash-object","-w","--stdin",data=src)
        tree = git("mktree",data=f"100644 blob {blob}\tfile\n".encode())
        args = [v for p in parents for v in ("-p",ids[p])]
        node = git("commit-tree",tree,*args,"-m","synthetic")
        ids.append(node)
        graph[node]=(git("show","-s","--format=%P",node).split(),git("show",node+":file").encode())
    root,i,f,branch,merge=ids
    s=span(i,f)
    for n,expected in enumerate([False,True,False,True,False]):
        assert classify(s,*evidence(ids[n],("source-%d"%n).encode()),graph) is expected
    a,b,d=evidence(branch,b"source-3")
    for bad in [span(i[:7],f),span(f,i),span(i,branch[:8]),dict(s,repo="fork"),
                dict(s,events=[{"introduced":i},{"limit":f}]),span("0",f)]:
        assert classify(bad,a,b,d,graph) is None
    assert classify(s,a,b,d,{k:v for k,v in graph.items() if k!=root}) is None
    assert classify(s,a,b,{},graph) is None
    assert classify(s,a,dict(b,wheel=(*PIN,"bad")),d,graph) is None
    assert classify(s,a,dict(b,wheel=("PyPI","demo","1.2.0",a["wheel"])),d,graph) is None
    assert classify(s,a,b,dict(d,wheel=(REPO,f,a["wheel"])),graph) is None
    assert classify(s,*evidence(f,b"wrong-source"),graph) is None
    assert classify(s,a,b,dict(d,wheel=("fork",branch,a["wheel"])),graph) is None
    twin=dict(graph)
    twin[f]=([i],b"source-3")
    assert classify(s,a,b,dict(d,wheel=(REPO,f,a["wheel"])),twin) is None
    print("Git boundary/branch/merge 5 positive, 14 negative controls")
    rows=[base["advice"]("SYN-%d"%n,"demo",exact=["opaque!"] if n<2 else []) for n in range(10)]
    for row in rows:
        row["affected"][0]["ranges"]=[s]
    db=Path(tmp)/"fixture.zip"
    db.write_bytes(base["zip_bytes"](rows))
    try:
        cov.compare_archive(db,{("demo","1.2")},base["Version"])
    except ValueError as e:
        assert str(e)=="no active PyPI advisory with usable packages"
    else:
        raise AssertionError("Git-only archive accepted")
    print("Git-only archive rejected for missing usable selector")
    rows[-1]["affected"][0]["versions"]=["0.9"]
    db.write_bytes(base["zip_bytes"](rows))
    gaps=Counter()
    hits,stats=cov.compare_archive(db,{("demo","1.2")},base["Version"],gap_counts=gaps)
    assert not hits and stats[-1]==10 and "range_git=10" in cov.diagnostic_line(gaps)
    assert "explicit_version_format=2" in cov.diagnostic_line(gaps)
    print("Actual compare_archive",stats,cov.diagnostic_line(gaps))
    for c,src,expected in [(f,b"source-2",(0,2)),(branch,b"source-3",(10,2)),(branch,b"wrong",(0,10))]:
        results=[]
        for row in rows:
            entry=row["affected"][0]
            matched,other=cov.applicability(dict(entry,ranges=[]),{"1.2":base["Version"]("1.2")},base["Version"]) if entry["versions"] else (set(),False)
            results.append(shadow(classify(entry["ranges"][0],*evidence(c,src),graph),other,bool(matched)))
        assert tuple(map(sum,zip(*results)))==expected
        print("Synthetic shadow hits, unresolved",expected)
    print("Research only. Original coverage INCOMPLETE")

model()
with tempfile.TemporaryDirectory() as tmp:
    integration(tmp)
