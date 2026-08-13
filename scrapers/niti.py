"""Scraper for AI-related reports published by NITI Aayog."""

from __future__ import annotations

import asyncio
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlencode, urljoin

from .common import clean_string, fetch_text, is_ai_relevant


BASE_URL = "https://www.niti.gov.in"
REPORTS_URL = f"{BASE_URL}/publications/division-reports"
SEARCH_TERMS = ("artificial intelligence", "AI", "machine learning", "deepfake")


class _NitiTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_row = False
        self.in_cell = False
        self.rows: list[list[dict[str, Any]]] = []
        self.current_row: list[dict[str, Any]] = []
        self.current_cell: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "tr":
            self.in_row = True
            self.current_row = []
        elif self.in_row and tag in {"td", "th"}:
            self.in_cell = True
            self.current_cell = {"text": [], "links": []}
        elif self.in_cell and tag == "a" and self.current_cell is not None:
            href = attributes.get("href")
            if href:
                self.current_cell["links"].append(href.strip())

    def handle_data(self, data: str) -> None:
        if self.in_cell and self.current_cell is not None:
            self.current_cell["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self.in_cell and self.current_cell is not None:
            self.current_cell["text"] = clean_string("".join(self.current_cell["text"]))
            self.current_row.append(self.current_cell)
            self.current_cell = None
            self.in_cell = False
        elif tag == "tr" and self.in_row:
            if self.current_row:
                self.rows.append(self.current_row)
            self.current_row = []
            self.in_row = False


def parse_niti_reports(html: str) -> list[dict[str, Any]]:
    parser = _NitiTableParser()
    parser.feed(html)
    documents: list[dict[str, Any]] = []
    for cells in parser.rows:
        if len(cells) < 5 or cells[1]["text"].lower() == "title":
            continue
        title = cells[1]["text"]
        if not is_ai_relevant(title):
            continue
        file_links = [
            urljoin(BASE_URL, link)
            for cell in cells
            for link in cell["links"]
            if ".pdf" in link.lower()
        ]
        if not file_links:
            continue
        documents.append(
            {
                "title": title,
                "url": file_links[0],
                "source_page_url": REPORTS_URL,
                "file_url": file_links[0],
                "source": "NITI Aayog",
                "publisher": "NITI Aayog, Government of India",
                "document_type": "Government report",
                "author": "NITI Aayog, Government of India",
                "published_date": cells[2]["text"],
                "language": "English",
                "file_type": "PDF",
                "division": cells[3]["text"],
            }
        )
    return documents


async def _search_niti(term: str) -> list[dict[str, Any]]:
    query = urlencode({"title": term})
    first_html = await fetch_text(f"{REPORTS_URL}?{query}")
    documents = parse_niti_reports(first_html)
    page_numbers = [
        int(value)
        for value in re.findall(r"(?:\?|&|&amp;)page=(\d+)", first_html)
    ]
    last_page = min(max(page_numbers, default=0), 50)
    if last_page:
        remaining = await asyncio.gather(
            *(
                fetch_text(f"{REPORTS_URL}?{query}&page={page_number}")
                for page_number in range(1, last_page + 1)
            )
        )
        for html in remaining:
            documents.extend(parse_niti_reports(html))
    return documents


async def scrape_niti() -> list[dict[str, Any]]:
    """Collect and deduplicate AI-related NITI Aayog reports."""
    results = await asyncio.gather(
        *(_search_niti(term) for term in SEARCH_TERMS), return_exceptions=True
    )
    documents: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for result in results:
        if isinstance(result, Exception):
            print(f"NITI query failed: {result}")
            continue
        for document in result:
            canonical_url = document["file_url"].strip().lower()
            if canonical_url not in seen_urls:
                seen_urls.add(canonical_url)
                documents.append(document)
    return documents
