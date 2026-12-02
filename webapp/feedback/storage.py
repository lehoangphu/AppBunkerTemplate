"""Private Azure Blob storage adapter for feedback media.

The adapter is intentionally optional at import time: pages and text-only feedback still render when
Azure's SDK or its credentials are absent. Blobs are never made public and are only read through the
admin-gated Flask route.
"""

from __future__ import annotations

import os

try:
    from azure.core.exceptions import AzureError
    from azure.storage.blob import BlobServiceClient, ContentSettings
except ImportError:  # pragma: no cover - exercised in minimal local installs
    AzureError = RuntimeError
    BlobServiceClient = None
    ContentSettings = None

MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
STORAGE_ERRORS = (AzureError, OSError, RuntimeError, ValueError)


def configured() -> bool:
    return bool(
        BlobServiceClient
        and os.environ.get("AZURE_BLOB_STORAGE_CONNECTION_STRING")
        and os.environ.get("AZURE_BLOB_STORAGE_CONTAINER", "feedback-media")
    )


def retention_days() -> int:
    try:
        return max(1, min(365, int(os.environ.get("FEEDBACK_MEDIA_RETENTION_DAYS", "30"))))
    except ValueError:
        return 30


def _client():
    if not configured():
        raise RuntimeError("feedback media storage is not configured")
    return BlobServiceClient.from_connection_string(os.environ["AZURE_BLOB_STORAGE_CONNECTION_STRING"])


def upload(blob_name: str, data: bytes, content_type: str) -> None:
    """Upload one bounded blob to the configured private container."""
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise ValueError("media is too large")
    service = _client()
    try:
        container = service.get_container_client(os.environ.get("AZURE_BLOB_STORAGE_CONTAINER", "feedback-media"))
        blob = container.get_blob_client(blob_name)
        blob.upload_blob(
            data,
            overwrite=False,
            content_settings=ContentSettings(content_type=content_type),
        )
    finally:
        service.close()


def delete(blob_name: str) -> None:
    """Delete a private blob during cleanup after a failed submission."""
    service = _client()
    try:
        container = service.get_container_client(os.environ.get("AZURE_BLOB_STORAGE_CONTAINER", "feedback-media"))
        container.delete_blob(blob_name, delete_snapshots="include")
    finally:
        service.close()


def download(blob_name: str) -> tuple[bytes, str]:
    """Download a private blob, enforcing a response-size ceiling."""
    service = _client()
    try:
        container = service.get_container_client(os.environ.get("AZURE_BLOB_STORAGE_CONTAINER", "feedback-media"))
        blob = container.get_blob_client(blob_name)
        props = blob.get_blob_properties()
        if props.size is not None and props.size > MAX_DOWNLOAD_BYTES:
            raise ValueError("media is too large")
        payload = blob.download_blob(max_concurrency=1).readall()
        if len(payload) > MAX_DOWNLOAD_BYTES:
            raise ValueError("media is too large")
        content_type = (props.content_settings.content_type if props.content_settings else None) or "application/octet-stream"
        return payload, content_type
    finally:
        service.close()
