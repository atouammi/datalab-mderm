import time
import requests
from urllib.parse import urlparse, urlunparse, urldefrag, urljoin
import re
from collections import deque
from config.settings import *
from scraper.cache import load_cache, save_cache
from scraper.html_extractor import extract_html_text, extract_links
from scraper.pdf_extractor import extract_pdf_pages
from utils.hashing import url_hash
from utils.chunking import chunk_text # type: ignore

def _canonicalize_url(url: str) -> str:
    url, _ = urldefrag(url)
    p = urlparse(url)
    scheme = p.scheme.lower() if p.scheme else "https"
    netloc = p.netloc.lower()
    path = re.sub(r"/{2,}", "/", p.path or "/")
    return urlunparse((scheme, netloc, path, "", p.query, ""))

def _is_internal(url: str) -> bool:
    return urlparse(url).netloc.lower().endswith(ALLOWED_DOMAIN)

def crawl() -> tuple[list, list, list]:
    cache = load_cache()
    visited = set()
    queue = deque([(_canonicalize_url(START_URL), 0)])
    context_data, context_meta, report = [], [], []
    seen = 0

    stats = {"normal": 0, "ocr": 0, "fail": 0, "cached": 0}

    while queue and seen < MAX_URLS:
        url, depth = queue.popleft()
        if url in visited or depth > MAX_DEPTH:
            continue
        visited.add(url)
        seen += 1

        url_id = url_hash(url)
        if url_id in cache:
            stats["cached"] += 1
            report.append(f"Cached: {url}")
            if not url.lower().endswith(".pdf"):
                for link in extract_links(url):
                    abs_url = _canonicalize_url(link)
                    if _is_internal(abs_url) and abs_url not in visited:
                        queue.append((abs_url, depth + 1))
            continue

        time.sleep(CRAWL_DELAY_SEC)

        try:
            if url.lower().endswith(".pdf"):
                pages, used_ocr = extract_pdf_pages(url)
                if pages:
                    total_chunks = 0
                    for pageno, text in pages.items():
                        chunks = chunk_text(text)
                        for idx, ch in enumerate(chunks):
                            context_data.append(ch)
                            context_meta.append({
                                "source_url": url, "mime": "application/pdf",
                                "page": pageno, "chunk_id": idx
                            })
                            total_chunks += 1
                    cache[url_id] = {"url": url, "type": "pdf_ocr" if used_ocr else "pdf", "chunks": total_chunks}

                    # (stats["ocr"] if used_ocr else stats["normal"]) += 1 # type: ignore
                    if used_ocr:
                        stats["ocr"] += 1
                        report.append(f"PDF OCR: {url} -> {total_chunks} chunks")
                    else:
                        stats["normal"] += 1
                        report.append(f"PDF: {url} -> {total_chunks} chunks")

                    report.append(f"PDF {'OCR' if used_ocr else ''}: {url} -> {total_chunks} chunks")
                else:
                    stats["fail"] += 1
                    report.append(f"Failed PDF: {url}")
            else:
                text = extract_html_text(url)
                if text:
                    chunks = chunk_text(text)
                    for idx, ch in enumerate(chunks):
                        context_data.append(ch)
                        context_meta.append({
                            "source_url": url, "mime": "text/html",
                            "page": None, "chunk_id": idx
                        })
                    cache[url_id] = {"url": url, "type": "html", "chunks": len(chunks)}
                    stats["normal"] += 1
                    report.append(f"HTML: {url} -> {len(chunks)} chunks")

                    for link in extract_links(url):
                        abs_url = _canonicalize_url(link)
                        if _is_internal(abs_url) and abs_url not in visited:
                            queue.append((abs_url, depth + 1))
                else:
                    stats["fail"] += 1
                    report.append(f"Failed HTML: {url}")
        except Exception as e:
            stats["fail"] += 1
            report.append(f"Error {url}: {e}")

    save_cache(cache)
    return context_data, context_meta, report, stats # type: ignore