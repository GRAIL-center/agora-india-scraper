import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup

async def main():
    url = "https://indiaai.gov.in/news"
    print(f"Launching automated browser to visit {url}...")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        try:
            await page.goto(url, wait_until="networkidle", timeout=60000)
            print("Successfully loaded page! Extracting document links...")
            
            html_content = await page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            links = soup.find_all('a')
            
            print("\n--- Cleaned Agora Document & Link Targets ---")
            count = 1
            seen_urls = set()
            
            for link in links:
                text = link.get_text().strip()
                href = link.get('href')
                

                if len(text) > 20 and href:
                    if "/news/" in href or "/research-reports/" in href or "/ai-standards/" in href:
                        if href not in seen_urls:
                            full_url = href if href.startswith('http') else f"https://indiaai.gov.in{href}"
                            clean_title = " ".join(text.split())
            
                            print(f"{count}. Title: {clean_title}")
                            print(f"   URL: {full_url}\n")
            
                            seen_urls.add(href)
                            count += 1
                        
        except Exception as e:
            print(f"An error occurred: {e}")
            
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(main())