import fitz
import requests
import tempfile
from pathlib import Path
from utils.ocr import run_ocrmypdf
from config.settings import MIN_TEXT_CHARS

def pdf_bytes_to_text_per_page(b: bytes) -> dict:
    pages = {}
    with fitz.open(stream=b, filetype="pdf") as doc:
        for i, page in enumerate(doc, start=1): # type: ignore
            pages[i] = page.get_text() or ""
    return pages

def extract_pdf_pages(url: str) -> tuple[dict, bool]:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; RAG-Scraper/1.0)"}
    r = requests.get(url, timeout=15, headers=headers)
    r.raise_for_status()
    if "application/pdf" not in r.headers.get("Content-Type", "").lower():
        return {}, False
    b = r.content

    pages = {}
    used_ocr = False
    try:
        pages = pdf_bytes_to_text_per_page(b)
    except Exception:
        pass

    total_chars = sum(len(p) for p in pages.values())
    if total_chars < max(1, MIN_TEXT_CHARS):
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_in:
                tmp_in.write(b); tmp_in.flush()
                in_path = Path(tmp_in.name)
            out_path = in_path.with_suffix(".ocr.pdf")
            ok, _ = run_ocrmypdf(in_path, out_path)
            if ok and out_path.exists():
                with open(out_path, "rb") as f:
                    pages = pdf_bytes_to_text_per_page(f.read())
                used_ocr = True
            in_path.unlink(missing_ok=True)
            out_path.unlink(missing_ok=True)
        except Exception:
            pass
    return pages, used_ocr