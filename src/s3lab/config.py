"""Explicit configuration without the AWS credential fallback chain."""

from dataclasses import dataclass, field
from os import environ
from pathlib import Path
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from dotenv import load_dotenv


@dataclass(frozen=True)
class StorageConfig:
    endpoint_url: str
    bucket: str
    region: str
    access_key_id: str = field(repr=False)
    secret_access_key: str = field(repr=False)
    session_token: str | None = field(default=None, repr=False)


def load_config(env_file: str | None = None) -> StorageConfig:
    if env_file:
        path = Path(env_file)
        if not path.is_file():
            raise ValueError("The specified env file does not exist.")
        # Real environment variables take precedence over a file.
        load_dotenv(path, override=False, encoding="utf-8-sig")
    required = ("S3_ENDPOINT_URL", "S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY")
    missing = [name for name in required if not environ.get(name, "").strip()]
    if missing:
        raise ValueError("Missing environment variables: " + ", ".join(missing))
    endpoint = environ["S3_ENDPOINT_URL"].strip().rstrip("/")
    parsed = urlsplit(endpoint)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("S3_ENDPOINT_URL must be an http or https URL.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("S3_ENDPOINT_URL must not contain credentials, a query or a fragment.")
    bucket = environ["S3_BUCKET"].strip()
    if "/" in bucket or "\\" in bucket:
        raise ValueError("S3_BUCKET must be a bucket name, without a path.")
    region = environ.get("S3_REGION", "us-east-1").strip()
    if not region:
        raise ValueError("S3_REGION must not be empty.")
    return StorageConfig(
        endpoint_url=endpoint,
        bucket=bucket,
        region=region,
        access_key_id=environ["S3_ACCESS_KEY_ID"].strip(),
        secret_access_key=environ["S3_SECRET_ACCESS_KEY"].strip(),
        session_token=environ.get("S3_SESSION_TOKEN") or None,
    )


def make_client(config: StorageConfig):
    return boto3.client(
        "s3",
        endpoint_url=config.endpoint_url,
        region_name=config.region,
        aws_access_key_id=config.access_key_id,
        aws_secret_access_key=config.secret_access_key,
        aws_session_token=config.session_token,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=30,
            retries={"mode": "standard", "total_max_attempts": 2},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )
