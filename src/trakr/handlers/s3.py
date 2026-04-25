def parse_s3_path(path: str) -> tuple[str, str]:
    """Parse s3://bucket/key into (bucket, key)."""
    without_prefix = path[5:]  # strip "s3://"
    bucket, _, key = without_prefix.partition("/")
    return bucket, key


def get_artifact_info(path: str) -> dict:
    """Fetch S3 object metadata (etag, size, last_modified)."""
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError(
            "boto3 is required for S3 support. Install with: pip install trakr[s3]"
        ) from exc

    bucket, key = parse_s3_path(path)
    client = boto3.client("s3")
    response = client.head_object(Bucket=bucket, Key=key)

    return {
        "etag": response["ETag"].strip('"'),
        "size": response["ContentLength"],
        "last_modified": response["LastModified"].isoformat(),
    }
