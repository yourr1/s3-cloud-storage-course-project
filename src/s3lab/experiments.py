"""Experiments that only remove the isolated objects created by that run."""

from datetime import datetime, timezone
from hashlib import sha256
import platform
import secrets
from statistics import mean
from time import perf_counter
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
from uuid import uuid4

import boto3
import botocore
from botocore.exceptions import ClientError

from s3lab import __version__
from s3lab.config import StorageConfig

MIB = 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def safe_error(exc: Exception) -> dict:
    """Avoid exception messages, which can contain credentials or signed URLs."""
    result = {"type": type(exc).__name__}
    if isinstance(exc, ClientError):
        result["code"] = str(exc.response.get("Error", {}).get("Code", "Unknown"))
        result["http_status"] = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return result


def base_result(config: StorageConfig, experiment: str) -> dict:
    return {
        "schema_version": 1,
        "experiment": experiment,
        "run_id": str(uuid4()),
        "started_at_utc": utc_now(),
        "endpoint_url": config.endpoint_url,
        "bucket": config.bucket,
        "region": config.region,
        "environment": {
            "s3lab": __version__,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "boto3": boto3.__version__,
            "botocore": botocore.__version__,
            "addressing_style": "path",
            "signature_version": "s3v4",
            "sdk_total_max_attempts": 2,
        },
        "status": "ok",
        "cleanup": {"attempted": 0, "deleted": 0, "errors": []},
    }


def ensure_bucket(client, config: StorageConfig, create: bool) -> bool:
    try:
        client.head_bucket(Bucket=config.bucket)
        return False
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        # A 403 never proves that a bucket is missing.
        if not create or code not in ("404", "NoSuchBucket", "NotFound"):
            raise
    kwargs = {"Bucket": config.bucket}
    if config.region != "us-east-1":
        kwargs["CreateBucketConfiguration"] = {"LocationConstraint": config.region}
    client.create_bucket(**kwargs)
    return True


def cleanup_objects(client, bucket: str, keys: list[str], result: dict) -> None:
    for key in keys:
        result["cleanup"]["attempted"] += 1
        try:
            client.delete_object(Bucket=bucket, Key=key)
            result["cleanup"]["deleted"] += 1
        except Exception as exc:
            result["cleanup"]["errors"].append({"key": key, **safe_error(exc)})
            result["status"] = "failed"
    result["finished_at_utc"] = utc_now()


def read_object(client, bucket: str, key: str) -> bytes:
    return read_object_with_metadata(client, bucket, key)[0]


def read_object_with_metadata(client, bucket: str, key: str) -> tuple[bytes, int]:
    response = client.get_object(Bucket=bucket, Key=key)
    body = response["Body"]
    try:
        return body.read(), response.get("ResponseMetadata", {}).get("RetryAttempts", 0)
    finally:
        body.close()


def http_fetch(url: str, max_bytes: int) -> tuple[int, bytes]:
    # No automatic credential injection; these requests test the URL itself.
    request = Request(url, method="GET")
    try:
        with urlopen(request, timeout=15) as response:
            return response.status, response.read(max_bytes + 1)
    except HTTPError as exc:
        try:
            return exc.code, b""
        finally:
            exc.close()


def check_storage(client, config: StorageConfig, create_bucket: bool = False, expiry_seconds: int = 60) -> dict:
    if not 1 <= expiry_seconds <= 3600:
        raise ValueError("URL expiry must be between 1 and 3600 seconds.")
    result = base_result(config, "check")
    result["checks"] = []
    result["created_bucket"] = False
    result["presigned_url_expiry_seconds"] = expiry_seconds
    result["expiry_test"] = "Expiry is configured; expiration over time is not tested."
    keys: list[str] = []

    def record(name: str, passed: bool, **details) -> None:
        result["checks"].append({"name": name, "passed": passed, **details})
        if not passed:
            result["status"] = "failed"

    try:
        result["created_bucket"] = ensure_bucket(client, config, create_bucket)
        record("bucket_access", True)
        key = f"s3lab/check/{result['run_id']}/payload.bin"
        payload = secrets.token_bytes(1024)
        digest = sha256(payload).hexdigest()
        # Register before PUT so cleanup also covers an ambiguous PUT timeout.
        keys.append(key)
        client.put_object(Bucket=config.bucket, Key=key, Body=payload, ContentType="application/octet-stream")
        record("put_object", True)
        metadata = client.head_object(Bucket=config.bucket, Key=key)
        record("head_object", metadata["ContentLength"] == len(payload), content_length=metadata["ContentLength"])
        received = read_object(client, config.bucket, key)
        record("get_sha256", sha256(received).hexdigest() == digest, size_bytes=len(received), sha256=digest)
        listing = client.list_objects_v2(Bucket=config.bucket, Prefix=f"s3lab/check/{result['run_id']}/")
        record("list_object_prefix", key in [entry["Key"] for entry in listing.get("Contents", [])])
        signed_url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": config.bucket, "Key": key},
            ExpiresIn=expiry_seconds,
        )
        parsed = urlsplit(signed_url)
        anonymous_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
        anonymous_status, _ = http_fetch(anonymous_url, len(payload))
        record("anonymous_get_denied", anonymous_status in (401, 403), http_status=anonymous_status)
        signed_status, signed_payload = http_fetch(signed_url, len(payload))
        record(
            "presigned_get_sha256",
            signed_status == 200 and sha256(signed_payload).hexdigest() == digest,
            http_status=signed_status,
            size_bytes=len(signed_payload),
        )
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = safe_error(exc)
    finally:
        cleanup_objects(client, config.bucket, keys, result)
        if keys and not result["cleanup"]["errors"]:
            try:
                client.head_object(Bucket=config.bucket, Key=keys[0])
                record("delete_object_confirmed", False, reason="Object still exists after DELETE.")
            except ClientError as exc:
                code = str(exc.response.get("Error", {}).get("Code", ""))
                status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                record("delete_object_confirmed", status == 404 and code in ("404", "NotFound", "NoSuchKey"), http_status=status)
            except Exception as exc:
                record("delete_object_confirmed", False, error=safe_error(exc))
        result["finished_at_utc"] = utc_now()
    return result


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def summarize(rows: list[dict]) -> list[dict]:
    output = []
    groups = sorted({(row["size_bytes"], row["operation"]) for row in rows})
    for size_bytes, operation in groups:
        selected = [row for row in rows if row["size_bytes"] == size_bytes and row["operation"] == operation]
        durations = [row["duration_seconds"] for row in selected]
        total_seconds = sum(durations)
        output.append({
            "size_bytes": size_bytes,
            "operation": operation,
            "samples": len(selected),
            "latency_ms_mean": mean(durations) * 1000,
            "latency_ms_p50": percentile(durations, 0.50) * 1000,
            "latency_ms_p95": percentile(durations, 0.95) * 1000,
            "aggregate_mib_per_second": sum(row["size_bytes"] for row in selected) / MIB / total_seconds,
        })
    return output


def benchmark_storage(client, config: StorageConfig, sizes_mib: list[int], repeats: int) -> dict:
    if not sizes_mib or len(sizes_mib) > 8 or any(size < 1 or size > 64 for size in sizes_mib):
        raise ValueError("Choose between 1 and 8 sizes, each from 1 to 64 MiB.")
    if len(set(sizes_mib)) != len(sizes_mib):
        raise ValueError("Object sizes must not be repeated.")
    if not 1 <= repeats <= 20:
        raise ValueError("Repeats must be between 1 and 20.")
    if sum(sizes_mib) * repeats > 512:
        raise ValueError("Total PUT payload must not exceed 512 MiB per run.")
    result = base_result(config, "benchmark")
    result["parameters"] = {"sizes_mib": sizes_mib, "repeats": repeats, "parallelism": 1}
    result["measurement"] = {
        "latency": "PUT call or GET call plus full response-body read; includes SDK retries; excludes payload generation, SHA256 and cleanup.",
        "throughput": "Total successful payload MiB divided by summed operation seconds, separately for PUT and GET.",
        "percentiles": "Linear interpolation on observed samples; small samples are descriptive only.",
        "cache": "Each GET immediately follows its PUT; cache effects are not controlled.",
        "transport": urlsplit(config.endpoint_url).scheme,
    }
    result["rows"] = []
    result["summary"] = []
    keys: list[str] = []

    def measured(operation, size_mib, repeat, function):
        row = {
            "run_id": result["run_id"], "started_at_utc": utc_now(),
            "operation": operation, "size_bytes": size_mib * MIB, "repeat": repeat,
            "duration_seconds": None, "mib_per_second": None,
            "sha256_verified": None, "status": "failed", "sdk_retry_attempts": None,
            "error_type": None, "error_code": None,
        }
        started = perf_counter()
        try:
            value = function()
            row["duration_seconds"] = max(perf_counter() - started, 1e-12)
            row["mib_per_second"] = size_mib / row["duration_seconds"]
            row["status"] = "ok"
            return row, value
        except Exception as exc:
            row["duration_seconds"] = max(perf_counter() - started, 1e-12)
            details = safe_error(exc)
            row["error_type"] = details["type"]
            row["error_code"] = details.get("code")
            raise
        finally:
            result["rows"].append(row)

    try:
        ensure_bucket(client, config, create=False)
        for size_mib in sizes_mib:
            payload = secrets.token_bytes(size_mib * MIB)
            expected_digest = sha256(payload).hexdigest()
            for repeat in range(1, repeats + 1):
                key = f"s3lab/benchmark/{result['run_id']}/{size_mib}mib-{repeat}.bin"
                keys.append(key)
                put_row, put_response = measured("PUT", size_mib, repeat, lambda: client.put_object(
                    Bucket=config.bucket, Key=key, Body=payload, ContentType="application/octet-stream"))
                put_row["sdk_retry_attempts"] = put_response.get("ResponseMetadata", {}).get("RetryAttempts", 0)
                get_row, (received, retries) = measured("GET", size_mib, repeat, lambda: read_object_with_metadata(client, config.bucket, key))
                get_row["sdk_retry_attempts"] = retries
                verified = len(received) == len(payload) and sha256(received).hexdigest() == expected_digest
                get_row["sha256_verified"] = verified
                if not verified:
                    get_row["status"] = "failed"
                    get_row["error_type"] = "IntegrityError"
                    raise ValueError("Downloaded object failed SHA256 verification.")
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = safe_error(exc)
    finally:
        # Failed integrity samples remain in raw rows but are excluded from throughput.
        successful_rows = [row for row in result["rows"] if row["status"] == "ok" and row["sha256_verified"] is not False]
        result["summary"] = summarize(successful_rows)
        cleanup_objects(client, config.bucket, keys, result)
    return result
