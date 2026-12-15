"""The exact filings this project uses.

Filings are pinned by accession number so the document set never changes
underneath us, even when a company files a newer 10-K.
"""

COMPANIES = {
    "AAPL": {"name": "Apple", "cik": "0000320193"},
    "MSFT": {"name": "Microsoft", "cik": "0000789019"},
    "GOOGL": {"name": "Alphabet", "cik": "0001652044"},
}

PINNED_FILINGS = [
    # Apple (fiscal year ends late September)
    {"ticker": "AAPL", "cik": "0000320193", "fiscal_year": 2025, "accession_number": "0000320193-25-000079"},
    {"ticker": "AAPL", "cik": "0000320193", "fiscal_year": 2024, "accession_number": "0000320193-24-000123"},
    {"ticker": "AAPL", "cik": "0000320193", "fiscal_year": 2023, "accession_number": "0000320193-23-000106"},
    # Microsoft (fiscal year ends June 30)
    {"ticker": "MSFT", "cik": "0000789019", "fiscal_year": 2026, "accession_number": "0001193125-26-323660"},
    {"ticker": "MSFT", "cik": "0000789019", "fiscal_year": 2025, "accession_number": "0000950170-25-100235"},
    {"ticker": "MSFT", "cik": "0000789019", "fiscal_year": 2024, "accession_number": "0000950170-24-087843"},
    # Alphabet (fiscal year ends December 31)
    {"ticker": "GOOGL", "cik": "0001652044", "fiscal_year": 2025, "accession_number": "0001652044-26-000018"},
    {"ticker": "GOOGL", "cik": "0001652044", "fiscal_year": 2024, "accession_number": "0001652044-25-000014"},
    {"ticker": "GOOGL", "cik": "0001652044", "fiscal_year": 2023, "accession_number": "0001652044-24-000022"},
]