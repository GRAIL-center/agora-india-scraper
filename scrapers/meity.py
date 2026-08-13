"""Scraper for AI policy documents published by MeitY."""

from __future__ import annotations

import asyncio
import os
from typing import Any
from urllib.parse import urlencode

from .common import clean_string, fetch_json, is_ai_relevant


BASE_URL = "https://www.meity.gov.in"
API_URL = f"{BASE_URL}/cms/wp-json/document/documents"
# This is the public key shipped in meity.gov.in's frontend, not a private secret.
PUBLIC_API_KEY = "4bW5t13453pa"
SEARCH_TERMS = ("artificial intelligence", "AI", "machine learning", "deepfake")
DOCUMENT_TYPES = {
    "Report": "Government report",
    "Act and policies": "Agency policy",
    "Publications": "Government publication",
    "Guidelines": "Policy statement",
}


def _first_file_url(file_data: dict[str, Any]) -> str:
    for key in (
        "pdf",
        "pdf_both",
        "pdf_hindi",
        "upload_document",
        "document_file",
        "file",
    ):
        value = file_data.get(key)
        if isinstance(value, dict) and value.get("url"):
            return clean_string(value["url"])
        if isinstance(value, str) and value.startswith("http"):
            return clean_string(value)
    return clean_string(file_data.get("external_link"))


def _detail_url(post: dict[str, Any], document_type: str) -> str:
    slug_by_type = {
        "Report": "reports",
        "Act and policies": "act-and-policies",
        "Publications": "publications",
        "Guidelines": "guidelines",
    }
    section = slug_by_type.get(document_type, "reports")
    # MeitY's detail URLs contain an opaque, frontend-generated ID and have
    # changed across site migrations. The stable section URL is preferable as
    # provenance; ``file_url`` always points to the actual document.
    return f"{BASE_URL}/documents/{section}" if section != "reports" else f"{BASE_URL}/documents"


def parse_meity_response(payload: dict[str, Any], document_type: str) -> list[dict[str, Any]]:
    """Flatten MeitY's grouped CMS records into one row per source file."""
    documents: list[dict[str, Any]] = []
    for post in payload.get("posts", []):
        acf = post.get("acf_data") or {}
        group_title = clean_string(acf.get("title") or post.get("post_title"))
        files = acf.get("file")
        if not isinstance(files, list) or not files:
            files = [acf]

        for file_data in files:
            if not isinstance(file_data, dict):
                continue
            title = clean_string(file_data.get("title") or group_title)
            searchable = " ".join((title, group_title, clean_string(file_data.get("content"))))
            if not is_ai_relevant(searchable):
                continue

            file_url = _first_file_url(file_data)
            if not file_url:
                continue
            year = clean_string(
                file_data.get("file_year")
                or file_data.get("year")
                or acf.get("year")
            )
            language_value = file_data.get("language") or file_data.get("Language") or []
            if isinstance(language_value, list):
                language = ", ".join(clean_string(item) for item in language_value if item)
            else:
                language = clean_string(language_value)

            documents.append(
                {
                    "title": title,
                    "url": file_url,
                    "source_page_url": _detail_url(post, document_type),
                    "file_url": file_url,
                    "source": "Ministry of Electronics and Information Technology (MeitY)",
                    "publisher": "Ministry of Electronics and Information Technology, Government of India",
                    "document_type": DOCUMENT_TYPES.get(document_type, "Agency policy"),
                    "author": "Ministry of Electronics and Information Technology, Government of India",
                    "published_date": year,
                    "language": language or "English",
                    "file_type": "PDF" if ".pdf" in file_url.lower() else "Web page",
                    "division": clean_string(acf.get("report_category")),
                }
            )
    return documents


async def _search_meity(document_type: str, search_term: str) -> list[dict[str, Any]]:
    params = urlencode(
        {
            "type": document_type,
            "limit": 100,
            "page": 1,
            "search": search_term,
        }
    )
    headers = {
        "apikey": os.environ.get("MEITY_API_KEY", PUBLIC_API_KEY),
        "Content-Type": "application/json",
    }
    payload = await fetch_json(f"{API_URL}?{params}", headers=headers)
    documents = parse_meity_response(payload, document_type)

    total_pages = int(payload.get("total_pages") or 1)
    for page_number in range(2, total_pages + 1):
        page_params = urlencode(
            {
                "type": document_type,
                "limit": 100,
                "page": page_number,
                "search": search_term,
            }
        )
        page_payload = await fetch_json(f"{API_URL}?{page_params}", headers=headers)
        documents.extend(parse_meity_response(page_payload, document_type))
    return documents


async def scrape_meity() -> list[dict[str, Any]]:
    """Collect and deduplicate AI-related MeitY documents."""
    results = await asyncio.gather(
        *(
            _search_meity(document_type, term)
            for document_type in DOCUMENT_TYPES
            for term in SEARCH_TERMS
        ),
        return_exceptions=True,
    )

    documents: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for result in results:
        if isinstance(result, Exception):
            print(f"MeitY query failed: {result}")
            continue
        for document in result:
            canonical_url = document["file_url"].strip().lower()
            if canonical_url not in seen_urls:
                seen_urls.add(canonical_url)
                documents.append(document)
    return documents
