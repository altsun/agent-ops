import itertools
import unittest
from dataclasses import replace
from http.client import HTTPConnection
from threading import Thread
from urllib.parse import urlsplit

from agentops.dashboard import (
    Group,
    create_dashboard_server,
    demo_data,
    render_dashboard,
    select_group,
)

TICKET = "a" * 64
HOST = "127.0.0.1:8320"


class DashboardTests(unittest.TestCase):
    def test_complete_loopback_access_matrix(self) -> None:
        valid = {
            f"/{TICKET}/": "model",
            f"/{TICKET}/?group=model": "model",
            f"/{TICKET}/?group=project": "project",
            f"/{TICKET}/?group=day": "day",
        }
        targets = (
            *valid, "/", f"/{'b' * 64}/", f"//{TICKET}/", f"/{TICKET}/?group=day&group=model",
            f"/{TICKET}/?group=device",
        )
        hosts = ([], [HOST], [HOST, HOST], ["localhost:8320"])
        origins = ([], [f"http://{HOST}"], ["https://unrelated.invalid"], ["null"])
        sites = ([], ["none"], ["same-origin"], ["same-site"], ["cross-site"], ["none", "none"])
        checked = 0
        for target, host, origin, site in itertools.product(targets, hosts, origins, sites):
            allowed = (
                target in valid and host == [HOST]
                and origin in ([], [f"http://{HOST}"]) and site in ([], ["none"], ["same-origin"])
            )
            self.assertEqual(
                select_group(
                    target, expected_host=HOST, ticket=TICKET, host=host,
                    origin=origin, fetch_site=site,
                ),
                valid.get(target) if allowed else None,
            )
            checked += 1
        self.assertEqual(checked, 864)

    def test_user_labels_are_escaped_and_amounts_remain_exact_or_unknown(self) -> None:
        report = demo_data("model")
        report.usage["rows"][0]["group_key"] = "<private & label>"
        report.usage["rows"][0]["input_tokens"] = None
        report.costs["rows"][0]["known_amount"] = "0.1234567890123456789"
        page = render_dashboard(report, "model")
        self.assertIn("&lt;private &amp; label&gt;", page)
        self.assertNotIn("<private & label>", page)
        self.assertIn("0.1234567890123456789 USD", page)
        self.assertIn("Chưa biết", page)
        self.assertIn("Dữ liệu giả lập", page)
        self.assertIn("1/2", page)

    def test_mismatched_report_windows_fail_closed(self) -> None:
        report = demo_data("day")
        wrong = replace(report, costs=report.costs | {"to": "2027-01-01"})
        with self.assertRaisesRegex(ValueError, "windows"):
            render_dashboard(wrong, "day")

    def test_real_loopback_handler_only_loads_on_authorized_get(self) -> None:
        loaded = []

        def load(group: Group):
            loaded.append(group)
            return demo_data(group)

        server, url = create_dashboard_server(load)
        self.assertEqual(server.server_address[0], "127.0.0.1")
        parsed = urlsplit(url)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

        def request(method: str, path: str, **headers: str):
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                connection.request(method, path, headers=headers)
                response = connection.getresponse()
                return response.status, response.headers, response.read()
            finally:
                connection.close()

        path = parsed.path
        self.assertEqual(request("GET", "/")[0], 404)
        self.assertEqual(request("GET", "/" + path)[0], 404)
        self.assertEqual(request("GET", path, Origin="https://unrelated.invalid")[0], 404)
        self.assertEqual(request("POST", path)[0], 405)
        self.assertEqual(request("HEAD", path)[0], 405)
        self.assertEqual(loaded, [])
        status, headers, body = request("GET", path + "?group=project")
        self.assertEqual((status, loaded), (200, ["project"]))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertIn(b"demo-web", body)
        self.assertNotIn(parsed.path.encode(), body)
        status, _, day_page = request("GET", path + "?group=day")
        self.assertEqual((status, loaded), (200, ["project", "day"]))
        self.assertIn(b'group=day" aria-current="page"', day_page)
        self.assertIn(b"2026-11-03", day_page)

    def test_loader_failure_does_not_echo_private_details(self) -> None:
        def load(group: Group):
            raise ValueError("private configuration value")

        server, url = create_dashboard_server(load)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        self.addCleanup(client.close)
        client.request("GET", urlsplit(url).path)
        response = client.getresponse()
        self.assertEqual(response.status, 503)
        self.assertNotIn(b"private configuration value", response.read())


if __name__ == "__main__":
    unittest.main()
