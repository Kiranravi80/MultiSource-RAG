"""
Image ingestion: uses Groq's vision-capable Llama model to produce a rich
text description (including any visible text), which is then embedded like
any other text chunk. Falls back to local Tesseract OCR if the vision call
fails (e.g. rate-limited / offline).
"""
from typing import Dict
import tempfile, os

from ..groq_client import describe_image


def describe_image_with_fallback(content: bytes, filename: str) -> Dict:
    suffix = os.path.splitext(filename)[1] or ".jpg"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        description = describe_image(tmp_path)
        method = "groq-vision"
    except Exception:
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(tmp_path)
            ocr_text = pytesseract.image_to_string(img)
            description = ocr_text.strip() or "[No text detected via OCR fallback]"
            method = "tesseract-ocr-fallback"
        except Exception as e:
            description = f"[Failed to analyze image: {e}]"
            method = "failed"
    finally:
        os.unlink(tmp_path)

    return {"text": description, "metadata": {"extraction_method": method}}
