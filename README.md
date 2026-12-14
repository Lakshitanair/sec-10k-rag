# SEC 10-K Q&A: cited answers over Apple's annual reports

A retrieval-augmented question answering system over Apple's last three 10-K filings (fiscal 2023, 2024, 2025). Every answer cites the filing passages it came from (company, fiscal year, section), and when the filings do not contain the answer the system says so instead of guessing.

**Live app:** https://sec-10k-rag-aymzs5xxwgmvk83bcekaxu.streamlit.app/
(free hosting, so the first load after idle time can take a minute)

| Answer with citations | Refusal when the filings don't say |
|---|---|
| ![answer](docs/app-answer.png) | ![not found](docs/app-notfound.png) |

## Why this project

Language models answer confidently even when they are wrong. For financial filings that is the worst failure: a made-up number looks exactly like a real one. This project is built around two questions:

1. Can the system find the right passage? (measured as retrieval hit rate)
2. When it should not answer, does it refuse? (measured as refusal accuracy)

## How it works

1. **Ingest.** The three 10-Ks are downloaded from SEC EDGAR, pinned by accession number, and parsed from inline-XBRL HTML into sections and blocks. Tables are kept as tables.
2. **Chunk.** Section-aware chunking (945 chunks). Headings start a new chunk, tables are split with their header rows repeated, and every chunk carries a header such as `Apple (AAPL), fiscal 2025 Form 10-K, Item 7, MD&A`.
3. **Retrieve.** Hybrid search: dense embeddings (`BAAI/bge-small-en-v1.5`) plus BM25 keyword search, merged with reciprocal rank fusion. A fiscal-year filter is applied when the question names a year (no year named means the latest filing).
4. **Generate.** The top 5 passages go to a Gemini model with instructions to answer only from the numbered passages, cite them like [1], and reply `NOT_FOUND` if the answer is absent.
5. **Serve.** Streamlit app with per-session and daily request limits.

## Evaluation

43 hand-written questions with answers checked against the raw filings: 34 answerable and 9 unanswerable (things Apple's 10-K does not say, such as iPhone unit sales or India-specific revenue). Each answerable question has key strings that must appear in the right year's passage.

### Retrieval (is the right passage in the top results?)

| Method | hit@1 | hit@5 | hit@10 |
|---|---|---|---|
| Dense only | 13/34 | 27/34 | 30/34 |
| Keyword (BM25) only | 20/34 | 25/34 | 29/34 |
| Hybrid | 14/34 | 33/34 | 33/34 |
| **Hybrid + year filter (used)** | 19/34 | **34/34** | 34/34 |
| Hybrid + year filter + cross-encoder reranker | 20/34 | 32/34 | 33/34 |

Hybrid search beats either method alone. I also tested a cross-encoder reranker: it improved hit@1 slightly but lowered hit@5, so I left it out of the final system.

### Answers (end to end, judged by an LLM)

| | Result |
|---|---|
| Answerable questions answered correctly | 33/34 |
| False refusals | 0/34 |
| Wrong answers | 1/34 |
| Correct answers with a valid citation | 33/33 |
| Unanswerable questions correctly refused | 9/9 |
| Hallucinated answers to unanswerable questions | 0/9 |

On the 19-question held-out set: 19/19 correct, 6/6 refusals correct.

The one miss ("When does Apple's fiscal year end?") is a strict reference answer: the system correctly said the last Saturday of September, but my reference also included a detail about fiscal 2023 that the question never asked for. I left it counted as a miss.

## Bugs found by evaluating, and fixed

- **Wrong year searched.** "fiscal 2023 10-K ... filed in March 2024" was filtered to 2024. Fixed by giving explicit fiscal-year phrases priority.
- **Headings glued to paragraphs.** A cash-position paragraph under "Liquidity and Capital Resources" was buried inside another chunk. Fixed with heading-aware chunking.
- **Vague questions failed.** "What does the company do and what are its main products?" returned NOT_FOUND because three years of near-identical text crowded the top 5. Fixed by labelling the opening Item 1 chunks as the company overview and defaulting to the latest filing when no year is named.
- **Silent failure on deployment.** A missing API key raised `SystemExit`, which the app did not catch, so the Ask button seemed to do nothing. Fixed by raising a visible error.

## Honest limitations

- **One company.** Apple only, three fiscal years.
- **Small, hand-written test set.** 43 questions is enough to catch bugs, not to claim a general accuracy figure. Near-perfect scores mostly mean the questions are answerable by good retrieval.
- **LLM judge.** Answers were graded by a Gemini model, not a human.
- **Partly tuned on test data.** The held-out set was written after the first tuning round, but fixing bugs it exposed means it is no longer fully unseen.
- **Free-tier model.** Gemini free tier is rate limited and falls back between models. Per Google's terms, free-tier content may be used to improve their products, so don't enter sensitive text.
- **No cross-year comparison.** With no year named the app searches only the latest filing.

## Run it locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# put GEMINI_API_KEY=your-key in a file named .env
streamlit run app/app.py
```

Evaluation: `python -m src.eval_retrieval` and `python -m src.eval_answers`.

## Stack

Python, sentence-transformers, rank-bm25, Gemini API, Streamlit, SEC EDGAR.