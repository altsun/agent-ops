#!/usr/bin/env python3
"""Bounded formal verification for non-blocking findings merge eligibility."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import types
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GATE = ROOT / 'verification' / 'merge-gate'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(GATE))

from oracle import expected as oracle_expected  # noqa: E402

REPO = 'altsun/example'
HEAD = 'a' * 40
BASE = 'b' * 40
FILE_HASH = 'c' * 64
SEVERITIES = ('P0', 'P1', 'P2', 'P3')
COVERAGES = (
    'none', 'issue', 'pr', 'pr_merged', 'shared_issue', 'shared_partial',
    'unrelated', 'wrong_source', 'missing_label', 'missing_acceptance',
    'issue_closed', 'pr_closed', 'evidence_absent', 'marker_absent',
    'untrusted_author', 'lower_severity',
)
VALID_COVERAGE = {'issue', 'pr', 'pr_merged', 'shared_issue'}

FINDINGS_SRC = (GATE / 'findings.py').read_text(encoding='utf-8')
DECISION_SRC = (GATE / 'decision.py').read_text(encoding='utf-8')
POLICY_SRC = (ROOT / 'merge-gate' / 'policy.v1.json').read_text(encoding='utf-8')


def policy_variants() -> list[tuple[str, dict[str, Any]]]:
    default = json.loads(POLICY_SRC)
    alternate = copy.deepcopy(default)
    alternate['findings_policy']['blocking_severities'] = ['P0', 'P1']
    return [('default', default), ('alt_p2_nonblocking', alternate)]


def make_profile() -> dict[str, Any]:
    return {
        'schema_version': 1,
        'repository': REPO,
        'base_branch': 'main',
        'enforcement_mode': 'WORKFLOW_READY',
        'gate_check_name': 'agent-ops / quality-gate',
        'required_workflows': [{
            'id': 'example-ci', 'workflow_id': 123, 'name': 'CI',
            'path': '.github/workflows/ci.yml', 'file_sha256': FILE_HASH,
            'required_jobs': ['test'],
        }],
        'required_review': {
            'enabled': True,
            'allowed_associations': ['OWNER'],
            'allow_same_account_reviewer': True,
            'findings_policy': {'enabled': True},
        },
        'advisory_workflows': [],
        'local_profile': {'path': '.github/merge-gate/profile.v1.json', 'required': True},
    }


def make_context(**changes: Any) -> dict[str, Any]:
    value = {
        'repository': REPO, 'pr': 7, 'head_sha': HEAD, 'base_sha': BASE,
        'event': 'pull_request', 'draft': False, 'author_login': 'author',
    }
    value.update(changes)
    return value


def workflow_evidence() -> dict[str, Any]:
    job = {
        'id': 101, 'name': 'test', 'status': 'completed', 'conclusion': 'success',
        'head_sha': HEAD, 'run_id': 10, 'run_attempt': 1,
    }
    run = {
        'id': 10, 'run_attempt': 1, 'run_number': 10,
        'created_at': '2027-01-01T00:00:00Z', 'head_sha': HEAD,
        'event': 'pull_request', 'status': 'completed', 'conclusion': 'success',
        'repository': REPO, 'pull_request_number': 7, 'jobs': [job],
    }
    return {'workflow_id': 123, 'path': '.github/workflows/ci.yml',
            'file_sha256': FILE_HASH, 'runs': [run]}


def marker_payload(finding_ids: list[str], severity: str, *, source_pr: int = 7,
                   include_acceptance: bool = True) -> dict[str, Any]:
    payload: dict[str, Any] = {
        'schema_version': 1, 'source_repository': REPO, 'source_pr': source_pr,
        'findings': finding_ids, 'severity': severity,
        'description': 'Synthetic follow-up for the covered findings.',
        'source_review': 'PR #7 synthetic review',
    }
    if include_acceptance:
        payload['acceptance_criteria'] = 'Add the missing regression control and tests.'
    return payload


def marker_body(payload: dict[str, Any]) -> str:
    return ('Follow-up issue.\n<!-- agent-ops-followup:v1:begin -->\n'
            + json.dumps(payload, sort_keys=True)
            + '\n<!-- agent-ops-followup:v1:end -->\n')


def object_evidence(number: int, kind: str, *, covers: list[str], severity: str,
                    state: str = 'open', state_reason: str | None = None,
                    merged: bool = False, labels: list[str] | None = None,
                    author: str = 'OWNER', body: str | None = None,
                    source_pr: int = 7, severity_override: str | None = None,
                    include_acceptance: bool = True) -> dict[str, Any]:
    if body is None:
        payload = marker_payload(covers, severity_override or severity,
                                 source_pr=source_pr,
                                 include_acceptance=include_acceptance)
        body = marker_body(payload)
    return {
        'repository': REPO, 'number': number, 'kind': kind, 'state': state,
        'state_reason': state_reason, 'merged': merged,
        'labels': ['non-blocking-finding'] if labels is None and kind == 'issue' else (labels or []),
        'title': 'Synthetic follow-up', 'body': body, 'author_association': author,
        'url': f'https://github.com/{REPO}/issues/{number}',
    }


def build_case(specs: list[dict[str, Any]], policy: dict[str, Any], *,
               findings_declared: bool = True,
               review_association: str = 'OWNER') -> dict[str, Any]:
    raw: list[dict[str, Any]] = []
    objects: dict[int, dict[str, Any]] = {}
    companion = any(
        spec['resolution'] == 'duplicate' and spec.get('target_exists') is True
        for spec in specs
    )
    if companion:
        raw.append({'id': 'F0', 'severity': 'P3', 'summary': 'Companion finding.',
                    'disposition': 'fixed', 'rationale': 'Resolved in the PR.'})
    shared_ids: list[str] = []
    partial_ids: list[str] = []
    specs_by_id: dict[str, dict[str, Any]] = {}
    for index, spec in enumerate(specs, start=1):
        finding_id = f'F{index}'
        specs_by_id[finding_id] = spec
        record: dict[str, Any] = {
            'id': finding_id, 'severity': spec['severity'],
            'summary': f'Synthetic finding {finding_id}.',
            'disposition': spec['resolution'],
        }
        resolution = spec['resolution']
        if resolution == 'follow_up':
            coverage = spec['coverage']
            if coverage == 'none':
                record['follow_ups'] = []
            elif coverage in ('issue', 'pr', 'pr_merged'):
                number = ({'issue': 100, 'pr': 200, 'pr_merged': 250}[coverage]) + index
                kind = 'issue' if coverage == 'issue' else 'pr'
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': kind}]
                if coverage == 'issue':
                    objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                      severity=spec['severity'])
                elif coverage == 'pr':
                    objects[number] = object_evidence(number, 'pr', covers=[finding_id],
                                                      severity=spec['severity'])
                else:
                    objects[number] = object_evidence(number, 'pr', covers=[finding_id],
                                                      severity=spec['severity'], state='closed',
                                                      merged=True)
            elif coverage == 'shared_issue':
                record['follow_ups'] = [{'repository': REPO, 'number': 700, 'kind': 'issue'}]
                shared_ids.append(finding_id)
            elif coverage == 'shared_partial':
                record['follow_ups'] = [{'repository': REPO, 'number': 701, 'kind': 'issue'}]
                partial_ids.append(finding_id)
            elif coverage == 'unrelated':
                number = 300 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                objects[number] = object_evidence(number, 'issue', covers=['F99'],
                                                  severity=spec['severity'])
            elif coverage == 'wrong_source':
                number = 320 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                  severity=spec['severity'], source_pr=8)
            elif coverage == 'missing_label':
                number = 340 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                  severity=spec['severity'], labels=[])
            elif coverage == 'missing_acceptance':
                number = 360 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                  severity=spec['severity'],
                                                  include_acceptance=False)
            elif coverage == 'issue_closed':
                number = 380 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                  severity=spec['severity'], state='closed',
                                                  state_reason='not_planned')
            elif coverage == 'pr_closed':
                number = 400 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'pr'}]
                objects[number] = object_evidence(number, 'pr', covers=[finding_id],
                                                  severity=spec['severity'], state='closed',
                                                  merged=False)
            elif coverage == 'evidence_absent':
                number = 420 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
            elif coverage == 'marker_absent':
                number = 440 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                  severity=spec['severity'],
                                                  body='No tracking marker here.')
            elif coverage == 'untrusted_author':
                number = 460 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                  severity=spec['severity'],
                                                  author='CONTRIBUTOR')
            else:  # lower_severity
                number = 480 + index
                record['follow_ups'] = [{'repository': REPO, 'number': number, 'kind': 'issue'}]
                override = 'P3' if spec['severity'] in ('P0', 'P1', 'P2') else 'P4'
                objects[number] = object_evidence(number, 'issue', covers=[finding_id],
                                                  severity=spec['severity'],
                                                  severity_override=override)
        elif resolution == 'duplicate':
            if spec.get('rationale'):
                record['rationale'] = 'Duplicate of the companion finding.'
            record['duplicate_of'] = 'F0' if spec.get('target_exists') else 'F999'
        else:
            if spec.get('rationale'):
                record['rationale'] = f'{resolution} with a recorded rationale.'
        raw.append(record)
    if shared_ids:
        severities = [specs_by_id[item]['severity'] for item in shared_ids]
        marker_severity = min(severities, key=lambda value: SEVERITIES.index(value))
        objects[700] = object_evidence(700, 'issue', covers=shared_ids,
                                       severity=marker_severity)
    if partial_ids:
        covered = partial_ids[:-1]
        severities = [specs_by_id[item]['severity'] for item in partial_ids]
        marker_severity = min(severities, key=lambda value: SEVERITIES.index(value))
        objects[701] = object_evidence(701, 'issue', covers=covered or ['F99'],
                                       severity=marker_severity)
    review = {
        'schema_version': 1, 'repository': REPO, 'pr': 7, 'head_sha': HEAD,
        'verdict': 'APPROVE', 'reviewer': 'independent synthetic reviewer',
        'reviewer_login': 'reviewer', 'independence': 'separate-run',
        'comment_id': 99, 'author_association': review_association,
    }
    if findings_declared:
        review['findings'] = raw
    evidence = {
        'repository': REPO, 'pr': 7, 'head_sha': HEAD, 'workflows': [workflow_evidence()],
        'reviews': [review], 'advisory': [], 'follow_ups': list(objects.values()),
    }
    blocking = set(policy['findings_policy']['blocking_severities'])
    if findings_declared:
        status, decision = oracle_expected(specs, blocking, gates_ok=True)
    else:
        status, decision = 'MISSING', 'HOLD'
    return {'profile': make_profile(), 'evidence': evidence, 'context': make_context(),
            'policy': policy, 'oracle_status': status, 'oracle_decision': decision,
            'specs': specs}


def load_impl(findings_src: str = FINDINGS_SRC, decision_src: str = DECISION_SRC):
    findings_module = types.ModuleType('findings_under_test')
    exec(compile(findings_src, str(GATE / 'findings.py'), 'exec'), findings_module.__dict__)
    saved = sys.modules.get('findings')
    sys.modules['findings'] = findings_module
    try:
        decision_module = types.ModuleType('decision_under_test')
        decision_module.__file__ = str(GATE / 'decision.py')
        exec(compile(decision_src, str(GATE / 'decision.py'), 'exec'), decision_module.__dict__)
    finally:
        if saved is None:
            sys.modules.pop('findings', None)
        else:
            sys.modules['findings'] = saved
    return findings_module, decision_module


def findings_requirement(report: dict[str, Any]) -> dict[str, Any] | None:
    for item in report.get('requirements', []):
        if item.get('kind') == 'findings':
            return item
    return None


def enumerate_states() -> list[tuple[str, list[dict[str, Any]]]]:
    states: list[tuple[str, list[dict[str, Any]]]] = []
    for policy_name, _policy in policy_variants():
        single: list[dict[str, Any]] = []
        for severity in SEVERITIES:
            for resolution in ('fixed', 'rejected', 'invalid'):
                for rationale in (True, False):
                    single.append({'severity': severity, 'resolution': resolution,
                                   'rationale': rationale})
            for rationale in (True, False):
                for target in (True, False):
                    single.append({'severity': severity, 'resolution': 'duplicate',
                                   'rationale': rationale, 'target_exists': target})
            for coverage in COVERAGES:
                single.append({'severity': severity, 'resolution': 'follow_up',
                               'coverage': coverage})
        for spec in single:
            states.append((policy_name, [spec]))
        pool: list[dict[str, Any]] = []
        for severity in ('P2', 'P3'):
            pool.append({'severity': severity, 'resolution': 'fixed', 'rationale': True})
            pool.append({'severity': severity, 'resolution': 'rejected', 'rationale': False})
            for coverage in ('none', 'issue', 'pr', 'shared_issue', 'shared_partial',
                             'unrelated', 'missing_label'):
                pool.append({'severity': severity, 'resolution': 'follow_up',
                             'coverage': coverage})
        for left in range(len(pool)):
            for right in range(left, len(pool)):
                states.append((policy_name, [pool[left], pool[right]]))
    return states


def named_controls() -> list[dict[str, Any]]:
    return [
        {'name': 'no_findings_eligible', 'specs': [], 'policy': 'default',
         'status': 'SUCCESS', 'decision': 'ELIGIBLE'},
        {'name': 'nonblocking_followup_issue',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'issue'}],
         'policy': 'default', 'status': 'SUCCESS', 'decision': 'ELIGIBLE'},
        {'name': 'nonblocking_followup_pr',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'pr'}],
         'policy': 'default', 'status': 'SUCCESS', 'decision': 'ELIGIBLE'},
        {'name': 'nonblocking_followup_pr_merged',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'pr_merged'}],
         'policy': 'default', 'status': 'SUCCESS', 'decision': 'ELIGIBLE'},
        {'name': 'multiple_findings_one_shared_followup',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'shared_issue'},
                   {'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'shared_issue'}],
         'policy': 'default', 'status': 'SUCCESS', 'decision': 'ELIGIBLE'},
        {'name': 'nonblocking_finding_no_followup',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'none'}],
         'policy': 'default', 'status': 'MISSING', 'decision': 'HOLD'},
        {'name': 'followup_unrelated',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'unrelated'}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'followup_partial_coverage',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'shared_partial'},
                   {'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'shared_partial'}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'blocking_finding_followup_issue_only',
         'specs': [{'severity': 'P2', 'resolution': 'follow_up', 'coverage': 'issue'}],
         'policy': 'default', 'status': 'FAILURE', 'decision': 'BLOCK'},
        {'name': 'followup_pr_new_untracked_finding',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'issue'},
                   {'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'none'}],
         'policy': 'default', 'status': 'MISSING', 'decision': 'HOLD'},
        {'name': 'rejected_with_valid_rationale',
         'specs': [{'severity': 'P2', 'resolution': 'rejected', 'rationale': True}],
         'policy': 'default', 'status': 'SUCCESS', 'decision': 'ELIGIBLE'},
        {'name': 'rejected_without_rationale',
         'specs': [{'severity': 'P2', 'resolution': 'rejected', 'rationale': False}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'duplicate_with_valid_target',
         'specs': [{'severity': 'P3', 'resolution': 'duplicate', 'rationale': True,
                    'target_exists': True}],
         'policy': 'default', 'status': 'SUCCESS', 'decision': 'ELIGIBLE'},
        {'name': 'duplicate_without_target',
         'specs': [{'severity': 'P3', 'resolution': 'duplicate', 'rationale': True,
                    'target_exists': False}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'untrusted_followup_author',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up',
                    'coverage': 'untrusted_author'}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'missing_followup_label',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'missing_label'}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'missing_acceptance_criteria',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up',
                    'coverage': 'missing_acceptance'}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'followup_evidence_absent',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up',
                    'coverage': 'evidence_absent'}],
         'policy': 'default', 'status': 'MISSING', 'decision': 'HOLD'},
        {'name': 'closed_issue_not_planned',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'issue_closed'}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'closed_pr_unmerged',
         'specs': [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'pr_closed'}],
         'policy': 'default', 'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK'},
        {'name': 'severity_downgrade_in_followup',
         'specs': [{'severity': 'P2', 'resolution': 'follow_up', 'coverage': 'lower_severity'}],
         'policy': 'alt_p2_nonblocking', 'status': 'INVALID_EVIDENCE',
         'decision': 'BLOCK'},
        {'name': 'missing_findings_declaration', 'specs': [], 'policy': 'default',
         'status': 'MISSING', 'decision': 'HOLD', 'findings_declared': False},
        {'name': 'untrusted_review_attestation', 'specs': [], 'policy': 'default',
         'status': 'INVALID_EVIDENCE', 'decision': 'BLOCK',
         'review_association': 'NONE'},
    ]


MUTANTS: list[tuple[str, str, str, str]] = [
    ('findings', 'blocking severity classification removed',
     '    blocking = severity in config["blocking"]', '    blocking = False'),
    ('findings', 'blocking follow-up rejection removed',
     '        if blocking:\n            result["status"] = FAILURE',
     '        if False:\n            result["status"] = FAILURE'),
    ('findings', 'closed-disposition rationale requirement removed',
     '    if disposition in {"fixed", "rejected", "invalid", "duplicate"} and not _is_text(rationale):',
     '    if False:'),
    ('findings', 'required follow-up label check removed',
     '        missing_labels = config["required_issue_labels"] - set(labels_raw)',
     '        missing_labels = set()'),
    ('findings', 'issue acceptance criteria requirement removed',
     '        for field in ("description", "source_review", "acceptance_criteria"):',
     '        for field in ("description", "source_review"):'),
    ('findings', 'follow-up source PR binding removed',
     '        or payload.get("source_pr") != context["pr"]', '        or False'),
    ('findings', 'finding id coverage check removed',
     '    if finding_id not in covered:', '    if False:'),
    ('findings', 'duplicate target existence check removed',
     '        if not _is_text(duplicate_of) or duplicate_of == finding_id or duplicate_of not in all_ids:',
     '        if not _is_text(duplicate_of) or duplicate_of == finding_id:'),
    ('findings', 'follow-up PR open/merged state check removed',
     '        if not (item.get("state") == "open" or item.get("merged") is True):',
     '        if False:'),
    ('findings', 'missing follow-up becomes success',
     '        if references is None or (isinstance(references, list) and not references):\n            result["status"] = MISSING',
     '        if references is None or (isinstance(references, list) and not references):\n            result["status"] = SUCCESS'),
    ('findings', 'follow-up severity not-lower check removed',
     '            or _rank(severity_value) > _rank(severity)', '            or False'),
    ('findings', 'blocking failure aggregation removed',
     '    elif FAILURE in statuses:\n        status = FAILURE',
     '    elif False:\n        status = FAILURE'),
    ('findings', 'follow-up author trust check removed',
     '    if item.get("author_association") not in allowed_associations:',
     '    if False:'),
    ('findings', 'closed issue state check removed',
     '        if not state_ok:', '        if False:'),
    ('findings', 'review author association trust check removed',
     '        if record.get("author_association") not in allowed:', '        if False:'),
    ('decision', 'findings requirement skipped',
     '    findings = evaluate_findings(profile, evidence, context, policy)',
     '    findings = None'),
    ('decision', 'findings requirement not added to report',
     '    if findings is not None:\n        report["requirements"].append(findings)',
     '    if findings is not None:\n        pass'),
]


def run_mutations(cases: list[dict[str, Any]], controls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for index, (target, description, old, new) in enumerate(MUTANTS, start=1):
        source = FINDINGS_SRC if target == 'findings' else DECISION_SRC
        if source.count(old) != 1:
            results.append({'id': index, 'target': target, 'description': description,
                            'status': 'INVALID_MUTANT', 'detail': 'anchor does not occur once'})
            continue
        mutated = source.replace(old, new, 1)
        killed = False
        detail = ''
        try:
            if target == 'findings':
                findings_module, _decision = load_impl(findings_src=mutated)
                for case in cases + controls:
                    requirement = findings_module.evaluate_findings(
                        case['profile'], case['evidence'], case['context'], case['policy'])
                    observed = requirement['status'] if requirement else None
                    if observed != case['oracle_status']:
                        killed = True
                        detail = (f"case {case.get('name', 'model')}: observed {observed}, "
                                  f"oracle {case['oracle_status']}")
                        break
            else:
                _findings, decision_module = load_impl(decision_src=mutated)
                for case in cases + controls:
                    report = decision_module.evaluate(
                        case['profile'], case['evidence'], case['context'], case['policy'])
                    observed = report['decision']
                    if observed != case['oracle_decision']:
                        killed = True
                        detail = (f"case {case.get('name', 'model')}: observed {observed}, "
                                  f"oracle {case['oracle_decision']}")
                        break
        except Exception as error:  # a crashed mutant is detected, not survived
            killed = True
            detail = f'raised {type(error).__name__}: {error}'
        results.append({'id': index, 'target': target, 'description': description,
                        'status': 'KILLED' if killed else 'SURVIVED', 'detail': detail})
    return results


def digest(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mutations', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    policies = dict(policy_variants())
    baseline_findings, baseline_decision = load_impl()
    states = enumerate_states()
    cases: list[dict[str, Any]] = []
    false_allow = false_deny = status_mismatch = 0
    for policy_name, specs in states:
        case = build_case(specs, policies[policy_name])
        case['name'] = policy_name
        report = baseline_decision.evaluate(
            case['profile'], case['evidence'], case['context'], case['policy'])
        requirement = findings_requirement(report)
        observed_status = requirement['status'] if requirement else None
        if observed_status != case['oracle_status']:
            status_mismatch += 1
        if observed_status != case['oracle_status'] or report['decision'] != case['oracle_decision']:
            if report['decision'] == 'ELIGIBLE' and case['oracle_decision'] != 'ELIGIBLE':
                false_allow += 1
            elif report['decision'] != 'ELIGIBLE' and case['oracle_decision'] == 'ELIGIBLE':
                false_deny += 1
            print(f"MISMATCH {policy_name} {specs}: observed "
                  f"{observed_status}/{report['decision']} oracle "
                  f"{case['oracle_status']}/{case['oracle_decision']}", file=sys.stderr)
        cases.append(case)
    controls: list[dict[str, Any]] = []
    control_failures: list[str] = []
    for definition in named_controls():
        case = build_case(
            definition['specs'], policies[definition['policy']],
            findings_declared=definition.get('findings_declared', True),
            review_association=definition.get('review_association', 'OWNER'))
        case['name'] = definition['name']
        case['oracle_status'] = definition['status']
        case['oracle_decision'] = definition['decision']
        report = baseline_decision.evaluate(
            case['profile'], case['evidence'], case['context'], case['policy'])
        requirement = findings_requirement(report)
        observed_status = requirement['status'] if requirement else None
        if observed_status != definition['status'] or report['decision'] != definition['decision']:
            control_failures.append(
                f"{definition['name']}: observed {observed_status}/{report['decision']} "
                f"expected {definition['status']}/{definition['decision']}")
        controls.append(case)
    if control_failures:
        for failure in control_failures:
            print(f'CONTROL FAILED {failure}', file=sys.stderr)
        return 1
    witnesses: dict[str, str] = {}
    for case in cases:
        key = f"{case['oracle_status']}/{case['oracle_decision']}"
        if key not in witnesses:
            witnesses[key] = json.dumps(case['specs'], sort_keys=True)[:160]
    required_paths = {'SUCCESS/ELIGIBLE', 'MISSING/HOLD', 'FAILURE/BLOCK',
                      'INVALID_EVIDENCE/BLOCK'}
    missing_paths = sorted(required_paths - set(witnesses))
    if missing_paths:
        print(f'NON-VACUITY FAILED: unreachable {missing_paths}', file=sys.stderr)
        return 1
    mutations: list[dict[str, Any]] = []
    survivors: list[dict[str, Any]] = []
    if args.mutations:
        mutations = run_mutations(cases, controls)
        survivors = [item for item in mutations if item['status'] != 'KILLED']
    ok = status_mismatch == 0 and false_allow == 0 and false_deny == 0 and not survivors
    print(f'PASS findings model: {len(cases)} exhaustive bounded states')
    print(f'PASS named controls: {len(controls)} positive/negative scenarios')
    print(f'PASS non-vacuity: {len(witnesses)} reachable status/decision paths')
    print(f'oracle mismatches: status={status_mismatch} false_allow={false_allow} false_deny={false_deny}')
    if args.mutations:
        print(f'PASS mutations: {len(mutations) - len(survivors)} killed, {len(survivors)} survivors')
        for survivor in survivors:
            print(f"surviving mutation: {survivor['description']}", file=sys.stderr)
    if args.output:
        receipt = {
            'schema_version': 1,
            'scope': 'pure decision/findings eligibility model; not GitHub service or Actions execution',
            'implementation': {
                'decision.py': digest(DECISION_SRC), 'findings.py': digest(FINDINGS_SRC),
                'oracle.py': digest((HERE / 'oracle.py').read_text(encoding='utf-8')),
            },
            'bounds': {'states': len(cases), 'policies': sorted(policies),
                       'severities': list(SEVERITIES), 'coverage_categories': list(COVERAGES),
                       'max_findings': json.loads(POLICY_SRC)['findings_policy']['max_findings']},
            'oracle': {'status_mismatches': status_mismatch, 'false_allow': false_allow,
                       'false_not_eligible': false_deny},
            'named_controls': [item['name'] for item in controls],
            'non_vacuity_witnesses': witnesses,
            'mutations': mutations,
            'result': 'PASS' if ok else 'FAIL',
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n',
                               encoding='utf-8')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())