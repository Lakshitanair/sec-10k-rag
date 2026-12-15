import json
import re
import sys

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

from src.chunk import INDEX_DIR
from src.index import MODEL_NAME, embed_text

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RRF_K = 60
FISCAL_RE = re.compile(
    r"\b(?:fiscal(?:\s+year)?|FY)\s*(20[12]\d)\b|\b(20[12]\d)\s+(?:Form\s+)?10-K", re.I
)
YEAR_RE = re.compile(r"\b(20[12]\d)\b(?!-\d)")

# How a question can refer to each company
COMPANY_PATTERNS = {
    "AAPL": re.compile(r"\b(apple|aapl|iphone|ipad|apple watch|airpods|app store)\b", re.I),
    "MSFT": re.compile(
        r"\b(microsoft|msft|azure|windows|xbox|linkedin|github|copilot|microsoft 365|office 365)\b",
        re.I,
    ),
    "GOOGL": re.compile(
        r"\b(alphabet|googl|goog|google|youtube|waymo|deepmind|android|chrome)\b", re.I
    ),
}


def tokenize(text):
    return re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", text.lower())


class Searcher:
    def __init__(self):
        self.chunks = json.loads((INDEX_DIR / "chunks.json").read_text(encoding="utf-8"))
        self.emb = np.load(INDEX_DIR / "embeddings.npy")
        self.years = np.array([c["fiscal_year"] for c in self.chunks])
        # chunk ids look like "AAPL-FY2025-0195": the ticker is the first part
        self.tickers = np.array([c["id"].split("-")[0] for c in self.chunks])
        self.model = SentenceTransformer(MODEL_NAME)
        self.bm25 = BM25Okapi([tokenize(embed_text(c)) for c in self.chunks])
        self.reranker = None

    def detect_companies(self, query):
        """Tickers of the companies the question mentions (empty if none)."""
        return [t for t, pattern in COMPANY_PATTERNS.items() if pattern.search(query)]

    def detect_year(self, query, ticker=None):
        """Filing year to search. Named year if that company has it, else its latest."""
        if ticker is None:
            available = set(self.years.tolist())
        else:
            available = set(self.years[self.tickers == ticker].tolist())
        explicit = [int(a or b) for a, b in FISCAL_RE.findall(query)]
        years = explicit or [int(y) for y in YEAR_RE.findall(query)]
        if not years:
            return max(available)  # no year asked: use the company's most recent filing
        if max(years) in available:
            return max(years)
        return None  # a year we don't have: search all of the company's filings

    def _top(self, scores, k, year, ticker):
        mask = np.ones(len(scores), dtype=bool)
        if year is not None:
            mask &= self.years == year
        if ticker is not None:
            mask &= self.tickers == ticker
        scores = np.where(mask, scores, -np.inf)
        top = np.argsort(-scores)[:k]
        return [(int(i), float(scores[i])) for i in top if np.isfinite(scores[i])]

    def dense(self, query, k=20, year=None, ticker=None):
        q = self.model.encode(QUERY_PREFIX + query, normalize_embeddings=True)
        return self._top(self.emb @ q, k, year, ticker)

    def keyword(self, query, k=20, year=None, ticker=None):
        return self._top(self.bm25.get_scores(tokenize(query)), k, year, ticker)

    def hybrid(self, query, k=20, year=None, ticker=None):
        fused = {}
        for results in (
            self.dense(query, 50, year, ticker),
            self.keyword(query, 50, year, ticker),
        ):
            for rank, (i, _) in enumerate(results):
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + rank + 1)
        top = sorted(fused.items(), key=lambda kv: -kv[1])[:k]
        return [(i, s) for i, s in top]

    def rerank(self, query, results, k=20):
        if self.reranker is None:
            self.reranker = CrossEncoder(RERANK_MODEL)
        pairs = [(query, embed_text(self.chunks[i])) for i, _ in results]
        scores = self.reranker.predict(pairs)
        order = np.argsort(-scores)[:k]
        return [(results[j][0], float(scores[j])) for j in order]


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "What were Apple's total net sales in fiscal 2025?"
    searcher = Searcher()
    tickers = searcher.detect_companies(query)
    if not tickers:
        print("no company named in the question")
    for ticker in tickers:
        year = searcher.detect_year(query, ticker)
        print(f"{ticker} year filter: {year}")
        candidates = searcher.hybrid(query, 30, year, ticker)
        for rank, (i, score) in enumerate(searcher.rerank(query, candidates, 5), start=1):
            c = searcher.chunks[i]
            print(f"{rank}. FY{c['fiscal_year']} Item {c['item']} ({c['kind']}) score={score:.3f}")
            print("   " + c["text"][:200].replace("\n", " "))