# erp-api-health-monitor

A small, dependency-free Python CLI that checks whether your ERP, fleet or
automation REST API endpoints are actually up — status code, response keyword
and latency — and reports the result in a form cron, CI or an n8n workflow can
act on.

It exists for a common operations problem: the server is "running" but the API
behind it is not answering, and nobody notices until users do. Run this on a
schedule and let the exit code (or the JSON report) trigger your alert.

## Quick start

Requires Python 3.10+. No third-party packages.

```bash
git clone https://github.com/mubilalksa-dot/erp-api-health-monitor.git
cd erp-api-health-monitor

# Copy and edit the sample config with your own endpoints
cp examples/endpoints.json endpoints.json

python -m health_monitor endpoints.json
```

Example output:

```text
UP   erp-api-health           status=200  84 ms  (attempts: 1)
DOWN fleet-api-vehicles       expected status 200, got 503  (attempts: 2)
UP   n8n-webhook-host         status=200  41 ms  (attempts: 1)
Summary: 2/3 up, 1 down, avg latency 62 ms
```

Write a machine-readable report as well (handy for n8n, dashboards or archiving):

```bash
python -m health_monitor endpoints.json --json-out report.json
```

## Config format

A JSON file with one `endpoints` list:

| Field | Required | Default | Meaning |
|---|---|---|---|
| `name` | yes | — | Label shown in the report |
| `url` | yes | — | Full `http://` or `https://` URL to check |
| `method` | no | `GET` | `GET`, `HEAD` or `POST` |
| `expected_status` | no | `200` | HTTP status that counts as "up" |
| `keyword` | no | — | Text that must appear in the response body |
| `timeout_seconds` | no | `5` | Per-attempt timeout |
| `retries` | no | `0` | Extra attempts before an endpoint is marked down |

Invalid configs are rejected with a clear message before any check runs.

## Exit codes

Designed for schedulers and automation:

| Code | Meaning |
|---|---|
| `0` | Every endpoint is up |
| `1` | At least one endpoint is down |
| `2` | Config / usage error |

Cron example (check every 10 minutes, log only failures):

```cron
*/10 * * * * cd /opt/erp-api-health-monitor && python -m health_monitor endpoints.json --quiet >> /var/log/api-health.log 2>&1
```

## Docker

```bash
docker build -t erp-api-health-monitor .
docker run --rm -v "$PWD/endpoints.json:/app/endpoints.json:ro" erp-api-health-monitor
```

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests use fake transports and a local test HTTP server — they never call
real external endpoints.

## Limitations

- No authentication support yet (no API keys / bearer tokens / basic auth) —
  check public health endpoints, or extend `urllib_transport`.
- Checks are sequential, so a long endpoint list with generous timeouts can
  take a while; keep timeouts small for scheduled runs.
- No alerting built in on purpose: the exit code and JSON report are the
  integration points for n8n, cron mail, or your existing monitoring.
- Sample endpoints in `examples/` are fictional (`example.com`) and will
  report as down until you replace them with your own.

## License

MIT
