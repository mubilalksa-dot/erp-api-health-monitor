"""Core health-check logic.

The transport is injectable so tests never need a real network:
pass any callable ``transport(url, method, timeout) -> (status, body, latency_ms)``
that raises ``TransportError`` on connection failures.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field


class TransportError(Exception):
    """Raised when an endpoint cannot be reached at all."""


class ConfigError(Exception):
    """Raised when the endpoints config file is invalid."""


@dataclass
class Endpoint:
    name: str
    url: str
    method: str = "GET"
    expected_status: int = 200
    timeout_seconds: float = 5.0
    keyword: str | None = None
    retries: int = 0

    @classmethod
    def from_dict(cls, raw: dict, index: int) -> "Endpoint":
        if not isinstance(raw, dict):
            raise ConfigError(f"endpoint #{index}: must be an object")
        name = raw.get("name")
        url = raw.get("url")
        if not name or not isinstance(name, str):
            raise ConfigError(f"endpoint #{index}: 'name' is required")
        if not url or not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise ConfigError(f"endpoint '{name}': 'url' must start with http:// or https://")
        method = str(raw.get("method", "GET")).upper()
        if method not in {"GET", "HEAD", "POST"}:
            raise ConfigError(f"endpoint '{name}': unsupported method '{method}'")
        expected = raw.get("expected_status", 200)
        if not isinstance(expected, int) or not (100 <= expected <= 599):
            raise ConfigError(f"endpoint '{name}': 'expected_status' must be an HTTP status code")
        timeout = raw.get("timeout_seconds", 5.0)
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ConfigError(f"endpoint '{name}': 'timeout_seconds' must be positive")
        retries = raw.get("retries", 0)
        if not isinstance(retries, int) or retries < 0:
            raise ConfigError(f"endpoint '{name}': 'retries' must be >= 0")
        keyword = raw.get("keyword")
        if keyword is not None and not isinstance(keyword, str):
            raise ConfigError(f"endpoint '{name}': 'keyword' must be a string")
        return cls(name=name, url=url, method=method, expected_status=expected,
                   timeout_seconds=float(timeout), keyword=keyword, retries=retries)


@dataclass
class CheckResult:
    name: str
    url: str
    ok: bool
    status: int | None
    latency_ms: float | None
    attempts: int
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "url": self.url,
            "ok": self.ok,
            "status": self.status,
            "latency_ms": None if self.latency_ms is None else round(self.latency_ms, 1),
            "attempts": self.attempts,
            "error": self.error,
        }


@dataclass
class Report:
    results: list[CheckResult] = field(default_factory=list)

    @property
    def up(self) -> int:
        return sum(1 for r in self.results if r.ok)

    @property
    def down(self) -> int:
        return len(self.results) - self.up

    @property
    def all_ok(self) -> bool:
        return bool(self.results) and self.down == 0

    def to_dict(self) -> dict:
        latencies = [r.latency_ms for r in self.results if r.latency_ms is not None]
        return {
            "total": len(self.results),
            "up": self.up,
            "down": self.down,
            "all_ok": self.all_ok,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
            "results": [r.to_dict() for r in self.results],
        }


def load_endpoints(path: str) -> list[Endpoint]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config file is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("endpoints"), list) or not data["endpoints"]:
        raise ConfigError("config must contain a non-empty 'endpoints' list")
    return [Endpoint.from_dict(raw, i) for i, raw in enumerate(data["endpoints"])]


def urllib_transport(url: str, method: str, timeout: float) -> tuple[int, str, float]:
    request = urllib.request.Request(url, method=method)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(65536).decode("utf-8", errors="replace")
            return response.status, body, (time.perf_counter() - start) * 1000
    except urllib.error.HTTPError as exc:  # server answered, just not 2xx
        body = exc.read(65536).decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, body, (time.perf_counter() - start) * 1000
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TransportError(str(exc)) from None


def check_endpoint(endpoint: Endpoint, transport=urllib_transport) -> CheckResult:
    attempts = 0
    last_error: str | None = None
    while attempts <= endpoint.retries:
        attempts += 1
        try:
            status, body, latency = transport(endpoint.url, endpoint.method, endpoint.timeout_seconds)
        except TransportError as exc:
            last_error = f"unreachable: {exc}"
            continue
        if status != endpoint.expected_status:
            last_error = f"expected status {endpoint.expected_status}, got {status}"
            continue
        if endpoint.keyword and endpoint.keyword not in body:
            last_error = f"keyword '{endpoint.keyword}' not found in response body"
            continue
        return CheckResult(endpoint.name, endpoint.url, True, status, latency, attempts)
    return CheckResult(endpoint.name, endpoint.url, False, None, None, attempts, error=last_error)


def run_checks(endpoints: list[Endpoint], transport=urllib_transport) -> Report:
    return Report(results=[check_endpoint(ep, transport) for ep in endpoints])
