# scrapers/india_rbi.py
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup

from .common import is_ai_relevant


SOURCE = "Reserve Bank of India (RBI)"
AUTHOR = "Reserve Bank of India"
TARGET_URLS = (
    ("https://www.rbi.org.in/Scripts/BS_ViewPublicationReport.aspx", "Reports"),
    ("https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx", "Press Releases"),
    ("https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12594&Mode=0", "Notifications"),
    ("https://www.rbi.org.in/Scripts/Regulations.aspx", "Regulations"),
)

async def scrape_rbi():
    documents = []
    seen_urls = set()
    
    blacklisted_words = ["skip to", "subscription", "sign in", "javascript", "training establishment", "contact us", "feedback", "help", "search", "home", "about", "privacy", "terms"]
    
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        for url, division in TARGET_URLS:
            try:
                print(f" -> Crawling sub-portal: {url}")
                await page.goto(url, wait_until="networkidle", timeout=60000)
                html_content = await page.content()
                soup = BeautifulSoup(html_content, 'html.parser')
                
                links = soup.find_all('a')
                
                for link in links:
                    text = link.get_text().strip()
                    href = link.get('href', '')
                    
                    if len(text) > 12:
                        lower_title = text.lower()
                        
                        is_clutter = any(clutter in lower_title for clutter in blacklisted_words)
                        relevant = is_ai_relevant(text)
                        
                        if relevant and not is_clutter:
                            if href.startswith('javascript:') or href == '#':
                                full_url = url 
                            else:
                                full_url = href if href.startswith('http') else f"https://www.rbi.org.in/Scripts/{href.lstrip('/')}"
                            
                            if full_url not in seen_urls:
                                if "report" in lower_title or "committee" in lower_title:
                                    doc_type = "Government report"
                                elif "direction" in lower_title or "circular" in lower_title:
                                    doc_type = "Agency policy"
                                elif "framework" in lower_title or "guideline" in lower_title:
                                    doc_type = "Policy statement"
                                else:
                                    doc_type = "Agency policy"
                                    
                                documents.append({
                                    "title": " ".join(text.split()),
                                    "url": full_url,
                                    "source": SOURCE,
                                    "author": AUTHOR,
                                    "published_date": "",
                                    "publisher": AUTHOR,
                                    "division": division,
                                    "document_type": doc_type,
                                    "language": "English",
                                    "source_page_url": url,
                                    "file_url": full_url,
                                    "file_type": "PDF" if ".pdf" in full_url.lower() else "Web page",
                                })
                                seen_urls.add(full_url)
                                
            except Exception as e:
                print(f"Error crawling node {url}: {e}")
                continue 
                
        await browser.close()
            
    return documents
