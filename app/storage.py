import mimetypes
from pathlib import Path
from typing import Any, Dict, Optional, Union

from app.config.config import settings
from app.config.logging import logger

# Common MIME types for files scraped from RBI
MIME_TYPES = {
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
    ".csv": "text/csv; charset=utf-8",
    ".json": "application/json",
    ".pdf": "application/pdf",
}


class StorageService:
    """
    Neon / S3-compatible Object Storage Service for raw and processed economic data.

    Uploads and downloads files using S3-compatible object storage when configured
    (e.g., Neon Object Storage), with automatic local disk caching and fallback
    under data/raw and data/processed.
    """

    def __init__(
        self,
        s3_endpoint_url: Optional[str] = None,
        s3_access_key_id: Optional[str] = None,
        s3_secret_access_key: Optional[str] = None,
        s3_region: Optional[str] = None,
        raw_bucket: Optional[str] = None,
        processed_bucket: Optional[str] = None,
        raw_base_dir: Optional[Union[str, Path]] = None,
        processed_base_dir: Optional[Union[str, Path]] = None,
    ):
        self.s3_endpoint_url = (
            s3_endpoint_url.rstrip("/")
            if s3_endpoint_url is not None
            else (settings.S3_ENDPOINT_URL or "").rstrip("/")
        )
        self.s3_access_key_id = (
            s3_access_key_id if s3_access_key_id is not None else (settings.S3_ACCESS_KEY_ID or "")
        )
        self.s3_secret_access_key = (
            s3_secret_access_key
            if s3_secret_access_key is not None
            else (settings.S3_SECRET_ACCESS_KEY or "")
        )
        self.s3_region = s3_region or settings.S3_REGION
        self.raw_bucket = raw_bucket or settings.STORAGE_BUCKET_RAW
        self.processed_bucket = processed_bucket or settings.STORAGE_BUCKET_PROCESSED
        self.raw_base_dir = Path(raw_base_dir or settings.RAW_DATA_DIR)
        self.processed_base_dir = Path(processed_base_dir or settings.PROCESSED_DATA_DIR)

    @property
    def is_cloud_enabled(self) -> bool:
        """True if S3-compatible object storage credentials are configured."""
        return bool(
            self.s3_endpoint_url
            and self.s3_access_key_id
            and self.s3_secret_access_key
            and "[endpoint]" not in self.s3_endpoint_url
        )

    def _get_target(self, bucket_type: str) -> tuple[str, Path]:
        """Returns the (bucket_name, local_folder) for 'raw' or 'processed' data."""
        if bucket_type == "processed":
            return self.processed_bucket, self.processed_base_dir
        return self.raw_bucket, self.raw_base_dir

    def _get_s3_client(self):
        """Lazily creates an S3-compatible client (requires boto3)."""
        import boto3

        return boto3.client(
            "s3",
            endpoint_url=self.s3_endpoint_url,
            aws_access_key_id=self.s3_access_key_id,
            aws_secret_access_key=self.s3_secret_access_key,
            region_name=self.s3_region,
        )

    def upload_file(
        self,
        content: Union[bytes, str, Path],
        destination_rel_path: str,
        bucket_type: str = "raw",
        content_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Saves a file locally, and uploads to S3-compatible Object Storage if configured.
        """
        destination_rel_path = destination_rel_path.lstrip("/")
        bucket, base_dir = self._get_target(bucket_type)

        # 1. Normalize content to bytes
        if isinstance(content, Path):
            data_bytes = content.read_bytes()
        elif isinstance(content, str):
            data_bytes = content.encode("utf-8")
        else:
            data_bytes = content

        # 2. Always save a local copy on disk
        local_dest = base_dir / destination_rel_path
        local_dest.parent.mkdir(parents=True, exist_ok=True)
        local_dest.write_bytes(data_bytes)

        # 3. If cloud object storage is enabled, upload to S3 bucket
        if self.is_cloud_enabled:
            mime = (
                content_type
                or MIME_TYPES.get(local_dest.suffix.lower())
                or mimetypes.guess_type(destination_rel_path)[0]
                or "application/octet-stream"
            )
            try:
                client = self._get_s3_client()
                client.put_object(
                    Bucket=bucket,
                    Key=destination_rel_path,
                    Body=data_bytes,
                    ContentType=mime,
                )
                object_url = f"{self.s3_endpoint_url}/{bucket}/{destination_rel_path}"
                logger.info(f"Saved file to Object Storage: {bucket}/{destination_rel_path}")
                return {
                    "storage_type": "s3",
                    "bucket": bucket,
                    "path": destination_rel_path,
                    "url": object_url,
                    "size_bytes": len(data_bytes),
                    "local_path": str(local_dest),
                }
            except Exception as exc:
                logger.warning(f"Cloud upload failed ({exc}), using local copy: {local_dest}")

        # Default local return
        return {
            "storage_type": "local",
            "bucket": bucket,
            "path": destination_rel_path,
            "url": None,
            "size_bytes": len(data_bytes),
            "local_path": str(local_dest),
        }

    def download_file(self, rel_path: str, bucket_type: str = "raw") -> bytes:
        """
        Reads a file. Tries S3-compatible Object Storage first if enabled, then local disk.
        """
        rel_path = rel_path.lstrip("/")
        bucket, base_dir = self._get_target(bucket_type)
        local_file = base_dir / rel_path

        if self.is_cloud_enabled:
            try:
                client = self._get_s3_client()
                obj = client.get_object(Bucket=bucket, Key=rel_path)
                return obj["Body"].read()
            except Exception as exc:
                logger.warning(f"Cloud download failed ({exc}), trying local disk.")

        if local_file.exists():
            return local_file.read_bytes()

        raise FileNotFoundError(f"File not found in cloud storage or local disk: {rel_path}")

    def get_public_url(self, rel_path: str, bucket_type: str = "raw") -> Optional[str]:
        """Returns the object URL if cloud storage is configured."""
        if not self.is_cloud_enabled:
            return None
        bucket, _ = self._get_target(bucket_type)
        return f"{self.s3_endpoint_url}/{bucket}/{rel_path.lstrip('/')}"


# Default singleton instance
storage_service = StorageService()
