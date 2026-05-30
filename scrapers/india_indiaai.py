# scrapers/india_indiaai.py
import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup

async def scrape_indiaai():
    url = "https://indiaai.gov.in/news"
    documents = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        try:
            await page.goto(url, wait_until="networkidle", timeout=60000)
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
                                "source": "IndiaAI Portal"
                            })
                            seen_urls.add(href)
        except Exception as e:
            print(f"Error scraping IndiaAI: {e}")
        finally:
            await browser.close()
            
    return documents