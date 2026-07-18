# utils/image_reader.py
import logging
import pytesseract
from PIL import Image, ImageOps

pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

def preprocess_image(img: Image.Image) -> Image.Image:
    gray = img.convert('L')
    w, h = gray.size
    longer_side = max(w, h)
    if longer_side < 2000:
        scale = 2000 / longer_side
        gray = gray.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    gray = ImageOps.autocontrast(gray, cutoff=2)
    return gray

def run_ocr(img: Image.Image) -> str:
    processed = preprocess_image(img)
    outputs = []
    for psm in (6, 3, 11):
        config = f'--oem 3 --psm {psm}'
        try:
            outputs.append(pytesseract.image_to_string(processed, lang='eng', config=config))
        except Exception:
            logging.exception(f"OCR xatosi (psm={psm})")
    return "\n".join(outputs)

def extract_text_from_image(file_path: str) -> str:
    """Fayl yo'lidan rasmni ochib, OCR orqali matnni o'qib beruvchi asosiy funksiya"""
    try:
        with Image.open(file_path) as img:
            return run_ocr(img)
    except Exception as e:
        logging.exception(f"Rasmni ochishda xatolik ({file_path}): {e}")
        return ""