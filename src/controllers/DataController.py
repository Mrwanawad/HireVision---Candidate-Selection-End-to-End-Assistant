from dataclasses import dataclass
from typing import Literal

from config.config import get_settings

DataType = Literal["img", "doc"]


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
    def get_data_type(self, content_type: str | None) -> DataType | None:
        settings = get_settings()
        if content_type in settings.IMAGES_ALLOWED_TYPES:
            return "img"
        if content_type in settings.FILE_ALLOWED_TYPES:
            return "doc"
        return None
