import mimetypes
from pathlib import Path
from typing import Any, Dict, Optional, Union
import httpx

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
    Supabase Storage Service for raw and processed economic data.
    
    Uploads and downloads files directly from Supabase Storage buckets
    ('rbi-raw-data' and 'rbi-processed-data'). Caches files locally
    for rapid parser execution.
    """

    def __init__(
        self,
        supabase_url: Optional[str] = None,
        supabase_key: Optional[str] = None,
        raw_bucket: Optional[str] = None,
        processed_bucket: Optional[str] = None,
        raw_base_dir: Optional[Union[str, Path]] = None,
        processed_base_dir: Optional[Union[str, Path]] = None,
    ):
        if supabase_url is not None:
            self.supabase_url = supabase_url.rstrip("/")
        else:
            self.supabase_url = (settings.SUPABASE_URL or "").rstrip("/")

        if supabase_key is not None:
            self.supabase_key = supabase_key
        else:
            self.supabase_key = (
                settings.SUPABASE_SERVICE_ROLE_KEY
                or settings.SUPABASE_KEY
                or ""
            )
        self.raw_bucket = raw_bucket or settings.SUPABASE_STORAGE_BUCKET_RAW
        self.processed_bucket = processed_bucket or settings.SUPABASE_STORAGE_BUCKET_PROCESSED
        self.raw_base_dir = Path(raw_base_dir or settings.RAW_DATA_DIR)
        self.processed_base_dir = Path(processed_base_dir or settings.PROCESSED_DATA_DIR)

    @property
    def is_cloud_enabled(self) -> bool:
        """True if real Supabase credentials are configured."""
        return bool(
            self.supabase_url
            and self.supabase_key
            and "[project-ref]" not in self.supabase_url
        )

    def _get_target(self, bucket_type: str) -> tuple[str, Path]:
        """Returns the (bucket_name, local_folder) for 'raw' or 'processed' data."""
        if bucket_type == "processed":
            return self.processed_bucket, self.processed_base_dir
        return self.raw_bucket, self.raw_base_dir

    def upload_file(
        self,
        content: Union[bytes, str, Path],
        destination_rel_path: str,
        bucket_type: str = "raw",
        content_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Saves a file locally, and uploads to Supabase if configured.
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

        # 3. If Supabase is enabled, upload to cloud bucket
        if self.is_cloud_enabled:
            mime = content_type or MIME_TYPES.get(local_dest.suffix.lower()) or mimetypes.guess_type(destination_rel_path)[0] or "application/octet-stream"
            url = f"{self.supabase_url}/storage/v1/object/{bucket}/{destination_rel_path}"
            headers = {
                "Authorization": f"Bearer {self.supabase_key}",
                "apiKey": self.supabase_key,
                "Content-Type": mime,
                "x-upsert": "true",
            }
            try:
                with httpx.Client(timeout=30.0) as client:
                    resp = client.post(url, content=data_bytes, headers=headers)
                    if resp.is_success:
                        public_url = f"{self.supabase_url}/storage/v1/object/public/{bucket}/{destination_rel_path}"
                        logger.info(f"Saved file to Supabase: {bucket}/{destination_rel_path}")
                        return {
                            "storage_type": "supabase",
                            "bucket": bucket,
                            "path": destination_rel_path,
                            "url": public_url,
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
        Reads a file. Tries Supabase first if enabled, then falls back to local disk.
        """
        rel_path = rel_path.lstrip("/")
        bucket, base_dir = self._get_target(bucket_type)
        local_file = base_dir / rel_path

        # Try cloud download if enabled
        if self.is_cloud_enabled:
            url = f"{self.supabase_url}/storage/v1/object/authenticated/{bucket}/{rel_path}"
            headers = {"Authorization": f"Bearer {self.supabase_key}", "apiKey": self.supabase_key}
            try:
                with httpx.Client(timeout=30.0) as client:
                    resp = client.get(url, headers=headers)
                    if resp.is_success:
                        return resp.content
            except Exception as exc:
                logger.warning(f"Cloud download failed ({exc}), trying local disk.")

        # Local disk fallback
        if local_file.exists():
            return local_file.read_bytes()

        raise FileNotFoundError(f"File not found in cloud storage or local disk: {rel_path}")

    def get_public_url(self, rel_path: str, bucket_type: str = "raw") -> Optional[str]:
        """Returns the public web URL if cloud storage is configured."""
        if not self.is_cloud_enabled:
            return None
        bucket, _ = self._get_target(bucket_type)
        return f"{self.supabase_url}/storage/v1/object/public/{bucket}/{rel_path.lstrip('/')}"


# Default singleton instance
storage_service = StorageService()
