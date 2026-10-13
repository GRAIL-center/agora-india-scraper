"""Shared network and normalization helpers for the India scrapers."""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime
from html import unescape
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# These are the canonical terms submitted to sources that support keyword
# search. Sources that expose only a listing page use ``is_ai_relevant`` below,
# which applies the same concepts plus common AI-specific variants.
AI_SEARCH_TERMS = ("artificial intelligence", "AI", "machine learning", "deepfake")

CANONICAL_METADATA_FIELDS = (
    "title",
    "author",
    "published_date",
    "source",
    "publisher",
    "division",
    "document_type",
    "language",
    "url",
    "source_page_url",
    "file_url",
    "file_type",
)

SOURCE_DEFAULTS = {
    "IndiaAI Portal": {
        "author": "IndiaAI",
        "publisher": "IndiaAI",
    },
    "Reserve Bank of India (RBI)": {
        "author": "Reserve Bank of India",
        "publisher": "Reserve Bank of India",
    },
    "Ministry of Electronics and Information Technology (MeitY)": {
        "author": "Ministry of Electronics and Information Technology, Government of India",
        "publisher": "Ministry of Electronics and Information Technology, Government of India",
    },
    "NITI Aayog": {
        "author": "NITI Aayog, Government of India",
        "publisher": "NITI Aayog, Government of India",
    },
}


def clean_string(value: Any) -> str:
    """Return a decoded, single-spaced string for inconsistent CMS values."""
    if value is None:
        return ""
    return " ".join(unescape(str(value)).split())


def normalize_date(value: Any) -> str:
    """Normalize known source date formats without inventing missing dates."""
    text = clean_string(value)
    if not text:
        return ""
    if re.match(r"^\d{4}-\d{2}-\d{2}(?:[T ]|$)", text):
        return text[:10]

    formats = (
        ("%Y-%m-%d", "%Y-%m-%d"),
        ("%d-%m-%Y", "%Y-%m-%d"),
        ("%b %d, %Y", "%Y-%m-%d"),
        ("%B %d, %Y", "%Y-%m-%d"),
        ("%B, %Y", "%Y-%m"),
        ("%b, %Y", "%Y-%m"),
        ("%Y", "%Y"),
    )
    for input_format, output_format in formats:
        try:
            return datetime.strptime(text, input_format).strftime(output_format)
        except ValueError:
            continue
    return text


def _canonical_file_type(value: Any, file_url: str) -> str:
    supplied = clean_string(value).lower()
    if supplied == "pdf" or ".pdf" in file_url.lower():
        return "PDF"
    return "Web page"


def normalize_document(document: dict[str, Any]) -> dict[str, Any]:
    """Return a record with one stable core schema across every source."""
    source = clean_string(document.get("source"))
    defaults = SOURCE_DEFAULTS.get(source, {})
    url = clean_string(document.get("url"))
    # For an HTML item, its page URL is also the direct retrievable file link.
    file_url = clean_string(document.get("file_url")) or url
    source_page_url = clean_string(document.get("source_page_url")) or url or file_url

    core = {
        "title": clean_string(document.get("title")),
        "author": clean_string(document.get("author"))
        or defaults.get("author", "")
        or clean_string(document.get("publisher"))
        or source,
        "published_date": normalize_date(document.get("published_date")),
        "source": source,
        "publisher": clean_string(document.get("publisher"))
        or defaults.get("publisher", "")
        or source,
        "division": clean_string(document.get("division")),
        "document_type": clean_string(document.get("document_type")) or "Unknown",
        "language": clean_string(document.get("language")) or "Unknown",
        "url": url or file_url,
        "source_page_url": source_page_url,
        "file_url": file_url,
        "file_type": _canonical_file_type(document.get("file_type"), file_url),
    }
    extras = {key: value for key, value in document.items() if key not in core}
    return {**core, **extras}


def is_ai_relevant(value: str) -> bool:
    """Match AI topics without treating words such as ``air`` as an AI hit."""
    value = clean_string(value)
    patterns = (
        r"\bartificial intelligence\b",
        r"\bAI\b",
        r"\bmachine learning\b",
        r"\bdeep learning\b",
        r"\bgenerative AI\b",
        r"\blarge language models?\b",
        r"\bLLMs?\b",
        r"\bdeepfakes?\b",
        r"\balgorithmic\b",
        r"\bresponsible AI\b",
    )
    return any(re.search(pattern, value, re.IGNORECASE) for pattern in patterns)


def _request_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
    retries: int = 3,
) -> tuple[bytes, str]:
    request_headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    request_headers.update(headers or {})
    last_error: Exception | None = None

    for attempt in range(retries):
        try:
            request = Request(url, headers=request_headers)
            with urlopen(request, timeout=timeout) as response:
                return response.read(), response.headers.get_content_type()
        except (HTTPError, URLError, TimeoutError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(2**attempt)

    assert last_error is not None
    raise last_error


async def fetch_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
    retries: int = 3,
) -> tuple[bytes, str]:
    return await asyncio.to_thread(
        _request_bytes, url, headers=headers, timeout=timeout, retries=retries
    )


async def fetch_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
    retries: int = 3,
) -> str:
    content, _ = await fetch_bytes(
        url, headers=headers, timeout=timeout, retries=retries
    )
    return content.decode("utf-8", errors="replace")


async def fetch_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
    retries: int = 3,
) -> dict[str, Any]:
    return json.loads(
        await fetch_text(url, headers=headers, timeout=timeout, retries=retries)
    )
