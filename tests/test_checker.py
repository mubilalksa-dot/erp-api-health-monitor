import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from health_monitor.checker import (  # noqa: E402
    ConfigError, Endpoint, TransportError, check_endpoint, load_endpoints, run_checks,
)


def ok_transport(url, method, timeout):
    return 200, '{"status": "ok"}', 12.5


def failing_transport(url, method, timeout):
    raise TransportError("connection refused")


class FlakyTransport:
    def __init__(self, failures_before_success):
        self.calls = 0
        self.failures = failures_before_success

    def __call__(self, url, method, timeout):
        self.calls += 1
        if self.calls <= self.failures:
            raise TransportError("temporary failure")
        return 200, "ok", 5.0


class CheckEndpointTests(unittest.TestCase):
    def test_up_when_status_and_keyword_match(self):
        ep = Endpoint(name="erp", url="https://example.invalid/health", keyword='"status"')
        result = check_endpoint(ep, ok_transport)
        self.assertTrue(result.ok)
        self.assertEqual(result.status, 200)
        self.assertEqual(result.attempts, 1)

    def test_down_on_wrong_status(self):
        ep = Endpoint(name="erp", url="https://example.invalid/health")
        result = check_endpoint(ep, lambda u, m, t: (500, "boom", 3.0))
        self.assertFalse(result.ok)
        self.assertIn("500", result.error)

    def test_down_on_missing_keyword(self):
        ep = Endpoint(name="erp", url="https://example.invalid/health", keyword="healthy")
        result = check_endpoint(ep, ok_transport)
        self.assertFalse(result.ok)
        self.assertIn("keyword", result.error)

    def test_down_when_unreachable(self):
        ep = Endpoint(name="erp", url="https://example.invalid/health")
        result = check_endpoint(ep, failing_transport)
        self.assertFalse(result.ok)
        self.assertIn("unreachable", result.error)

    def test_retry_recovers(self):
        ep = Endpoint(name="erp", url="https://example.invalid/health", retries=2)
        result = check_endpoint(ep, FlakyTransport(2))
        self.assertTrue(result.ok)
        self.assertEqual(result.attempts, 3)

    def test_retry_exhausted(self):
        ep = Endpoint(name="erp", url="https://example.invalid/health", retries=1)
        result = check_endpoint(ep, FlakyTransport(5))
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 2)


class ReportTests(unittest.TestCase):
    def test_report_counts_and_average(self):
        eps = [Endpoint(name="a", url="https://example.invalid/a"),
               Endpoint(name="b", url="https://example.invalid/b")]
        report = run_checks(eps, ok_transport)
        data = report.to_dict()
        self.assertEqual(data["up"], 2)
        self.assertEqual(data["down"], 0)
        self.assertTrue(data["all_ok"])
        self.assertEqual(data["avg_latency_ms"], 12.5)


class ConfigTests(unittest.TestCase):
    def write_config(self, payload):
        fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump(payload, fh)
        fh.close()
        self.addCleanup(os.unlink, fh.name)
        return fh.name

    def test_load_valid_config(self):
        path = self.write_config({"endpoints": [{"name": "erp", "url": "https://example.invalid/health"}]})
        endpoints = load_endpoints(path)
        self.assertEqual(len(endpoints), 1)
        self.assertEqual(endpoints[0].expected_status, 200)

    def test_missing_file_is_config_error(self):
        with self.assertRaises(ConfigError):
            load_endpoints("/nonexistent/endpoints.json")

    def test_empty_endpoints_rejected(self):
        path = self.write_config({"endpoints": []})
        with self.assertRaises(ConfigError):
            load_endpoints(path)

    def test_bad_url_rejected(self):
        path = self.write_config({"endpoints": [{"name": "x", "url": "ftp://example.invalid"}]})
        with self.assertRaises(ConfigError):
            load_endpoints(path)

    def test_bad_method_rejected(self):
        path = self.write_config({"endpoints": [{"name": "x", "url": "https://e.invalid", "method": "DELETE"}]})
        with self.assertRaises(ConfigError):
            load_endpoints(path)


if __name__ == "__main__":
    unittest.main()
