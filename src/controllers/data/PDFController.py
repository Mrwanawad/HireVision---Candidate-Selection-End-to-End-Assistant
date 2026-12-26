import re

import fitz

from ..DataController import CVFile, DataController


class PDFController(DataController):
    def clean_processed_text(self, doc_text: str) -> str:
        doc_text = re.sub(r"\n{3,}", "\n\n", doc_text)
        doc_text = re.sub(r"[ \t]+", " ", doc_text)
        return doc_text.strip()

    def process_doc(self, doc: CVFile) -> str:
        with fitz.open(stream=doc.data, filetype="pdf") as pdf:
            doc_text = "".join(page.get_text() for page in pdf)
        return self.clean_processed_text(doc_text)
