import io
import re
from dataclasses import dataclass, field

import docx
import fitz

from ..DataController import CVFile, DataController, FileRejected

PDF = "application/pdf"
TXT = "text/plain"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Below this many characters a PDF is treated as scanned and sent to the model as an image.
MIN_TEXT_CHARS = 50
# Text a human reader cannot see: near-white, microscopic, or off the page.
NEAR_WHITE = 235
MIN_VISIBLE_PT = 3.0


@dataclass
class Extracted:
    text: str  # what a human reader sees; this is all the model gets
    hidden: list[str] = field(default_factory=list)  # invisible text that was removed


def _is_light(rgb: tuple[int, int, int]) -> bool:
    return all(c >= NEAR_WHITE for c in rgb)


class DocController(DataController):
    def clean_processed_text(self, doc_text: str) -> str:
        doc_text = re.sub(r"[ \t]+", " ", doc_text)
        doc_text = re.sub(r"\n\s*\n\s*\n+", "\n\n", doc_text)
        return doc_text.strip()

    def _pdf(self, data: bytes) -> Extracted:
        visible_lines, hidden = [], []
        with fitz.open(stream=data, filetype="pdf") as pdf:
            for page in pdf:
                page_rect = page.rect
                # Light text is only hidden if nothing dark is drawn behind it (white-on-navy headers are fine).
                dark_fills = [
                    d["rect"] for d in page.get_drawings()
                    if d.get("fill") and not _is_light(tuple(int(c * 255) for c in d["fill"][:3]))
                ]
                for block in page.get_text("dict")["blocks"]:
                    for line in block.get("lines", []):
                        seen, unseen = [], []
                        for span in line["spans"]:
                            c = span["color"]
                            rgb = ((c >> 16) & 255, (c >> 8) & 255, c & 255)
                            box = fitz.Rect(span["bbox"])
                            on_dark = any(r.contains(fitz.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2))
                                          for r in dark_fills)
                            invisible = (
                                (_is_light(rgb) and not on_dark)
                                or span["size"] < MIN_VISIBLE_PT
                                or not box.intersects(page_rect)
                            )
                            (unseen if invisible else seen).append(span["text"])
                        if "".join(seen).strip():
                            visible_lines.append("".join(seen))
                        if "".join(unseen).strip():
                            hidden.append("".join(unseen).strip())
                    visible_lines.append("")
        return Extracted("\n".join(visible_lines), hidden)

    def _docx(self, data: bytes) -> Extracted:
        document = docx.Document(io.BytesIO(data))
        lines, hidden = [], []
        for p in document.paragraphs:
            seen, unseen = [], []
            for run in p.runs:
                font = run.font
                rgb = font.color.rgb if font.color is not None and font.color.type is not None else None
                invisible = bool(font.hidden) or (rgb is not None and _is_light(tuple(rgb))) or (
                    font.size is not None and font.size.pt < MIN_VISIBLE_PT
                )
                (unseen if invisible else seen).append(run.text)
            lines.append("".join(seen) if p.runs else p.text)
            if "".join(unseen).strip():
                hidden.append("".join(unseen).strip())
        for table in document.tables:
            for row in table.rows:
                lines.append(" | ".join(cell.text for cell in row.cells))
        return Extracted("\n".join(lines), hidden)

    def extract(self, cv: CVFile, content_type: str) -> Extracted:
        try:
            if content_type == PDF:
                out = self._pdf(cv.data)
            elif content_type == DOCX:
                out = self._docx(cv.data)
            elif content_type == TXT:
                out = Extracted(cv.data.decode("utf-8", errors="replace"))
            else:
                raise FileRejected(f"No text extractor for '{content_type}'.")
        except FileRejected:
            raise
        except Exception as e:
            raise FileRejected(f"Could not read the file: {type(e).__name__}.") from e
        out.text = self.clean_processed_text(out.text)
        return out

    def extract_text(self, cv: CVFile, content_type: str) -> str:
        return self.extract(cv, content_type).text

    def render_first_page_png(self, cv: CVFile, zoom: float = 2.0) -> bytes:
        """For scanned PDFs: render page 1 so a vision model can read it."""
        with fitz.open(stream=cv.data, filetype="pdf") as pdf:
            return pdf[0].get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
