import unittest

from scrapers.common import (
    AI_SEARCH_TERMS,
    CANONICAL_METADATA_FIELDS,
    normalize_document,
)
from scrapers.india_indiaai import SOURCE_URL, _document_metadata
from scrapers.meity import SEARCH_TERMS as MEITY_SEARCH_TERMS
from scrapers.niti import SEARCH_TERMS as NITI_SEARCH_TERMS


class SearchTermTests(unittest.TestCase):
    def test_keyword_search_sources_share_one_term_list(self):
        self.assertIs(MEITY_SEARCH_TERMS, AI_SEARCH_TERMS)
        self.assertIs(NITI_SEARCH_TERMS, AI_SEARCH_TERMS)


class MetadataNormalizationTests(unittest.TestCase):
    def test_indiaai_record_has_complete_standard_metadata(self):
        url = "https://indiaai.gov.in/news/example-ai-story"
        raw = {
            "title": "Example AI Story Sep 11, 2024 INDIA",
            "url": url,
            "source": "IndiaAI Portal",
            **_document_metadata(url, "Example AI Story Sep 11, 2024 INDIA"),
        }

        document = normalize_document(raw)

        self.assertTrue(all(field in document for field in CANONICAL_METADATA_FIELDS))
        self.assertEqual(tuple(document)[: len(CANONICAL_METADATA_FIELDS)], CANONICAL_METADATA_FIELDS)
        self.assertEqual(document["author"], "IndiaAI")
        self.assertEqual(document["publisher"], "IndiaAI")
        self.assertEqual(document["published_date"], "2024-09-11")
        self.assertEqual(document["division"], "News")
        self.assertEqual(document["document_type"], "News article")
        self.assertEqual(document["source_page_url"], SOURCE_URL)
        self.assertEqual(document["file_url"], url)
        self.assertEqual(document["file_type"], "Web page")

    def test_rbi_defaults_fill_author_publisher_and_direct_link(self):
        url = "https://www.rbi.org.in/Scripts/example.aspx"
        document = normalize_document(
            {
                "title": "AI policy",
                "url": url,
                "source": "Reserve Bank of India (RBI)",
                "file_type": "text/html",
            }
        )

        self.assertEqual(document["author"], "Reserve Bank of India")
        self.assertEqual(document["publisher"], "Reserve Bank of India")
        self.assertEqual(document["source_page_url"], url)
        self.assertEqual(document["file_url"], url)
        self.assertEqual(document["file_type"], "Web page")

    def test_pdf_and_month_date_are_normalized(self):
        url = "https://www.niti.gov.in/files/strategy.pdf"
        document = normalize_document(
            {
                "title": "National Strategy for Artificial Intelligence",
                "source": "NITI Aayog",
                "url": url,
                "published_date": "June, 2018",
            }
        )

        self.assertEqual(document["published_date"], "2018-06")
        self.assertEqual(document["file_url"], url)
        self.assertEqual(document["file_type"], "PDF")

    def test_embedded_iso_timestamp_is_reduced_to_date(self):
        document = normalize_document(
            {
                "title": "AI policy",
                "source": "IndiaAI Portal",
                "url": "https://indiaai.gov.in/news/ai-policy",
                "published_date": "2025-01-14T09:30:00+05:30",
            }
        )

        self.assertEqual(document["published_date"], "2025-01-14")

    def test_non_metadata_fields_survive_normalization(self):
        document = normalize_document(
            {
                "title": "AI policy",
                "source": "IndiaAI Portal",
                "url": "https://indiaai.gov.in/news/ai-policy",
                "agora_scope_decision": "include",
            }
        )

        self.assertEqual(document["agora_scope_decision"], "include")


if __name__ == "__main__":
    unittest.main()
