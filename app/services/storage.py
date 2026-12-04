from functools import partial
from urllib.parse import quote

import anyio
import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings


class StorageError(Exception):
    pass


def _client():
    return boto3.client(
        "s3",
        endpoint_url=settings.AWS_ENDPOINT_URL_S3,
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )


async def put_object(key: str, body: bytes, content_type: str) -> None:
    try:
        await anyio.to_thread.run_sync(
            partial(
                _client().put_object,
                Bucket=settings.S3_BUCKET,
                Key=key,
                Body=body,
                ContentType=content_type,
            )
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageError("Could not store the uploaded file.") from exc


async def get_object_url(key: str, filename: str, content_type: str) -> str:
    safe_filename = quote(filename.replace("\r", "").replace("\n", ""), safe="")
    try:
        return await anyio.to_thread.run_sync(
            partial(
                _client().generate_presigned_url,
                "get_object",
                Params={
                    "Bucket": settings.S3_BUCKET,
                    "Key": key,
                    "ResponseContentType": content_type,
                    "ResponseContentDisposition": (
                        f"inline; filename*=UTF-8''{safe_filename}"
                    ),
                },
                ExpiresIn=60,
            )
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageError("Could not create a secure file link.") from exc


async def delete_object(key: str) -> None:
    try:
        await anyio.to_thread.run_sync(
            partial(
                _client().delete_object,
                Bucket=settings.S3_BUCKET,
                Key=key,
            )
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageError("Could not delete the stored file.") from exc
