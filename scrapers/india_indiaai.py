# scrapers/india_indiaai.py
import re

from playwright.async_api import async_playwright
from bs4 import BeautifulSoup


SOURCE_URL = "https://indiaai.gov.in/news"
SOURCE = "IndiaAI Portal"
AUTHOR = "IndiaAI"


def _document_metadata(url: str, link_text: str) -> dict[str, str]:
    """Derive stable metadata from an IndiaAI result link."""
    if "/research-reports/" in url:
        division = "Research Reports"
        document_type = "Research report"
    elif "/ai-standards/" in url:
        division = "AI Standards"
        document_type = "Standard"
    else:
        division = "News"
        document_type = "News article"

    date_match = re.search(
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
        r"\s+\d{1,2},\s+\d{4}\b",
        link_text,
        re.IGNORECASE,
    )
    return {
        "author": AUTHOR,
        "published_date": date_match.group(0) if date_match else "",
        "publisher": AUTHOR,
        "division": division,
        "document_type": document_type,
        "language": "English",
        "source_page_url": SOURCE_URL,
        "file_url": url,
        "file_type": "Web page",
    }


async def scrape_indiaai():
    documents = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        try:
            await page.goto(SOURCE_URL, wait_until="networkidle", timeout=60000)
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            links = soup.find_all('a')
            
            seen_urls = set()
            for link in links:
                text = link.get_text().strip()
                href = link.get('href')
                
                if len(text) > 20 and href:
                    if "/news/" in href or "/research-reports/" in href or "/ai-standards/" in href:
                        if href not in seen_urls:
                            full_url = href if href.startswith('http') else f"https://indiaai.gov.in{href}"
                            documents.append({
                                "title": " ".join(text.split()),
                                "url": full_url,
                                "source": SOURCE,
                                **_document_metadata(full_url, text),
                            })
                            seen_urls.add(href)
        except Exception as e:
            print(f"Error scraping IndiaAI: {e}")
        finally:
            await browser.close()
            
    return documents
