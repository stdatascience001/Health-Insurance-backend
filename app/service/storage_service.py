import boto3

from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import settings


# 1. Connects FastAPI to MinIO
def get_minio_client():
    """Create and return a MinIO S3-compatible client."""

    return boto3.client(
        "s3",
        endpoint_url=settings.MINIO_ENDPOINT_URL,
        aws_access_key_id=settings.MINIO_ACCESS_KEY,
        aws_secret_access_key=settings.MINIO_SECRET_KEY,
        region_name="us-east-1",
        config=Config(signature_version="s3v4"),
    )

# 2. Checks bucket availability
def ensure_bucket_exists():
    """Verify that the configured bucket exists."""

    client = get_minio_client()

    try:
        client.head_bucket(
            Bucket=settings.MINIO_BUCKET_NAME
        )
    except ClientError as exc:
        raise RuntimeError(
            f"MinIO bucket '{settings.MINIO_BUCKET_NAME}' "
            "is not accessible."
        ) from exc

# 3. Uploads an image
def upload_file_to_minio(
    file_obj,
    object_name: str,
    content_type: str,
):
    """Upload a file to the configured MinIO bucket."""

    client = get_minio_client()

    client.upload_fileobj(
        file_obj,
        settings.MINIO_BUCKET_NAME,
        object_name,
        ExtraArgs={
            "ContentType": content_type
        },
    )

    return object_name

# 4. Generates a temporary private download URL
def generate_presigned_download_url(
    object_name: str,
    expiration: int = 300,
):
    """Generate a temporary URL for private file access."""

    client = get_minio_client()

    return client.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": settings.MINIO_BUCKET_NAME,
            "Key": object_name,
        },
        ExpiresIn=expiration,
    )

# 5. Deletes an image
def delete_file_from_minio(object_name: str):
    """Delete a file from MinIO."""

    client = get_minio_client()

    client.delete_object(
        Bucket=settings.MINIO_BUCKET_NAME,
        Key=object_name,
    )
