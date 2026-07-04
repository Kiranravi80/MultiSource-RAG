"""
Optional S3-compatible object storage fallback (Cloudflare R2 / Backblaze B2 /
Supabase Storage — all speak the S3 API) for large audio/video files that
would otherwise eat into the 512MB Atlas free tier.

Only used when OBJECT_STORE_PROVIDER is set in .env AND the file exceeds
LARGE_FILE_THRESHOLD_MB. Falls back to a clear error if not configured.
"""
import boto3
from ..config import settings


def _client():
    return boto3.client(
        "s3",
        endpoint_url=settings.r2_endpoint_url,
        aws_access_key_id=settings.r2_access_key,
        aws_secret_access_key=settings.r2_secret_key,
    )


def is_configured() -> bool:
    return bool(settings.object_store_provider and settings.r2_bucket and settings.r2_endpoint_url)


def save_bytes(key: str, content: bytes, content_type: str = None) -> str:
    if not is_configured():
        raise RuntimeError(
            "Object storage is not configured but this file exceeds "
            f"{settings.large_file_threshold_mb}MB. Set OBJECT_STORE_PROVIDER + "
            "R2_* (or B2_*) env vars, or reduce the file size."
        )
    client = _client()
    extra = {"ContentType": content_type} if content_type else {}
    client.put_object(Bucket=settings.r2_bucket, Key=key, Body=content, **extra)
    return f"objectstore://{settings.r2_bucket}/{key}"


def read_bytes(key: str) -> bytes:
    client = _client()
    obj = client.get_object(Bucket=settings.r2_bucket, Key=key)
    return obj["Body"].read()
