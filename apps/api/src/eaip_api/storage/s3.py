"""S3-compatible storage client (SeaweedFS path-style)."""

from __future__ import annotations

from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from eaip_api.settings import Settings, get_settings


class S3Storage:
    """Thin boto3 wrapper against SeaweedFS / S3 with path-style addressing."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.bucket = self.settings.s3_bucket
        self.client: Any = boto3.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint,
            aws_access_key_id=self.settings.s3_access_key,
            aws_secret_access_key=self.settings.s3_secret_key,
            region_name=self.settings.s3_region,
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
        )

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.client.create_bucket(Bucket=self.bucket)

    def upload_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return f"s3://{self.bucket}/{key}"

    def delete_object(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def get_bytes(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        body = response["Body"].read()
        return bytes(body)

    def get_object(self, key: str) -> tuple[bytes, str | None]:
        """Return object bytes and ContentType (if present)."""
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        body = bytes(response["Body"].read())
        content_type = response.get("ContentType")
        return body, content_type if isinstance(content_type, str) else None

    @staticmethod
    def key_from_uri(s3_uri: str) -> str:
        without_scheme = s3_uri.removeprefix("s3://")
        parts = without_scheme.split("/", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid s3 uri: {s3_uri}")
        return parts[1]

    @staticmethod
    def filename_from_uri(s3_uri: str) -> str:
        key = S3Storage.key_from_uri(s3_uri)
        name = key.rsplit("/", 1)[-1]
        return name or "document"
