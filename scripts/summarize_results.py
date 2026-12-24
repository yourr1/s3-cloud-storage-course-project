"""Validate successful benchmark runs and build a cross-provider summary."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from s3lab.experiments import MIB, summarize


PROVIDERS = ("openstack", "yandex")
FIELDS = (
    "provider",
    "runs",
    "size_mib",
    "operation",
    "samples",
    "latency_ms_mean",
    "latency_ms_p50",
    "latency_ms_p95",
    "aggregate_mib_per_second",
)


def load_provider(results_root: Path, provider: str) -> tuple[list[dict], int]:
    paths = sorted((results_root / provider).glob("run-*.json"))
    if not paths:
        raise ValueError(f"No main runs found for {provider}.")

    rows: list[dict] = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if data.get("status") != "ok":
            raise ValueError(f"Unsuccessful run: {path}")
        if data.get("cleanup", {}).get("errors"):
            raise ValueError(f"Cleanup errors in: {path}")
        for row in data.get("rows", []):
            if row.get("status") != "ok":
                raise ValueError(f"Failed operation in: {path}")
            if row.get("operation") == "GET" and row.get("sha256_verified") is not True:
                raise ValueError(f"Unverified GET in: {path}")
            rows.append(row)
    return rows, len(paths)


def build_summary(results_root: Path) -> list[dict]:
    output: list[dict] = []
    for provider in PROVIDERS:
        rows, runs = load_provider(results_root, provider)
        for item in summarize(rows):
            output.append(
                {
                    "provider": provider,
                    "runs": runs,
                    "size_mib": item["size_bytes"] / MIB,
                    "operation": item["operation"],
                    "samples": item["samples"],
                    "latency_ms_mean": item["latency_ms_mean"],
                    "latency_ms_p50": item["latency_ms_p50"],
                    "latency_ms_p95": item["latency_ms_p95"],
                    "aggregate_mib_per_second": item["aggregate_mib_per_second"],
                }
            )
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-root", type=Path, default=Path("results"))
    parser.add_argument("--csv", type=Path, default=Path("results/comparison.csv"))
    parser.add_argument("--json", type=Path, default=Path("results/comparison.json"))
    args = parser.parse_args()

    summary = build_summary(args.results_root)
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(summary)
    args.json.write_text(
        json.dumps({"schema_version": 1, "summary": summary}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"status": "ok", "groups": len(summary), "csv": str(args.csv), "json": str(args.json)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
