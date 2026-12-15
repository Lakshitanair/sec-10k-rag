import re
import sys

from src.llm import generate
from src.search import Searcher
from src import llm

TOP_K = 5
PASSAGES_PER_COMPANY = 4  # when a question names several companies
NOT_FOUND = "NOT_FOUND"
COMPANY_NAMES = {"AAPL": "Apple", "MSFT": "Microsoft", "GOOGL": "Alphabet"}

ASK_COMPANY = (
    "Which company do you mean? I have the 10-K filings of Apple, Microsoft and "
    "Alphabet. Please name the company in your question."
)

SYSTEM = """You answer questions about company annual reports (SEC Form 10-K) using ONLY the numbered passages provided.

Rules:
- Use only facts stated in the passages. Never use outside knowledge.
- Cite every claim with the passage number in square brackets, like [1] or [2][3].
- Check the company, fiscal year, units (millions, thousands, or per-share dollars) and which table row a number belongs to before answering.
- Each company has its own fiscal year: Apple's ends in late September, Microsoft's on June 30, Alphabet's on December 31.
- If the question compares companies, give each company's figure separately with its own citation.
- If the passages do not contain the answer, reply with exactly: NOT_FOUND
- If the question is about a company or year the passages do not cover, reply with exactly: NOT_FOUND
- Be concise: 1 to 3 sentences (a comparison may use one sentence per company)."""


def format_passages(chunks):
    blocks = []
    for n, c in enumerate(chunks, start=1):
        blocks.append(f"[{n}] ({c['header']})\n{c['text']}")
    return "\n\n".join(blocks)


def answer_question(searcher, question, top_k=TOP_K):
    tickers = searcher.detect_companies(question)
    if not tickers:
        return {
            "question": question,
            "answer": ASK_COMPANY,
            "refused": True,
            "needs_company": True,
            "companies": [],
            "year_filter": None,
            "cited": [],
            "retrieved": [],
        }

    per_company = top_k if len(tickers) == 1 else PASSAGES_PER_COMPANY
    chunks = []
    years = {}
    for ticker in tickers:
        year = searcher.detect_year(question, ticker)
        years[ticker] = year
        hits = searcher.hybrid(question, per_company, year=year, ticker=ticker)
        chunks += [searcher.chunks[i] for i, _ in hits]

    user = f"Passages:\n\n{format_passages(chunks)}\n\nQuestion: {question}"
    text = generate(SYSTEM, user)
    refused = NOT_FOUND in text.upper()
    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text) if 1 <= int(n) <= len(chunks)})
    return {
        "question": question,
        "answer": text,
        "refused": refused,
        "needs_company": False,
        "companies": tickers,
        "year_filter": years[tickers[0]] if len(tickers) == 1 else None,
        "year_filters": years,
        "cited": [chunks[n - 1]["id"] for n in cited],
        "retrieved": [c["id"] for c in chunks],
    }


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "What were Apple's total net sales in fiscal 2025?"
    result = answer_question(Searcher(), question)
    print("companies:", result["companies"], "| year filter(s):", result.get("year_filters"))
    print("model:", llm.LAST_MODEL)
    print("answer:", result["answer"])
    print("cited chunks:", result["cited"])