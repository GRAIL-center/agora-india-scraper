"""Shared network and normalization helpers for the India scrapers."""

from __future__ import annotations

import asyncio
import json
import re
import time
from html import unescape
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def clean_string(value: Any) -> str:
    """Return a decoded, single-spaced string for inconsistent CMS values."""
    if value is None:
        return ""
    return " ".join(unescape(str(value)).split())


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
