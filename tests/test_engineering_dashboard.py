import unittest
from dataclasses import replace
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from agentops.dashboard import create_dashboard_server, demo_data, render_dashboard
from agentops.engineering import load_snapshot

FIXTURE = Path(__file__).resolve().parents[1] / "docs/examples/engineering-synthetic.json"


class EngineeringDashboardTests(unittest.TestCase):
    def test_combined_dashboard_keeps_provenance_and_existing_reports(self):
        report = load_snapshot(FIXTURE)
        data = replace(demo_data("model"), engineering=report)
        page = render_dashboard(data, "model")
        self.assertIn("Dữ liệu PR giả lập", page)
        self.assertIn("Dữ liệu giả lập · token/cost", page)
        self.assertIn("demo/backend#1", page)
        self.assertIn("Chi phí API quy đổi", page)
        self.assertIn("Công review PR", page)
        self.assertIn("Các workflow quan sát được đạt", page)
        self.assertIn("Không xác nhận quyền merge/deploy", page)

    def test_authorization_precedes_snapshot_loader(self):
        loaded = []

        def load(group):
            loaded.append(group)
            return replace(demo_data(group), engineering=load_snapshot(FIXTURE))

        server, url = create_dashboard_server(load)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

        def request(path, **headers):
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                connection.request("GET", path, headers=headers)
                response = connection.getresponse()
                return response.status, response.read()
            finally:
                connection.close()

        path = urlsplit(url).path
        self.assertEqual(request("/")[0], 404)
        self.assertEqual(request(path, Origin="https://invalid.example")[0], 404)
        self.assertEqual(loaded, [])
        status, body = request(path)
        self.assertEqual(status, 200)
        self.assertEqual(loaded, ["model"])
        self.assertIn(b"demo/backend#1", body)
        self.assertNotIn(path.encode(), body)
