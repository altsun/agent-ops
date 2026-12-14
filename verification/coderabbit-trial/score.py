#!/usr/bin/env python3
"""Offline adjudication aggregator. No API calls or repo execution."""
import argparse
import collections
import json
import re
from pathlib import Path

ALLOWLIST = {'altsun/cv-studio','altsun/agent-ops','altsun/relationships','altsun/phi-calculator','altsun/Chung-khoan','altsun/documents','altsun/healthtracker','altsun/healthtracker-front-end','altsun/manga-reader','altsun/vibe-cards'}
VERDICTS = {'valid','risk','conditional','false','unjudged'}
SEVERITIES = {'critical','major','minor','trivial','P0','P1','P2','P3'}
STATES = {'complete','missing','failed','truncated'}
WEIGHTS = {'critical':4,'major':3,'minor':2,'trivial':1,'P0':4,'P1':3,'P2':2,'P3':1}
SHA = re.compile(r'[0-9a-f]{40}\Z')

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def exact(value, keys):
    require(isinstance(value,dict) and set(value)==set(keys), 'invalid object fields')

def sha(value):
    return isinstance(value,str) and SHA.fullmatch(value) is not None

def receipt(rec, reviewer, prefix):
    keys={'status','head','source','findings'}
    if reviewer=='coderabbit':
        keys |= {'plan','reviewed_at','included_limit','remaining'}
    else:
        keys.add('reported_prefix')
    exact(rec,keys)
    require(rec['status'] in STATES, 'invalid receipt status')
    require(rec['head'] is None or sha(rec['head']), 'invalid receipt SHA')
    if rec['status']!='complete':
        require(rec['findings'] is None, 'incomplete review cannot claim findings')
        return
    require(sha(rec['head']) and isinstance(rec['findings'],list), 'missing complete receipt evidence')
    require(isinstance(rec['source'],str) and rec['source'].startswith(prefix+'#'), 'invalid receipt URL')
    if reviewer=='coderabbit':
        require(rec['plan']=='Advanced', 'not an Advanced receipt')
        require(isinstance(rec['reviewed_at'],str) and bool(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ',rec['reviewed_at'])), 'missing receipt timestamp')
        cap,rem=rec['included_limit'],rec['remaining']
        require(type(cap) is int and type(rem) is int and 0<=rem<cap<=1000, 'invalid quota evidence')
    else:
        p=rec['reported_prefix']
        require(isinstance(p,str) and 7<=len(p)<=40 and rec['head'].startswith(p), 'receipt prefix mismatch')
    seen=set()
    for f in rec['findings']:
        exact(f,{'key','title','severity','verdict','kind','source','code','evidence'})
        require(isinstance(f['key'],str) and bool(re.fullmatch(r'[a-z0-9-]+',f['key'])), 'invalid finding identity')
        require(f['verdict'] in VERDICTS and f['severity'] in SEVERITIES, 'invalid finding grade')
        require(f['kind'] in {'inline','architecture'}, 'invalid finding kind')
        require(isinstance(f['source'],str) and f['source'].startswith(prefix+'#'), 'wrong PR evidence')
        require(isinstance(f['code'],str) and f['code'].startswith(prefix.split('/pull/')[0]+'/blob/'+rec['head']+'/'), 'code evidence not at receipt HEAD')
        require(isinstance(f['title'],str) and bool(f['title'].strip()) and isinstance(f['evidence'],str) and bool(f['evidence'].strip()), 'missing adjudication evidence')
        ident=(f['source'],f['key'],f['title'])
        require(ident not in seen,'repeated identical observation')
        seen.add(ident)

def unique_valid(findings):
    out={}
    for f in findings:
        if f['verdict']=='valid':
            out[f['key']]=max(out.get(f['key'],0),WEIGHTS[f['severity']])
    return out

def score(ledger):
    exact(ledger,{'version','snapshot_date','synthetic','method','cases','unpaired_findings'})
    require(type(ledger['version']) is int and ledger['version']==1,'wrong schema version')
    require(type(ledger['synthetic']) is bool,'missing synthetic flag')
    require(isinstance(ledger['cases'],list) and isinstance(ledger['unpaired_findings'],list), 'invalid ledger')
    prs=set(); seen=set(); excluded=collections.Counter(); paired_prs=set(); pairs=[]
    agg={r:collections.Counter() for r in ('coderabbit','codex')}
    quotas=[]; matched_roots=set(); root_sets={r:set() for r in agg}; review_counts=collections.Counter()
    for row in ledger['cases']:
        exact(row,{'repo','pr','head','scope_comparison','coderabbit','codex'})
        repo,pr,head=row['repo'],row['pr'],row['head']
        require(repo in ALLOWLIST and type(pr) is int and pr>0 and sha(head), 'invalid or non-allowlisted case')
        require(row['scope_comparison'] in {'unknown','incremental','verified_same'},'invalid scope status')
        k=(repo,pr,head); prs.add(k[:2]); require(len(prs)<=10,'maximum 10 PRs')
        require(k not in seen,'duplicate PR/HEAD'); seen.add(k)
        prefix=f'https://github.com/{repo}/pull/{pr}'
        for r in agg: receipt(row[r],r,prefix)
        if any(row[r]['status']!='complete' for r in agg):
            excluded['incomplete_receipt']+=1; continue
        if any(row[r]['head']!=head for r in agg):
            excluded['head_mismatch']+=1; continue
        paired_prs.add(k[:2])
        sets={r:unique_valid(row[r]['findings']) for r in agg}
        both=sets['coderabbit'].keys() & sets['codex'].keys()
        for fkey in both: matched_roots.add((*k[:2],fkey))
        entry={'repo':repo,'pr':pr,'head':head,'scope_comparison':row['scope_comparison'],'shared_valid':len(both)}
        for r,other in [('coderabbit','codex'),('codex','coderabbit')]:
            fs=row[r]['findings']; s=sets[r]; a=agg[r]
            a['observations']+=len(fs)
            a.update(f['verdict'] for f in fs)
            for f in fs: a['severity:'+f['severity']]+=1; a['kind:'+f['kind']]+=1
            a['valid_root_occurrences']+=len(s)
            a['within_review_duplicate_valid']+=sum(f['verdict']=='valid' for f in fs)-len(s)
            a['severity_weighted_valid_occurrences']+=sum(s.values())
            for fkey in s: root_sets[r].add((*k[:2],fkey))
            entry[r]={'observations':len(fs),'valid_roots':len(s),'exclusive_valid_at_head':len(s.keys()-sets[other].keys())}
            review_counts[r]+=1
        pairs.append(entry)
        q=row['coderabbit']; quotas.append({'repo':repo,'pr':pr,'head':head,'at':q['reviewed_at'],'limit':q['included_limit'],'remaining':q['remaining'],'source':q['source']})
    for u in ledger['unpaired_findings']:
        exact(u,{'repo','pr','reviewer','head_prefix','source','severity','title','evidence'})
        require(u['repo'] in ALLOWLIST and type(u['pr']) is int and u['pr']>0 and u['reviewer'] in agg and u['severity'] in SEVERITIES,'invalid unpaired finding')
        require(isinstance(u['head_prefix'],str) and bool(re.fullmatch(r'[0-9a-f]{7,40}',u['head_prefix'])),'invalid unpaired prefix')
        require(isinstance(u['source'],str) and u['source'].startswith(f"https://github.com/{u['repo']}/pull/{u['pr']}#"),'invalid unpaired source')
        prs.add((u['repo'],u['pr'])); require(len(prs)<=10,'maximum 10 PRs including unpaired')
    # Across all HEADs of a PR, an identical manually assigned root is counted once.
    # Disagreements are not converted to false positives; root matching is human adjudication.
    totals={}
    for r,other in [('coderabbit','codex'),('codex','coderabbit')]:
        a=agg[r]; total={x:a[x] for x in ('observations','valid','risk','conditional','false','unjudged','within_review_duplicate_valid','severity_weighted_valid_occurrences')}
        total.update({k:v for k,v in sorted(a.items()) if k.startswith(('severity:','kind:'))})
        total['valid_unique_pr_roots']=len(root_sets[r])
        total['exclusive_valid_pr_roots']=len(root_sets[r]-root_sets[other])
        total['conditional_unique_pr_roots']=len({(row['repo'],row['pr'],f['key']) for row in ledger['cases'] if (row['repo'],row['pr'],row['head']) in {(p['repo'],p['pr'],p['head']) for p in pairs} for f in row[r]['findings'] if f['verdict']=='conditional'})
        total['valid_exclusive_prs']=len({x[:2] for x in root_sets[r]-root_sets[other]})
        denom=a['valid']+a['false']; total['adjudicated_defect_precision']=round(a['valid']/denom,6) if denom else None
        total['adjudicated_defect_denominator']=denom
        total['valid_per_published_review']=round(a['valid']/review_counts[r],6) if review_counts[r] else None
        totals[r]=total
    return {'synthetic':ledger['synthetic'],'distinct_prs':len(prs),'paired_prs':len(paired_prs),'paired_heads':len(pairs),'excluded':dict(excluded),'scope_verified_heads':sum(p['scope_comparison']=='verified_same' for p in pairs),'shared_valid_same_head_roots':len(matched_roots),'shared_valid_pr_roots_any_head':len(root_sets['coderabbit'] & root_sets['codex']),'reviewers':totals,'unpaired_findings':ledger['unpaired_findings'],'pairs':pairs,'quota_observations':sorted(quotas,key=lambda q:q['at']),'decision':'manual_only; no paid recommendation from this non-blind sample','limitations':['Same HEAD does not establish identical file coverage.','Adjudication is curated; no ground-truth recall or absolute model superiority.','No assumption about quota remaining now; no plan/billing change.','Maintainer-reported tests were not rerun.']}

def aggregate(result):
    """Return a public-safe allowlisted summary, not the underlying ledger."""
    keys = (
        'synthetic', 'distinct_prs', 'paired_prs', 'paired_heads', 'excluded',
        'scope_verified_heads', 'shared_valid_same_head_roots',
        'shared_valid_pr_roots_any_head', 'reviewers', 'decision', 'limitations',
    )
    summary = {key: result[key] for key in keys}
    summary['unpaired_finding_count'] = len(result['unpaired_findings'])
    summary['quota_receipt_count'] = len(result['quota_observations'])
    summary['observed_included_hourly_limits'] = sorted({
        row['limit'] for row in result['quota_observations']
    })
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger', type=Path)
    args = parser.parse_args()
    try:
        result = score(json.loads(args.ledger.read_text(encoding='utf-8')))
        print(json.dumps(aggregate(result), indent=2, ensure_ascii=True))
    except (ValueError, TypeError, KeyError, OSError):
        # Do not print paths, arbitrary input text, or receipt evidence.
        parser.exit(2, 'INVALID: cannot score ledger\n')


if __name__ == '__main__':
    main()
