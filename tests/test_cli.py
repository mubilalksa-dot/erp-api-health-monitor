import http.server
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from health_monitor.cli import EXIT_CONFIG, EXIT_DOWN, EXIT_OK, main  # noqa: E402


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = b'{"status": "ok"}'
            self.send_response(200)
        else:
            body = b"not found"
            self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def write_config(self, endpoints):
        fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"endpoints": endpoints}, fh)
        fh.close()
        self.addCleanup(os.unlink, fh.name)
        return fh.name

    def test_exit_ok_and_json_report(self):
        config = self.write_config([
            {"name": "local-health", "url": f"http://127.0.0.1:{self.port}/health", "keyword": '"status"'},
        ])
        out = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        out.close()
        self.addCleanup(os.unlink, out.name)
        code = main([config, "--json-out", out.name])
        self.assertEqual(code, EXIT_OK)
        with open(out.name, encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["up"], 1)
        self.assertTrue(report["all_ok"])

    def test_exit_down_for_404(self):
        config = self.write_config([
            {"name": "missing", "url": f"http://127.0.0.1:{self.port}/nope"},
        ])
        self.assertEqual(main([config]), EXIT_DOWN)

    def test_exit_config_for_missing_file(self):
        self.assertEqual(main(["/nonexistent.json"]), EXIT_CONFIG)


if __name__ == "__main__":
    unittest.main()
