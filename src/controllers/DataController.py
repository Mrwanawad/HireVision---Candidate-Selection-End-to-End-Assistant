from dataclasses import dataclass
from pathlib import PurePath
from typing import Literal

from config.config import get_settings

DataType = Literal["img", "doc"]

# Browsers and OSes disagree on MIME types (e.g. .docx as application/octet-stream),
# so the extension is the fallback when the declared type is unknown.
EXTENSION_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


class FileRejected(ValueError):
    """The upload is empty, too large, of an unsupported type, or unreadable."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CVFile:
    """A framework-free uploaded file. FastAPI and Streamlit both convert to this."""

    name: str
    content_type: str
    data: bytes

    @property
    def size_mb(self) -> float:
        return len(self.data) / (1024 * 1024)


class DataController:
    def resolve_content_type(self, cv: CVFile) -> str:
        settings = get_settings()
        allowed = settings.IMAGES_ALLOWED_TYPES + settings.FILE_ALLOWED_TYPES
        if cv.content_type in allowed:
            return cv.content_type
        return EXTENSION_TYPES.get(PurePath(cv.name).suffix.lower(), cv.content_type or "")

    def get_data_type(self, content_type: str | None) -> DataType | None:
        settings = get_settings()
        if content_type in settings.IMAGES_ALLOWED_TYPES:
            return "img"
        if content_type in settings.FILE_ALLOWED_TYPES:
            return "doc"
        return None

    def validate(self, cv: CVFile) -> tuple[DataType, str]:
        """Return (kind, content_type) or raise FileRejected. Never returns a falsy-looking error."""
        settings = get_settings()
        content_type = self.resolve_content_type(cv)
        kind = self.get_data_type(content_type)
        if kind is None:
            allowed = ", ".join(sorted(EXTENSION_TYPES))
            raise FileRejected(f"Unsupported file type '{cv.content_type or cv.name}'. Allowed: {allowed}.", 415)
        if not cv.data:
            raise FileRejected("The file is empty.")
        limit = settings.IMAGE_MAX_SIZE if kind == "img" else settings.FILE_MAX_SIZE
        if cv.size_mb > limit:
            raise FileRejected(f"File is {cv.size_mb:.1f} MB; the limit is {limit} MB.", 413)
        return kind, content_type
