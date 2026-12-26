import base64
import io

from PIL import Image, UnidentifiedImageError

from ..DataController import CVFile, DataController, FileRejected

# Long enough edge that CV body text stays legible to a vision model.
MAX_EDGE_PX = 1600


class IMGController(DataController):
    def read_img_into_buffer(self, img: CVFile, max_edge: int = MAX_EDGE_PX, quality: int = 85) -> bytes:
        try:
            img_pil = Image.open(io.BytesIO(img.data))
            img_pil.load()
        except (UnidentifiedImageError, OSError) as e:
            raise FileRejected("The image could not be read.") from e
        if img_pil.mode not in ("RGB", "L"):
            img_pil = img_pil.convert("RGB")
        img_pil.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        img_pil.save(buffer, format="JPEG", quality=quality)
        return buffer.getvalue()

    def load_img_into_base64_4_llm(self, img: CVFile) -> str:
        return base64.b64encode(self.read_img_into_buffer(img)).decode("utf-8")
