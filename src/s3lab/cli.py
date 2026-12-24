"""Command-line entry point and portable result serialization."""

import argparse
import csv
import json
from pathlib import Path

from s3lab.config import load_config, make_client
from s3lab.experiments import benchmark_storage, check_storage, safe_error

CSV_FIELDS = (
    "run_id", "started_at_utc", "operation", "size_bytes", "repeat",
    "duration_seconds", "mib_per_second", "sha256_verified",
    "status", "sdk_retry_attempts", "error_type", "error_code",
)


def write_json(path: str, result: dict) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: str, rows: list[dict]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Reproducible S3 compatibility and transfer experiments.")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="Check access, integrity and private/presigned GET.")
    benchmark = commands.add_parser("benchmark", help="Measure sequential PUT and full GET latencies.")
    for command in (check, benchmark):
        command.add_argument("--env-file", help="UTF-8 env file; existing environment variables take precedence.")
        command.add_argument("--output", required=True, help="Output JSON path.")
    check.add_argument("--create-bucket", action="store_true", help="Explicitly create the named bucket only if missing; never delete it.")
    check.add_argument("--url-expiry-seconds", type=int, default=60)
    benchmark.add_argument("--sizes-mib", type=int, nargs="+", default=[1, 8])
    benchmark.add_argument("--repeats", type=int, default=3)
    benchmark.add_argument("--csv", required=True, help="Output raw benchmark CSV path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        config = load_config(args.env_file)
        client = make_client(config)
        try:
            if args.command == "check":
                result = check_storage(client, config, args.create_bucket, args.url_expiry_seconds)
            else:
                result = benchmark_storage(client, config, args.sizes_mib, args.repeats)
        finally:
            client.close()
        write_json(args.output, result)
        if args.command == "benchmark":
            write_csv(args.csv, result["rows"])
        print(json.dumps({
            "status": result["status"], "experiment": args.command,
            "output": str(Path(args.output)),
            "cleanup_errors": len(result["cleanup"]["errors"]),
            **({"error": result["error"]} if "error" in result else {}),
        }, ensure_ascii=False))
        return 0 if result["status"] == "ok" else 1
    except ValueError as exc:
        print(json.dumps({"status": "failed", "error": {"type": "ConfigurationError", "message": str(exc)}}))
        return 2
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": safe_error(exc)}))
        return 2
