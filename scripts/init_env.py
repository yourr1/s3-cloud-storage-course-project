"""Create local-only lab credentials without overwriting existing configuration."""
from pathlib import Path
import secrets


def main():
    root = Path(__file__).resolve().parents[1]
    destination = root / ".env"
    access = "s3lab-" + secrets.token_hex(8)
    secret = secrets.token_urlsafe(32)
    content = (
        f"SEAWEED_ACCESS_KEY={access}\nSEAWEED_SECRET_KEY={secret}\n"
        "SEAWEED_BUCKET=s3lab\nS3_BIND_ADDRESS=127.0.0.1\nS3_PORT=8333\n"
        "S3_ENDPOINT_URL=http://127.0.0.1:8333\n"
        f"S3_ACCESS_KEY_ID={access}\nS3_SECRET_ACCESS_KEY={secret}\n"
        "S3_BUCKET=s3lab\nS3_REGION=us-east-1\n"
    )
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    except FileExistsError:
        print("Existing .env kept unchanged.")
    else:
        print("Created .env with random local credentials. Values are not printed.")


if __name__ == "__main__":
    main()
