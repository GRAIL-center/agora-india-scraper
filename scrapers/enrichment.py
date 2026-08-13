"""Metadata discovery and clean TXT generation shared by every scraper."""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from .common import clean_string, fetch_bytes


MAX_FILE_SIZE = 75 * 1024 * 1024
IGNORED_PDF_AUTHORS = {
    "administrator",
    "admin",
    "microsoft office user",
    "user",
    "hp",
}


class _ReadableHTMLParser(HTMLParser):
    """Small dependency-free extractor for article text and common metadata."""

    SKIP_TAGS = {"script", "style", "nav", "footer", "header", "aside", "form", "noscript"}
    BLOCK_TAGS = {
        "article",
        "br",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "li",
        "main",
        "p",
        "section",
        "td",
        "th",
        "tr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.parts: list[str] = []
        self.metadata: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value or "" for key, value in attrs}
        if tag in self.SKIP_TAGS:
            self.skip_depth += 1
        if tag == "meta":
            key = (attributes.get("name") or attributes.get("property") or "").lower()
            content = attributes.get("content")
            if key and content:
                self.metadata[key] = clean_string(content)
        if tag in self.BLOCK_TAGS and not self.skip_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1
        if tag in self.BLOCK_TAGS and not self.skip_depth:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(data)


def _remove_repeated_page_lines(pages: list[str]) -> list[str]:
    """Remove likely running headers/footers repeated on many PDF pages."""
    normalized_pages: list[list[str]] = []
    counts: Counter[str] = Counter()
    for page in pages:
        lines = [clean_string(line) for line in page.splitlines() if clean_string(line)]
        if lines and re.fullmatch(r"(?:page\s*)?\d{1,4}", lines[0], re.IGNORECASE):
            lines.pop(0)
        if lines and re.fullmatch(r"(?:page\s*)?\d{1,4}", lines[-1], re.IGNORECASE):
            lines.pop()
        normalized_pages.append(lines)
        counts.update(set(line for line in lines if 3 < len(line) < 160))

    threshold = max(3, int(len(pages) * 0.4))
    repeated = {line for line, count in counts.items() if count >= threshold}
    return ["\n".join(line for line in lines if line not in repeated) for lines in normalized_pages]


def clean_extracted_text(text: str) -> str:
    """Normalize Unicode, repair wrapped words, and retain readable paragraphs."""
    text = unicodedata.normalize("NFKC", text).replace("\x00", "")
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=[a-z])", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _safe_filename(title: str, url: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80] or "document"
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:10]
    return f"{slug}-{digest}.txt"


def _extract_pdf(content: bytes) -> tuple[str, dict[str, Any]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF extraction requires pypdf; run pip install -r requirements.txt") from exc

    # Some government PDFs have repairable cross-reference defects. pypdf can
    # recover them, but its per-object warnings otherwise overwhelm CLI output.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(content))
    pages = [(page.extract_text() or "") for page in reader.pages]
    pages = _remove_repeated_page_lines(pages)
    text = clean_extracted_text("\n\n".join(pages))
    pdf_metadata = reader.metadata or {}
    author = clean_string(getattr(pdf_metadata, "author", "") or pdf_metadata.get("/Author"))
    return text, {
        "page_count": len(reader.pages),
        "discovered_author": author,
        "pdf_title": clean_string(getattr(pdf_metadata, "title", "") or pdf_metadata.get("/Title")),
    }


def _extract_html(content: bytes) -> tuple[str, dict[str, Any]]:
    parser = _ReadableHTMLParser()
    parser.feed(content.decode("utf-8", errors="replace"))
    metadata = parser.metadata
    author = next(
        (
            metadata[key]
            for key in ("author", "article:author", "byl", "dc.creator")
            if metadata.get(key)
        ),
        "",
    )
    published_date = next(
        (
            metadata[key]
            for key in ("article:published_time", "date", "datepublished", "dc.date")
            if metadata.get(key)
        ),
        "",
    )
    return clean_extracted_text("".join(parser.parts)), {
        "discovered_author": author,
        "discovered_published_date": published_date,
    }


def _detect_language(text: str) -> str:
    letters = [character for character in text if character.isalpha()]
    if not letters:
        return "Unknown"
    devanagari = sum("\u0900" <= character <= "\u097f" for character in letters)
    ratio = devanagari / len(letters)
    if ratio > 0.65:
        return "Hindi"
    if ratio > 0.08:
        return "English, Hindi"
    return "English"


async def enrich_document(document: dict[str, Any], text_dir: Path) -> dict[str, Any]:
    enriched = dict(document)
    download_url = enriched.get("file_url") or enriched.get("url")
    if not download_url:
        enriched["text_extraction_status"] = "skipped: no URL"
        return enriched

    try:
        content, content_type = await fetch_bytes(str(download_url), timeout=90)
        if len(content) > MAX_FILE_SIZE:
            raise ValueError(f"file exceeds {MAX_FILE_SIZE // (1024 * 1024)} MB limit")
        is_pdf = content.startswith(b"%PDF") or "pdf" in content_type or ".pdf" in str(download_url).lower()
        if is_pdf:
            text, discovered = await asyncio.to_thread(_extract_pdf, content)
            enriched["file_type"] = "PDF"
        else:
            text, discovered = await asyncio.to_thread(_extract_html, content)
            enriched["file_type"] = content_type or enriched.get("file_type", "Web page")

        discovered_author = discovered.pop("discovered_author", "")
        if discovered_author and discovered_author.lower() not in IGNORED_PDF_AUTHORS:
            enriched["author"] = discovered_author
            enriched["author_source"] = "embedded document metadata"
        else:
            enriched.setdefault("author_source", "publishing organization")
        if discovered.get("discovered_published_date") and not enriched.get("published_date"):
            enriched["published_date"] = discovered.pop("discovered_published_date")

        text_dir.mkdir(parents=True, exist_ok=True)
        filename = _safe_filename(clean_string(enriched.get("title")), str(download_url))
        output_path = text_dir / filename
        await asyncio.to_thread(output_path.write_text, text, encoding="utf-8")
        enriched.update(discovered)
        enriched["language"] = _detect_language(text) if text else enriched.get("language", "Unknown")
        enriched["txt_file"] = output_path.as_posix()
        enriched["text_characters"] = len(text)
        enriched["text_extraction_status"] = "success" if text else "empty"
    except Exception as exc:
        enriched["text_extraction_status"] = f"error: {exc}"
    return enriched


async def enrich_documents(
    documents: list[dict[str, Any]], text_dir: str | Path = "text"
) -> list[dict[str, Any]]:
    """Enrich documents concurrently while keeping failures on individual rows."""
    output_dir = Path(text_dir)
    semaphore = asyncio.Semaphore(4)

    async def bounded(document: dict[str, Any]) -> dict[str, Any]:
        async with semaphore:
            return await enrich_document(document, output_dir)

    return await asyncio.gather(*(bounded(document) for document in documents))
