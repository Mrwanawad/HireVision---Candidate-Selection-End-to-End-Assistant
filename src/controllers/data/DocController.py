import io
import re

import docx
import fitz

from ..DataController import CVFile, DataController, FileRejected

PDF = "application/pdf"
TXT = "text/plain"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Below this many characters a PDF is treated as scanned and sent to the model as an image.
MIN_TEXT_CHARS = 50


class DocController(DataController):
    def clean_processed_text(self, doc_text: str) -> str:
        doc_text = re.sub(r"[ \t]+", " ", doc_text)
        doc_text = re.sub(r"\n\s*\n\s*\n+", "\n\n", doc_text)
        return doc_text.strip()

    def extract_text(self, cv: CVFile, content_type: str) -> str:
        try:
            if content_type == PDF:
                with fitz.open(stream=cv.data, filetype="pdf") as pdf:
                    text = "\n".join(page.get_text() for page in pdf)
            elif content_type == DOCX:
                document = docx.Document(io.BytesIO(cv.data))
                parts = [p.text for p in document.paragraphs]
                for table in document.tables:
                    for row in table.rows:
                        parts.append(" | ".join(cell.text for cell in row.cells))
                text = "\n".join(parts)
            elif content_type == TXT:
                text = cv.data.decode("utf-8", errors="replace")
            else:
                raise FileRejected(f"No text extractor for '{content_type}'.")
        except FileRejected:
            raise
        except Exception as e:
            raise FileRejected(f"Could not read the file: {type(e).__name__}.") from e
        return self.clean_processed_text(text)

    def render_first_page_png(self, cv: CVFile, zoom: float = 2.0) -> bytes:
        """For scanned PDFs: render page 1 so a vision model can read it."""
        with fitz.open(stream=cv.data, filetype="pdf") as pdf:
            return pdf[0].get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
