from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / 'verification' / 'nonblocking-findings' / 'check.py'
LEGACY_FORMAL = ROOT / 'verification' / 'merge-gate' / 'formal' / 'check.py'


def _load_formal() -> Any:
    spec = importlib.util.spec_from_file_location('nonblocking_formal_check', CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FORMAL = _load_formal()


def _schema(name: str) -> dict[str, Any]:
    return json.loads((ROOT / 'merge-gate' / 'schemas' / name).read_text(encoding='utf-8'))


def test_policy_and_profile_schemas_validate() -> None:
    policy = json.loads((ROOT / 'merge-gate' / 'policy.v1.json').read_text(encoding='utf-8'))
    jsonschema.validate(policy, _schema('policy.v1.schema.json'))
    profile = json.loads(
        (ROOT / 'merge-gate' / 'profiles' / 'agent-ops.json').read_text(encoding='utf-8')
    )
    jsonschema.validate(profile, _schema('profile.v1.schema.json'))
    assert profile['required_review']['findings_policy']['enabled'] is True
    assert policy['findings_policy']['blocking_severities'] == ['P0', 'P1', 'P2']


def _attestation(**changes: Any) -> dict[str, Any]:
    value: dict[str, Any] = {
        'schema_version': 1, 'repository': 'altsun/agent-ops', 'pr': 7,
        'head_sha': 'a' * 40, 'verdict': 'APPROVE', 'reviewer': 'reviewer',
        'reviewer_login': 'reviewer', 'independence': 'independent',
    }
    value.update(changes)
    return value


def _finding(**changes: Any) -> dict[str, Any]:
    value: dict[str, Any] = {
        'id': 'F1', 'severity': 'P3', 'summary': 'A low-severity finding.',
        'disposition': 'follow_up',
        'follow_ups': [{'repository': 'altsun/agent-ops', 'number': 330, 'kind': 'issue'}],
    }
    value.update(changes)
    return value


def test_review_attestation_schema_accepts_tracked_findings() -> None:
    schema = _schema('review-attestation.v1.schema.json')
    jsonschema.validate(_attestation(findings=[_finding()]), schema)
    jsonschema.validate(_attestation(findings=[]), schema)
    jsonschema.validate(_attestation(), schema)  # legacy optional declaration
    for finding in (
        _finding(rationale='rejected', disposition='rejected'),
        _finding(rationale='fixed', disposition='fixed', follow_ups=None),
        _finding(rationale='duplicate', disposition='duplicate', duplicate_of='F0',
                 follow_ups=None),
    ):
        value = {key: item for key, item in finding.items() if item is not None}
        jsonschema.validate(_attestation(findings=[value]), schema)


def test_review_attestation_schema_rejects_incomplete_dispositions() -> None:
    schema = _schema('review-attestation.v1.schema.json')
    bad_values = [
        _finding(follow_ups=[]),
        _finding(disposition='rejected'),
        _finding(disposition='duplicate', rationale='duplicate', follow_ups=None),
        _finding(severity='P9'),
        _finding(disposition='tracked'),
        _finding(id='bad id'),
        _finding(follow_ups=[{'repository': 'altsun/agent-ops', 'number': 0, 'kind': 'issue'}]),
        _finding(follow_ups=[
            {'repository': 'altsun/agent-ops', 'number': 1, 'kind': 'discussion'}
        ]),
    ]
    for finding in bad_values:
        value = {key: item for key, item in finding.items() if item is not None}
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(_attestation(findings=[value]), schema)


def test_followup_marker_schema_validates_issue_payload() -> None:
    payload = FORMAL.marker_payload(['F1', 'F2'], 'P3')
    jsonschema.validate(payload, _schema('findings-followup.v1.schema.json'))
    for broken in (
        {**payload, 'findings': []},
        {**payload, 'source_pr': 0},
        {**payload, 'schema_version': 2},
    ):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(broken, _schema('findings-followup.v1.schema.json'))


def _run_control(definition: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    policies = dict(FORMAL.policy_variants())
    case = FORMAL.build_case(
        definition['specs'], policies[definition['policy']],
        findings_declared=definition.get('findings_declared', True),
        review_association=definition.get('review_association', 'OWNER'),
    )
    _findings, decision = FORMAL.load_impl()
    report = decision.evaluate(
        case['profile'], case['evidence'], case['context'], case['policy']
    )
    requirement = FORMAL.findings_requirement(report)
    return report, requirement


@pytest.mark.parametrize('definition', FORMAL.named_controls(),
                         ids=lambda item: item['name'])
def test_named_nonblocking_finding_controls(definition: dict[str, Any]) -> None:
    report, requirement = _run_control(definition)
    assert requirement is not None
    assert requirement['status'] == definition['status']
    assert report['decision'] == definition['decision']


def test_profile_can_opt_out_and_old_behaviour_is_preserved() -> None:
    case = FORMAL.build_case(
        [{'severity': 'P3', 'resolution': 'follow_up', 'coverage': 'none'}],
        dict(FORMAL.policy_variants())['default'],
    )
    case['profile']['required_review']['findings_policy'] = {'enabled': False}
    _findings, decision = FORMAL.load_impl()
    report = decision.evaluate(
        case['profile'], case['evidence'], case['context'], case['policy']
    )
    assert FORMAL.findings_requirement(report) is None
    assert report['decision'] == 'ELIGIBLE'


def test_enabled_findings_policy_without_configuration_blocks() -> None:
    case = FORMAL.build_case([], dict(FORMAL.policy_variants())['default'])
    policy = dict(case['policy'])
    policy.pop('findings_policy')
    _findings, decision = FORMAL.load_impl()
    report = decision.evaluate(case['profile'], case['evidence'], case['context'], policy)
    requirement = FORMAL.findings_requirement(report)
    assert requirement is not None
    assert requirement['status'] == 'INVALID_EVIDENCE'
    assert report['decision'] == 'BLOCK'


def test_collector_reads_allowed_follow_up_objects_only() -> None:
    from github_collector import _follow_up_evidence

    policy = json.loads((ROOT / 'merge-gate' / 'policy.v1.json').read_text(encoding='utf-8'))

    class FakeClient:
        def __init__(self, objects: dict[tuple[str, int], Any]) -> None:
            self.objects = objects
            self.calls: list[tuple[str, int]] = []

        def get_json(self, path: str, allow_not_found: bool = False) -> Any:
            repository, _, number = path.removeprefix('/repos/').rpartition('/issues/')
            self.calls.append((repository, int(number)))
            return self.objects.get((repository, int(number)))

    reviews = [{
        'findings': [{
            'id': 'F1', 'disposition': 'follow_up',
            'follow_ups': [
                {'repository': 'altsun/example', 'number': 1, 'kind': 'issue'},
                {'repository': 'altsun/agent-ops', 'number': 2, 'kind': 'pr'},
                {'repository': 'other/example', 'number': 3, 'kind': 'issue'},
            ],
        }],
    }]
    client = FakeClient({
        ('altsun/example', 1): {
            'state': 'open', 'labels': [{'name': 'non-blocking-finding'}],
            'body': 'issue body', 'user': None, 'author_association': 'OWNER',
        },
        ('altsun/agent-ops', 2): {
            'state': 'closed', 'labels': [], 'body': 'pr body',
            'pull_request': {'merged_at': '2027-01-01T00:00:00Z'},
            'author_association': 'OWNER',
        },
    })
    evidence = _follow_up_evidence(client, 'altsun/example', reviews, policy)
    assert client.calls == [('altsun/example', 1), ('altsun/agent-ops', 2)]
    by_number = {item['number']: item for item in evidence}
    assert by_number[1]['kind'] == 'issue'
    assert by_number[1]['labels'] == ['non-blocking-finding']
    assert by_number[2]['kind'] == 'pr'
    assert by_number[2]['merged'] is True
    assert by_number[2]['state'] == 'closed'


def test_formal_checker_model_controls_and_mutations() -> None:
    result = subprocess.run(
        [sys.executable, '-B', str(CHECKER), '--mutations'],
        cwd=ROOT, capture_output=True, text=True, timeout=120, check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert 'PASS findings model:' in result.stdout
    assert 'PASS named controls:' in result.stdout
    assert 'PASS non-vacuity:' in result.stdout
    assert 'oracle mismatches: status=0 false_allow=0 false_deny=0' in result.stdout
    assert 'surviving mutation:' not in result.stderr
    assert '0 survivors' in result.stdout
def test_existing_merge_gate_formal_checker_still_runs() -> None:
    for args in (
        ['-B', str(LEGACY_FORMAL), '--mutations'],
        ['-O', '-B', str(LEGACY_FORMAL)],
    ):
        result = subprocess.run(
            [sys.executable, *args], cwd=ROOT, capture_output=True, text=True,
            timeout=120, check=False,
        )
        output = result.stdout + result.stderr
        assert result.returncode == 0, output
        assert '"raw_failures": []' in result.stdout, output
        assert '"survivors": []' in result.stdout, output
