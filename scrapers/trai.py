import asyncio
import re
from datetime import datetime
from urllib.parse import parse_qs, urljoin, urlparse

from playwright.async_api import async_playwright
from bs4 import BeautifulSoup

from .common import is_ai_relevant


BASE_URL = "https://www.trai.gov.in"
SOURCE = "Telecom Regulatory Authority of India (TRAI)"
AUTHOR = "Telecom Regulatory Authority of India"

# (path, division label, document_type)
# Every path below appears in TRAI's site navigation. The Regulations page's
# markup was checked directly; the other listings sit in the same
# /release-publication/ family and are expected to share it, but verify them.
TARGET_URLS = (
    ("/release-publication/regulations", "Regulations", "Agency policy"),
    ("/release-publication/consultation", "Consultation Papers", "Consultation paper"),
    ("/release-publication/recommendation", "Recommendations", "Policy statement"),
    ("/release-publication/directions", "Directions", "Agency policy"),
    ("/release-publication/consolidated-regulations/telecom", "Consolidated Regulations (Telecom)", "Agency policy"),
    ("/release-publication/consolidated-regulations/broadcasting", "Consolidated Regulations (Broadcasting)", "Agency policy"),
    ("/release-publication/standing-directions/broadband-and-policy-analysis", "Standing Directions", "Agency policy"),
    ("/release-publication/standing-directions/broadcasting-and-cable-services", "Standing Directions", "Agency policy"),
    ("/release-publication/standing-directions/financial-and-economic-analysis", "Standing Directions", "Agency policy"),
    ("/release-publication/standing-directions/network-spectrum-and-licensing", "Standing Directions", "Agency policy"),
    ("/release-publication/standing-directions/quality-of-Service", "Standing Directions", "Agency policy"),
    ("/release-publication/miscellaneous", "Miscellaneous", "Agency policy"),
    ("/release-publication/reports/study-paper", "Study Reports", "Government report"),
    ("/notifications/press-release", "Press Releases", "Press release"),
    # Topic pages likely to carry AI-adjacent material. Structure unverified,
    # so they are disabled until you have checked them:
    # ("/telecom/cloud-computing", "Cloud Computing", "Policy statement"),
    # ("/telecom/data-centres", "Data Centres", "Policy statement"),
    # ("/telecom/net-neutrality", "Net Neutrality", "Policy statement"),
)

MAX_PAGES_PER_SECTION = 30   # hard cap in case the "last page" link is missing
PAGE_DELAY_SECONDS = 1.0     # be polite to a government server

DATE_RE = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")
SKIP_LINE_RE = re.compile(r"^(share|view all|\d+)$|^download", re.IGNORECASE)
FILE_EXTENSIONS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip")

LEGAL_TITLE_RE = re.compile(
    r"\b(regulations?|order|directions?|amendment)\b", re.IGNORECASE
)
EXCLUDE_TITLE_RE = re.compile(r"\b(corrigendum|corrigenda|notification\s*-)", re.IGNORECASE)

def _iso_date(raw: str) -> str:
    try:
        return datetime.strptime(raw, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return ""


def _last_page_index(soup: BeautifulSoup) -> int:
    """TRAI pagination is 0-indexed (?page=1 is the second page)."""
    link = soup.select_one('a[title="Go to last page"]')
    if link and link.get("href"):
        try:
            return int(parse_qs(urlparse(link["href"]).query)["page"][0])
        except (KeyError, ValueError, IndexError):
            pass
    return MAX_PAGES_PER_SECTION - 1


def _listing_rows(soup: BeautifulSoup):
    """Leaf-most rows (tr / li / .views-row) that contain a dd/mm/yyyy date."""
    candidates = [
        row for row in soup.select("tr, li, .views-row")
        if DATE_RE.search(row.get_text(" ", strip=True))
    ]
    ancestor_ids = {id(parent) for row in candidates for parent in row.parents}
    return [row for row in candidates if id(row) not in ancestor_ids]


def _pick_link(row, page_url: str) -> str:
    anchors = [a for a in row.find_all("a", href=True)
               if not a["href"].startswith(("#", "javascript:", "mailto:"))]

    # 1. Direct file download
    for a in anchors:
        href = a["href"].lower().split("?")[0]
        if href.endswith(FILE_EXTENSIONS) or "/sites/default/files/" in href:
            return urljoin(BASE_URL, a["href"])
    # 2. Any non-"View All" detail link (e.g. press releases)
    for a in anchors:
        if a.get_text(strip=True).lower() not in ("view all", "share"):
            return urljoin(BASE_URL, a["href"])
    # 3. "View All" amendments page
    if anchors:
        return urljoin(BASE_URL, anchors[0]["href"])
    return page_url


def _parse_row(row, page_url: str):
    lines = [l for l in row.get_text("\n", strip=True).split("\n") if l.strip()]

    date_idx = next((i for i, l in enumerate(lines) if DATE_RE.search(l)), None)
    if date_idx is None:
        return None

    # Subject sits between the S. No and the release date
    title_lines = [l for l in lines[:date_idx] if not SKIP_LINE_RE.match(l.strip())]
    title = " ".join(" ".join(title_lines).split())
    if not title:
        return None

    published = _iso_date(DATE_RE.search(lines[date_idx]).group(1))
    return title, published, _pick_link(row, page_url)


async def scrape_trai():
    documents = []
    seen_urls = set()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()

        for path, division, doc_type in TARGET_URLS:
            section_url = f"{BASE_URL}{path}"
            page_index = 0
            last_index = MAX_PAGES_PER_SECTION - 1

            while page_index <= min(last_index, MAX_PAGES_PER_SECTION - 1):
                page_url = section_url if page_index == 0 else f"{section_url}?page={page_index}"
                try:
                    print(f" -> Crawling TRAI: {page_url}")
                    # networkidle can hang on analytics beacons; the content is server-rendered
                    await page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                    soup = BeautifulSoup(await page.content(), "html.parser")
                except Exception as e:
                    print(f"Error crawling {page_url}: {e}")
                    break

                if page_index == 0:
                    last_index = _last_page_index(soup)

                rows = _listing_rows(soup)
                if not rows:
                    break

                for row in rows:
                    parsed = _parse_row(row, page_url)
                    if not parsed:
                        continue
                    title, published, full_url = parsed
                    if not LEGAL_TITLE_RE.search(title) or EXCLUDE_TITLE_RE.search(title):
                        continue

                    if not is_ai_relevant(title):
                        continue
                    if full_url in seen_urls:
                        continue
                    seen_urls.add(full_url)

                    documents.append({
                        "title": title,
                        "url": full_url,
                        "source": SOURCE,
                        "author": AUTHOR,
                        "published_date": published,
                        "publisher": AUTHOR,
                        "division": division,
                        "document_type": doc_type,
                        "language": "English",
                        "source_page_url": page_url,
                        "file_url": full_url,
                        "file_type": "PDF" if full_url.lower().split("?")[0].endswith(".pdf") else "Web page",
                    })

                page_index += 1
                await asyncio.sleep(PAGE_DELAY_SECONDS)

        await browser.close()

    return documents