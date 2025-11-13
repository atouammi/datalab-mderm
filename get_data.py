"""
RAG Web Scraper & Indexer
Scrapes websites, processes PDFs with OCR, and indexes content for RAG applications.
"""

import warnings
warnings.filterwarnings('ignore')

import os
import subprocess
import shlex
import time
import json
import re
import tempfile
import hashlib
from urllib.parse import urljoin, urlparse, urlunparse, urldefrag
from pathlib import Path
from typing import Dict, List, Tuple, Set, Optional
from dataclasses import dataclass, asdict

import requests
import fitz  # PyMuPDF
from bs4 import BeautifulSoup
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

try:
    import trafilatura
    HAS_TRAFILATURA = True
except ImportError:
    HAS_TRAFILATURA = False


# ============================================================================
# Configuration
# ============================================================================

@dataclass
class ScraperConfig:
    """Configuration for web scraping"""
    start_url: str = "https://energie.gouv.tg/"
    allowed_domain: str = "energie.gouv.tg"
    max_depth: int = 3
    max_urls: int = 200
    crawl_delay_sec: float = 1.0
    http_timeout: int = 15
    ocr_langs: str = "fra+eng"
    min_text_chars: int = 400
    chunk_size: int = 1200
    chunk_overlap: int = 200
    batch_size: int = 1000
    data_dir: Path = Path("database")
    
    def __post_init__(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)


@dataclass
class ChunkMetadata:
    """Metadata for a text chunk"""
    source_url: str
    mime: str
    page: Optional[int]
    chunk_id: int
    
    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================================
# Cache Management
# ============================================================================

class CacheManager:
    """Manages caching for scraping and indexing operations"""
    
    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        self.scraping_cache_file = cache_dir / "scraping_cache.json"
        self.indexation_cache_file = cache_dir / "indexation_cache.json"
        self.vectorstore_cache_file = cache_dir / "vectorstore_cache.json"
    
    def load_json(self, filepath: Path, default: dict) -> dict:
        """Load JSON file with fallback to default"""
        if filepath.exists():
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[warn] Error loading {filepath}: {e}")
        return default
    
    def save_json(self, filepath: Path, data: dict) -> None:
        """Save data to JSON file"""
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[error] Error saving {filepath}: {e}")
    
    def load_scraping_cache(self) -> dict:
        """Load scraping cache"""
        return self.load_json(self.scraping_cache_file, {})
    
    def save_scraping_cache(self, cache: dict) -> None:
        """Save scraping cache"""
        self.save_json(self.scraping_cache_file, cache)
    
    def load_indexation_cache(self) -> dict:
        """Load indexation cache"""
        default = {"indexed_chunks": [], "total_indexed": 0}
        return self.load_json(self.indexation_cache_file, default)
    
    def save_indexation_cache(self, cache: dict) -> None:
        """Save indexation cache"""
        self.save_json(self.indexation_cache_file, cache)
    
    def load_vectorstore_cache(self) -> dict:
        """Load vectorstore cache"""
        default = {"indexed_hashes": [], "total_texts": 0}
        cache = self.load_json(self.vectorstore_cache_file, default)
        cache["indexed_hashes"] = set(cache.get("indexed_hashes", []))
        return cache
    
    def save_vectorstore_cache(self, cache: dict) -> None:
        """Save vectorstore cache"""
        cache_copy = cache.copy()
        cache_copy["indexed_hashes"] = list(cache_copy["indexed_hashes"])
        self.save_json(self.vectorstore_cache_file, cache_copy)


# ============================================================================
# Data Management
# ============================================================================

class DataManager:
    """Manages context data and metadata"""
    
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.context_data_file = data_dir / "context_data.json"
        self.context_meta_file = data_dir / "context_meta.json"
        self.report_file = data_dir / "scraping_report.txt"
        
        self.context_data: List[str] = []
        self.context_meta: List[dict] = []
        self.report: List[str] = []
    
    def load(self) -> Tuple[List[str], List[dict]]:
        """Load existing data"""
        if self.context_data_file.exists():
            try:
                with open(self.context_data_file, 'r', encoding='utf-8') as f:
                    self.context_data = json.load(f)
            except Exception as e:
                print(f"[warn] Error loading context data: {e}")
        
        if self.context_meta_file.exists():
            try:
                with open(self.context_meta_file, 'r', encoding='utf-8') as f:
                    self.context_meta = json.load(f)
            except Exception as e:
                print(f"[warn] Error loading context metadata: {e}")
        
        return self.context_data, self.context_meta
    
    def save(self) -> None:
        """Save all data"""
        try:
            with open(self.context_data_file, 'w', encoding='utf-8') as f:
                json.dump(self.context_data, f, ensure_ascii=False, indent=2)
            
            with open(self.context_meta_file, 'w', encoding='utf-8') as f:
                json.dump(self.context_meta, f, ensure_ascii=False, indent=2)
            
            with open(self.report_file, 'w', encoding='utf-8') as f:
                f.write('\n'.join(self.report))
            
            print(f"[info] ✅ Data saved to {self.data_dir}")
        except Exception as e:
            print(f"[error] Error saving data: {e}")
    
    def add_chunks(self, chunks: List[str], metadata: ChunkMetadata) -> None:
        """Add chunks with metadata"""
        for idx, chunk in enumerate(chunks):
            self.context_data.append(chunk)
            meta = metadata.to_dict()
            meta['chunk_id'] = idx
            self.context_meta.append(meta)


# ============================================================================
# Text Processing
# ============================================================================

class TextProcessor:
    """Handles text chunking and processing"""
    
    def __init__(self, chunk_size: int = 1200, chunk_overlap: int = 200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    def chunk_text(self, text: str) -> List[str]:
        """Split text into overlapping chunks"""
        text = re.sub(r"\s+", " ", text or "").strip()
        if not text:
            return []
        
        chunks = []
        i, n = 0, len(text)
        
        while i < n:
            j = min(i + self.chunk_size, n)
            chunks.append(text[i:j])
            if j == n:
                break
            i = max(0, j - self.chunk_overlap)
        
        return chunks
    
    @staticmethod
    def compute_hash(text: str) -> str:
        """Compute SHA256 hash of text"""
        return hashlib.sha256(text[:1000].encode('utf-8')).hexdigest()
    
    @staticmethod
    def compute_chunk_hash(text: str, metadata: dict) -> str:
        """Compute unique hash for chunk with metadata"""
        chunk_signature = {
            "text": text[:500],
            "source_url": metadata.get("source_url"),
            "page": metadata.get("page"),
            "chunk_id": metadata.get("chunk_id"),
            "mime": metadata.get("mime")
        }
        signature_str = json.dumps(chunk_signature, sort_keys=True)
        return hashlib.sha256(signature_str.encode()).hexdigest()


# ============================================================================
# PDF Processing
# ============================================================================

class PDFProcessor:
    """Handles PDF text extraction and OCR"""
    
    def __init__(self, ocr_langs: str = "fra+eng", min_text_chars: int = 400):
        self.ocr_langs = ocr_langs
        self.min_text_chars = min_text_chars
    
    def run_ocr(self, src: Path, dst: Path) -> Tuple[bool, str]:
        """Run OCR on PDF using ocrmypdf"""
        cmd = f"ocrmypdf --optimize 0 --force-ocr -l {self.ocr_langs} {shlex.quote(str(src))} {shlex.quote(str(dst))}"
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False)
            success = (result.returncode == 0)
            log = (result.stdout or "") + "\n" + (result.stderr or "")
            return success, log
        except Exception as e:
            return False, f"Exception: {e}"
    
    def extract_text_from_bytes(self, pdf_bytes: bytes) -> Dict[int, str]:
        """Extract text from PDF bytes, page by page"""
        pages = {}
        try:
            with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
                for i, page in enumerate(doc, start=1):
                    pages[i] = page.get_text() or ""
        except Exception as e:
            print(f"[warn] Error extracting PDF text: {e}")
        return pages
    
    def extract_with_ocr_fallback(self, pdf_bytes: bytes) -> Tuple[Dict[int, str], bool]:
        """Extract text from PDF, using OCR if necessary"""
        used_ocr = False
        pages = self.extract_text_from_bytes(pdf_bytes)
        
        total_chars = sum(len(p or "") for p in pages.values())
        
        if total_chars < max(1, self.min_text_chars):
            try:
                with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_in:
                    tmp_in.write(pdf_bytes)
                    tmp_in.flush()
                    in_path = Path(tmp_in.name)
                
                out_path = in_path.with_suffix(".ocr.pdf")
                success, _ = self.run_ocr(in_path, out_path)
                
                if success and out_path.exists():
                    with open(out_path, "rb") as f:
                        ocr_bytes = f.read()
                    pages = self.extract_text_from_bytes(ocr_bytes)
                    used_ocr = True
                    
                    # Cleanup
                    in_path.unlink(missing_ok=True)
                    out_path.unlink(missing_ok=True)
            except Exception as e:
                print(f"[warn] OCR failed: {e}")
        
        return pages, used_ocr


# ============================================================================
# Web Scraper
# ============================================================================

class WebScraper:
    """Web scraper with caching support"""
    
    def __init__(self, config: ScraperConfig):
        self.config = config
        self.pdf_processor = PDFProcessor(config.ocr_langs, config.min_text_chars)
        self.text_processor = TextProcessor(config.chunk_size, config.chunk_overlap)
        self.cache_manager = CacheManager(config.data_dir)
        self.data_manager = DataManager(config.data_dir)
        
        self.visited: Set[str] = set()
        self.cache = self.cache_manager.load_scraping_cache()
        
        # Statistics
        self.stats = {
            'cached': 0,
            'normal': 0,
            'ocr': 0,
            'failed': 0
        }
    
    @staticmethod
    def canonicalize_url(url: str) -> str:
        """Normalize URL"""
        url, _ = urldefrag(url)
        parsed = urlparse(url)
        scheme = parsed.scheme.lower() if parsed.scheme else "https"
        netloc = parsed.netloc.lower()
        path = re.sub(r"/{2,}", "/", parsed.path or "/")
        return urlunparse((scheme, netloc, path, "", parsed.query, ""))
    
    def is_internal(self, url: str) -> bool:
        """Check if URL is internal"""
        try:
            return urlparse(url).netloc.lower().endswith(self.config.allowed_domain)
        except Exception:
            return False
    
    def rate_limit(self) -> None:
        """Apply rate limiting"""
        time.sleep(self.config.crawl_delay_sec)
    
    def fetch_html(self, url: str) -> str:
        """Fetch and extract text from HTML"""
        self.rate_limit()
        headers = {"User-Agent": "Mozilla/5.0 (compatible; RAG-Crawler/1.0)"}
        
        response = requests.get(url, timeout=self.config.http_timeout, headers=headers)
        response.raise_for_status()
        
        content_type = response.headers.get("Content-Type", "").lower()
        if "text/html" not in content_type and not url.endswith(".html"):
            return ""
        
        html = response.text
        
        if HAS_TRAFILATURA:
            text = trafilatura.extract(html, include_comments=False, include_tables=False) or ""
            return text.strip()
        
        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return soup.get_text(" ", strip=True)
    
    def fetch_pdf(self, url: str) -> Tuple[Dict[int, str], bool]:
        """Fetch and extract text from PDF"""
        self.rate_limit()
        headers = {"User-Agent": "Mozilla/5.0 (compatible; RAG-Crawler/1.0)"}
        
        response = requests.get(url, timeout=self.config.http_timeout, headers=headers)
        response.raise_for_status()
        
        content_type = response.headers.get("Content-Type", "").lower()
        if "application/pdf" not in content_type and not url.lower().endswith(".pdf"):
            return {}, False
        
        return self.pdf_processor.extract_with_ocr_fallback(response.content)
    
    def extract_links(self, url: str) -> List[str]:
        """Extract internal links from HTML page"""
        try:
            self.rate_limit()
            headers = {"User-Agent": "Mozilla/5.0 (compatible; RAG-Crawler/1.0)"}
            response = requests.get(url, timeout=self.config.http_timeout, headers=headers)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, "lxml")
            links = []
            
            for anchor in soup.find_all("a", href=True):
                href = anchor["href"].strip()
                if not href:
                    continue
                
                abs_url = self.canonicalize_url(urljoin(url, href))
                if self.is_internal(abs_url) and abs_url not in self.visited:
                    links.append(abs_url)
            
            return links
        except Exception as e:
            print(f"[warn] Error extracting links from {url}: {e}")
            return []
    
    def process_url(self, url: str, depth: int) -> None:
        """Process a single URL"""
        url_hash = hashlib.md5(url.encode()).hexdigest()
        
        # Check cache
        if url_hash in self.cache:
            self.stats['cached'] += 1
            self.data_manager.report.append(f"💾 {url} -> cached (skipped)")
            
            # Still discover links for HTML pages
            if not url.lower().endswith(".pdf"):
                links = self.extract_links(url)
                return links
            return []
        
        try:
            if url.lower().endswith(".pdf"):
                return self.process_pdf(url, url_hash)
            else:
                return self.process_html(url, url_hash)
        except Exception as e:
            self.stats['failed'] += 1
            self.data_manager.report.append(f"❌ {url} -> ERROR: {e}")
            return []
    
    def process_pdf(self, url: str, url_hash: str) -> List[str]:
        """Process PDF document"""
        pages, used_ocr = self.fetch_pdf(url)
        
        if not pages:
            self.stats['failed'] += 1
            self.data_manager.report.append(f"❌ {url} -> pdf_failed_no_text")
            return []
        
        total_chunks = 0
        for page_num, page_text in pages.items():
            chunks = self.text_processor.chunk_text(page_text)
            metadata = ChunkMetadata(
                source_url=url,
                mime="application/pdf",
                page=page_num,
                chunk_id=0  # Will be updated in add_chunks
            )
            self.data_manager.add_chunks(chunks, metadata)
            total_chunks += len(chunks)
        
        # Update cache
        self.cache[url_hash] = {
            "url": url,
            "type": "pdf_ocr" if used_ocr else "pdf",
            "chunks": total_chunks,
            "timestamp": time.time()
        }
        
        if used_ocr:
            self.stats['ocr'] += 1
            self.data_manager.report.append(f"✓ {url} -> pdf_ocr, chunks={total_chunks}")
        else:
            self.stats['normal'] += 1
            self.data_manager.report.append(f"✓ {url} -> pdf, chunks={total_chunks}")
        
        return []
    
    def process_html(self, url: str, url_hash: str) -> List[str]:
        """Process HTML page"""
        text = self.fetch_html(url)
        
        if not text:
            self.stats['failed'] += 1
            self.data_manager.report.append(f"❌ {url} -> html_failed_no_text")
            return []
        
        chunks = self.text_processor.chunk_text(text)
        metadata = ChunkMetadata(
            source_url=url,
            mime="text/html",
            page=None,
            chunk_id=0
        )
        self.data_manager.add_chunks(chunks, metadata)
        
        # Update cache
        self.cache[url_hash] = {
            "url": url,
            "type": "html",
            "chunks": len(chunks),
            "timestamp": time.time()
        }
        
        self.stats['normal'] += 1
        self.data_manager.report.append(f"✓ {url} -> html, chunks={len(chunks)}")
        
        # Extract links
        return self.extract_links(url)
    
    def crawl(self) -> None:
        """Main crawling loop (BFS)"""
        queue = [(self.canonicalize_url(self.config.start_url), 0)]
        seen_count = 0
        
        print(f"[info] 🚀 Starting crawl from {self.config.start_url}")
        print(f"[info] 📦 Cache loaded: {len(self.cache)} URLs already processed")
        
        while queue:
            url, depth = queue.pop(0)
            
            if url in self.visited:
                continue
            
            self.visited.add(url)
            
            if depth > self.config.max_depth or seen_count >= self.config.max_urls:
                break
            
            print(f"[info] Processing [{seen_count+1}/{self.config.max_urls}] {url}")
            
            new_links = self.process_url(url, depth)
            
            # Add new links to queue
            for link in new_links:
                if link not in self.visited:
                    queue.append((link, depth + 1))
            
            seen_count += 1
        
        # Save results
        self.cache_manager.save_scraping_cache(self.cache)
        self.data_manager.save()
        
        # Print statistics
        self.print_statistics()
    
    def print_statistics(self) -> None:
        """Print crawling statistics"""
        print("\n" + "="*60)
        print("CRAWLING STATISTICS")
        print("="*60)
        print(f"URLs cached (skipped):     {self.stats['cached']}")
        print(f"HTML/PDF processed:        {self.stats['normal']}")
        print(f"PDFs with OCR:             {self.stats['ocr']}")
        print(f"Failed resources:          {self.stats['failed']}")
        print(f"Total chunks:              {len(self.data_manager.context_data)}")
        print("="*60)


# ============================================================================
# Vector Store Indexer
# ============================================================================

class VectorStoreIndexer:
    """Indexes data into vector store with deduplication"""
    
    def __init__(self, config: ScraperConfig, vectorstore: Chroma):
        self.config = config
        self.vectorstore = vectorstore
        self.cache_manager = CacheManager(config.data_dir)
        self.text_processor = TextProcessor()
    
    def filter_new_chunks(
        self, 
        texts: List[str], 
        metas: List[dict], 
        indexed_hashes: Set[str]
    ) -> Tuple[List[str], List[dict], Set[str], int]:
        """Filter out already indexed chunks"""
        new_texts = []
        new_metas = []
        new_hashes = set()
        duplicates = 0
        
        for text, meta in zip(texts, metas):
            chunk_hash = self.text_processor.compute_chunk_hash(text, meta)
            
            if chunk_hash not in indexed_hashes:
                new_texts.append(text)
                new_metas.append(meta)
                new_hashes.add(chunk_hash)
            else:
                duplicates += 1
        
        return new_texts, new_metas, new_hashes, duplicates
    
    def index_data(self, context_data: List[str], context_meta: List[dict]) -> None:
        """Index data into vector store"""
        if not context_data:
            print("[info] No data to index")
            return
        
        if len(context_meta) != len(context_data):
            raise ValueError(f"Mismatch: {len(context_meta)} metadatas vs {len(context_data)} texts")
        
        # Load cache
        cache = self.cache_manager.load_indexation_cache()
        indexed_hashes = set(cache.get("indexed_chunks", []))
        
        print(f"[info] 📦 Indexation cache loaded: {len(indexed_hashes)} chunks already indexed")
        
        # Filter new chunks
        new_texts, new_metas, new_hashes, duplicates = self.filter_new_chunks(
            context_data, context_meta, indexed_hashes
        )
        
        print(f"[info] 🔍 Found {len(new_texts)} new chunks / {duplicates} duplicates")
        
        if not new_texts:
            print("[info] ✅ All chunks already indexed")
            return
        
        # Index in batches
        total_indexed = 0
        for i in range(0, len(new_texts), self.config.batch_size):
            j = min(i + self.config.batch_size, len(new_texts))
            batch_texts = new_texts[i:j]
            batch_metas = new_metas[i:j]
            
            try:
                self.vectorstore.add_texts(texts=batch_texts, metadatas=batch_metas)
                total_indexed += len(batch_texts)
                print(f"[info] ✓ Indexed batch {i+1}-{j} / {len(new_texts)}")
            except Exception as e:
                print(f"[warn] Batch {i}-{j} failed: {e}")
        
        # Update cache
        indexed_hashes.update(new_hashes)
        cache["indexed_chunks"] = list(indexed_hashes)
        cache["total_indexed"] = cache.get("total_indexed", 0) + total_indexed
        self.cache_manager.save_indexation_cache(cache)
        
        print(f"\n[done] ✅ Indexation complete")
        print(f"       • New chunks indexed: {total_indexed}")
        print(f"       • Duplicates avoided: {duplicates}")
        print(f"       • Total in database: {cache['total_indexed']}")


# ============================================================================
# Main Execution
# ============================================================================

def main():
    """Main execution function"""
    print("="*60)
    print("RAG WEB SCRAPER & INDEXER")
    print("="*60)
    
    # Initialize configuration
    config = ScraperConfig()
    
    # Initialize vector store
    print("\n[info] 🔧 Initializing vector store...")
    embed_model = HuggingFaceEmbeddings(model_name="mixedbread-ai/mxbai-embed-large-v1")
    vectorstore = Chroma(
        collection_name="dataset_store",
        embedding_function=embed_model,
        persist_directory="./",
    )
    
    # Scrape web content
    print("\n[info] 🕷️  Starting web scraping...")
    scraper = WebScraper(config)
    scraper.crawl()
    
    # Index into vector store
    print("\n[info] 📊 Starting indexation...")
    indexer = VectorStoreIndexer(config, vectorstore)
    indexer.index_data(
        scraper.data_manager.context_data,
        scraper.data_manager.context_meta
    )
    
    print("\n" + "="*60)
    print("✅ PROCESS COMPLETE")
    print("="*60)


if __name__ == "__main__":
    main()