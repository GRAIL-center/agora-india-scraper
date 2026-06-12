# run.py
import asyncio
import json
from scrapers.india_indiaai import scrape_indiaai
from scrapers.rbi import scrape_rbi

async def main():
    print("Starting AGORA India Ingestion Pipeline...")
    
    #Run the specific scrapers
    print("Running IndiaAI scraper...")
    indiaai_docs = await scrape_indiaai()
    print("Running RBI scraper...")
    rbi_docs = await scrape_rbi()  
    
    # append more scrapers as created
    all_documents = indiaai_docs + rbi_docs
    
    print(f"Successfully collected {len(all_documents)} policy documents.")
    print(f"INDIAAI documents: {len(indiaai_docs)}")
    print(f"RBI documents: {len(rbi_docs)}")
    
    #Save everything to a JSON dataset
    output_filename = "agora_india_documents.json"
    with open(output_filename, "w", encoding="utf-8") as f:
        json.dump(all_documents, f, indent=4, ensure_ascii=False)
        
    print(f"Data saved securely to {output_filename}")

if __name__ == "__main__":
    asyncio.run(main())