"""Command line interface.

Exit codes (designed for cron, CI and n8n):
  0  every endpoint is up
  1  at least one endpoint is down
  2  config / usage error
"""
from __future__ import annotations

import argparse
import json
import sys

from .checker import ConfigError, load_endpoints, run_checks

EXIT_OK = 0
EXIT_DOWN = 1
EXIT_CONFIG = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="api-health",
        description="Check ERP / REST API endpoints and report up/down, status and latency.",
    )
    parser.add_argument("config", help="Path to a JSON config file (see examples/endpoints.json)")
    parser.add_argument("--json-out", metavar="PATH",
                        help="Also write the full report as JSON to PATH (for n8n / dashboards)")
    parser.add_argument("--quiet", action="store_true",
                        help="Print only down endpoints and the summary line")
    return parser


def format_report(report, quiet: bool = False) -> str:
    lines = []
    for result in report.results:
        if quiet and result.ok:
            continue
        if result.ok:
            lines.append(f"UP   {result.name:<24} status={result.status}  {result.latency_ms:.0f} ms  (attempts: {result.attempts})")
        else:
            lines.append(f"DOWN {result.name:<24} {result.error}  (attempts: {result.attempts})")
    data = report.to_dict()
    avg = data["avg_latency_ms"]
    lines.append(
        f"Summary: {report.up}/{len(report.results)} up, "
        f"{report.down} down" + (f", avg latency {avg} ms" if avg is not None else "")
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        endpoints = load_endpoints(args.config)
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    report = run_checks(endpoints)
    print(format_report(report, quiet=args.quiet))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(report.to_dict(), fh, indent=2)
    return EXIT_OK if report.all_ok else EXIT_DOWN


if __name__ == "__main__":
    raise SystemExit(main())
