"""Private document storage abstraction supporting Local Development and Azure Blob Storage."""

from abc import ABC, abstractmethod
from pathlib import Path
from app.core.config import get_settings
from app.core.security import resolve_confined_path, sanitize_filename


class StorageBackend(ABC):
    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str) -> str: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...


class LocalPrivateStorage(StorageBackend):
    def __init__(self, base_dir: str) -> None:
        self.base_dir = base_dir
        Path(base_dir).mkdir(parents=True, exist_ok=True)

    def save(self, key: str, data: bytes, content_type: str) -> str:
        safe_name = sanitize_filename(key)
        target = resolve_confined_path(self.base_dir, safe_name)
        target.write_bytes(data)
        return safe_name

    def delete(self, key: str) -> None:
        safe_name = sanitize_filename(key)
        target = resolve_confined_path(self.base_dir, safe_name)
        if target.exists():
            target.unlink()


class AzureBlobStorage(StorageBackend):
    def __init__(self, connection_string: str, container: str) -> None:
        if not connection_string:
            raise RuntimeError("AZURE_STORAGE_CONNECTION_STRING is not configured.")
        from azure.storage.blob import BlobServiceClient  # type: ignore
        self._client = BlobServiceClient.from_connection_string(connection_string)
        self._container = self._client.get_container_client(container)

    def save(self, key: str, data: bytes, content_type: str) -> str:
        safe_name = sanitize_filename(key)
        blob = self._container.get_blob_client(safe_name)
        blob.upload_blob(data, overwrite=True, content_type=content_type)
        return safe_name

    def delete(self, key: str) -> None:
        safe_name = sanitize_filename(key)
        blob = self._container.get_blob_client(safe_name)
        blob.delete_blob()


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.storage_provider == "azure_blob" and settings.azure_storage_connection_string:
        return AzureBlobStorage(settings.azure_storage_connection_string, settings.azure_storage_container)
    return LocalPrivateStorage(settings.local_storage_path)
