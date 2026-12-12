"""Bounded check of the central-report response boundary; no HTTP I/O."""

import httpx

from agentops.report_response import ReportUnavailable, report_json


def verify(classify=report_json):
    payloads = (
        ('{"rows":[]}', {"rows": []}),
        ('{"rows":[{"count":3}]}', {"rows": [{"count": 3}]}),
        ('[]', None), ('null', None), ('"placeholder"', None), ('{', None),
    )
    cases = 0
    for status in range(100, 600):
        for raw, expected_body in payloads:
            for reason in ("OK", "synthetic-detail"):
                response = httpx.Response(
                    status, text=raw, extensions={"reason_phrase": reason.encode("ascii")}
                )
                expected_code = (f"report_http_{status}" if status // 100 != 2 else
                                 "report_invalid_response" if expected_body is None else None)
                try:
                    result = classify(response)
                except ReportUnavailable as exc:
                    assert expected_code is not None and str(exc) == expected_code
                else:
                    assert expected_code is None and result == expected_body
                cases += 1
    return cases


def weaken_error_text(response):
    if response.status_code >= 300:
        raise ReportUnavailable(response.reason_phrase)
    return report_json(response)


def weaken_allow_non_object(response):
    if response.is_success and response.content == b'[]':
        return {}
    return report_json(response)


if __name__ == "__main__":
    print(f"{verify()} bounded report response cases")
    for mutant in (weaken_error_text, weaken_allow_non_object):
        try:
            verify(mutant)
        except AssertionError:
            continue
        raise AssertionError(f"surviving negative control: {mutant.__name__}")
    print("2 negative controls rejected")
