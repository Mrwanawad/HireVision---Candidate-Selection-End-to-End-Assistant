import base64
import io

from PIL import Image

from ..DataController import CVFile, DataController


class IMGController(DataController):
    def read_img_into_buffer(self, img: CVFile, img_size=(256, 256), quality: int = 85) -> bytes:
        img_pil = Image.open(io.BytesIO(img.data))
        if img_pil.mode in ("RGBA", "P"):
            img_pil = img_pil.convert("RGB")
        img_pil.thumbnail(img_size, Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        img_pil.save(buffer, format="JPEG", quality=quality)
        return buffer.getvalue()

    def load_img_into_base64_4_llm(self, img: CVFile) -> str:
        return base64.b64encode(self.read_img_into_buffer(img)).decode("utf-8")
