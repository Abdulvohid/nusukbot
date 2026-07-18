# utils/pdf_reader.py
import io
import fitz  # PyMuPDF
from PIL import Image
from utils.image_reader import run_ocr

MIN_TEXT_LENGTH = 20

def extract_text_from_pdf(pdf_path: str) -> list:
    text_parts = []
    with fitz.open(pdf_path) as pdf_doc:
        for page in pdf_doc:
            # PDF ichidagi matn bloklarini olamiz va ekranda qanday tursa shunday (Y o'qi bo'yicha) tartiblaymiz
            blocks = page.get_text("blocks")
            blocks.sort(key=lambda b: (round(b[1] / 10), b[0]))
            
            page_text = "\n".join([b[4] for b in blocks if isinstance(b[4], str)])
            text_parts.append(page_text)

            if len(page_text.strip()) < MIN_TEXT_LENGTH:
                pix = page.get_pixmap(dpi=300)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                text_parts.append(run_ocr(img))

    return text_parts