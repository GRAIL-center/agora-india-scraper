# run.py
import asyncio
import json
from scrapers.india_indiaai import scrape_indiaai

async def main():
    print("Starting AGORA India Ingestion Pipeline...")
    
    #Run the specific scrapers
    indiaai_docs = await scrape_indiaai()
    
    # append more scrapers as created
    all_documents = indiaai_docs
    
    print(f"Successfully collected {len(all_documents)} policy documents.")
    
    #Save everything to a JSON dataset
    output_filename = "agora_india_documents.json"
    with open(output_filename, "w", encoding="utf-8") as f:
        json.dump(all_documents, f, indent=4, ensure_ascii=False)
        
    print(f"Data saved securely to {output_filename}")

if __name__ == "__main__":
    asyncio.run(main())