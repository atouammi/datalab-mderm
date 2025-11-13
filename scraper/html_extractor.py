import requests
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import trafilatura # type: ignore

_HAS_TRAFILATURA = True

def extract_html_text(url: str) -> str:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; RAG-Scraper/1.0)"}
    r = requests.get(url, timeout=15, headers=headers)
    r.raise_for_status()
    if "text/html" not in r.headers.get("Content-Type", "").lower():
        return ""
    
    if _HAS_TRAFILATURA:
        return trafilatura.extract(r.text, include_comments=False, include_tables=False) or ""
    
    soup = BeautifulSoup(r.text, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(" ", strip=True)

def extract_links(url: str):
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "lxml")
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"].strip() # type: ignore
            if href:
                abs_url = urljoin(url, href)
                links.append(abs_url)
        return links
    except Exception:
        return []