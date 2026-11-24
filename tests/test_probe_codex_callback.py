import importlib.util
from http.client import HTTPConnection
import json
from pathlib import Path
import unittest


spec = importlib.util.spec_from_file_location(
    "probe", Path(__file__).resolve().parents[1] / "scripts" / "probe-codex-callback.py"
)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
KEY = b"synthetic test key"


class ProbeTests(unittest.TestCase):
    def test_callback_allowlist_and_id_equality(self):
        payload = {
            "hook_event_name": "PostModelRequest",
            "status": "completed",
            "request_id": "sensitive-id",
            "prompt": "sensitive-prompt",
            "api_key": "sensitive-credential",
            "token_usage": {"input_tokens": 42, "output_tokens": True, "extra": "sensitive-usage"},
        }
        record = probe.filter_callback(payload, KEY)
        self.assertTrue(record["event_valid"])
        self.assertEqual(record["usage"], {"input_tokens": 42})
        self.assertNotIn("sensitive", json.dumps(record))
        for header in ("x-request-id", "x-client-request-id"):
            fingerprint = probe.identifiers({header: payload["request_id"]}, (header,), KEY)
            self.assertEqual(fingerprint[header], record["ids"]["request_id"])
        self.assertNotEqual(record["ids"], probe.filter_callback(payload, b"other key")["ids"])

    def test_missing_and_null_usage_are_distinct(self):
        self.assertEqual(probe.filter_callback({}, KEY)["usage_state"], "missing")
        record = probe.filter_callback({"token_usage": None}, KEY)
        self.assertEqual(record["usage_state"], "null")
        self.assertIsNone(record["usage"])

    def test_loopback_retry_and_null_usage(self):
        for case, expected in (("retry", [503, 200]), ("null_usage", [200])):
            with self.subTest(case=case), probe.responses_server(
                case, [{"total_tokens": 42}] * len(expected), KEY
            ) as (port, requests):
                for status in expected:
                    conn = HTTPConnection("127.0.0.1", port, timeout=5)
                    try:
                        conn.request("POST", "/v1/responses", body="private prompt",
                                     headers={"x-client-request-id": "same-id"})
                        response = conn.getresponse()
                        self.assertEqual(response.status, status)
                        body = response.read().decode()
                    finally:
                        conn.close()
                    if status == 200:
                        completed = json.loads(body.split("data: ")[-1])
                        usage = None if case == "null_usage" else {"total_tokens": 42}
                        self.assertEqual(completed["response"]["usage"], usage)
                self.assertEqual(requests[0]["client_ids"], requests[-1]["client_ids"])
                self.assertNotIn("private prompt", json.dumps(requests))
                self.assertNotIn("same-id", json.dumps(requests))


if __name__ == "__main__":
    unittest.main()
