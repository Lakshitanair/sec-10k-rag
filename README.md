# SEC 10-K Q&A: cited answers over Apple, Microsoft and Alphabet filings

A retrieval-augmented question answering system over the last three annual reports (Form 10-K) of Apple, Microsoft and Alphabet. Every answer cites the filing passages it came from (company, fiscal year, section). When the filings do not contain the answer, the system says so instead of guessing.

**Live app:** https://sec-10k-rag-aymzs5xxwgmvk83bcekaxu.streamlit.app/
(free hosting, so the first load after idle time can take a minute)

![Home screen](docs/app-home.jpeg)

| Answer with citations | Refusal when the filings don't say |
|---|---|
| ![answer](docs/app-answer.png) | ![not found](docs/app-notfound.png) |

## Why this project

Language models answer confidently even when they are wrong. For financial filings that is the worst failure: a made-up number looks exactly like a real one. This project is built around two measurable questions:

1. Can the system find the right passage? (retrieval hit rate)
2. When it should not answer, does it refuse? (refusal accuracy)

## Corpus

| Company | Filings | Fiscal year ends |
|---|---|---|
| Apple | fiscal 2023, 2024, 2025 | late September |
| Microsoft | fiscal 2024, 2025, 2026 | June 30 |
| Alphabet | fiscal 2023, 2024, 2025 | December 31 |

Filings are downloaded from SEC EDGAR and pinned by accession number. That gives 9 filings and 4,394 chunks.

## How it works

1. **Ingest.** Inline-XBRL HTML is parsed into sections (Items) and blocks. Tables are kept as tables. Each company needed its own parsing fixes (see below).
2. **Chunk.** Section-aware chunking: headings start a new chunk, tables are split with their header rows repeated, and every chunk carries a header such as `Microsoft (MSFT), fiscal 2026 Form 10-K, Item 7, MD&A`.
3. **Detect the company and year.** The question is matched against company and product names (for example "Azure" means Microsoft). A fiscal year is read from the question; with no year, the company's latest filing is used. A question that names no company is not guessed: the app asks which company is meant. A question naming several companies searches each one.
4. **Retrieve.** Hybrid search inside the chosen filings: dense embeddings (`BAAI/bge-small-en-v1.5`) plus BM25 keyword search, merged with reciprocal rank fusion.
5. **Generate.** The top passages go to a Gemini model with instructions to answer only from the numbered passages, cite them like [1], and reply `NOT_FOUND` if the answer is absent.
6. **Serve.** Streamlit app with per-session and daily request limits.

## Evaluation

60 hand-written questions, with every answer checked against the raw filings: 46 answerable (34 Apple, 5 Microsoft, 7 Alphabet) and 14 unanswerable (things the filings do not say, such as revenue in a year not covered, daily search queries, or Teams monthly users). Each answerable question has key strings that must appear in the right company's and year's passage. 31 of the questions were written after the system was built and tuned and count as held-out.

### Retrieval: is the right passage in the top results? (46 answerable questions)

| Method | hit@1 | hit@5 | hit@10 |
|---|---|---|---|
| Dense only | 16/46 | 33/46 | 36/46 |
| Keyword (BM25) only | 25/46 | 35/46 | 40/46 |
| Hybrid | 20/46 | 42/46 | 44/46 |
| **Hybrid + company/year filter (used)** | 27/46 | **44/46** | 45/46 |
| Hybrid + filter + cross-encoder reranker | 27/46 | 43/46 | 44/46 |

On the 31 held-out questions the used method gets 29/31 at hit@5. Hybrid beats either search method alone, and the reranker I tried did not help, so it is not in the final system.

### Answers (end to end, judged by an LLM)

| | Result |
|---|---|
| Answerable questions answered correctly | 44/46 (held-out: 29/31) |
| False refusals | 0/46 |
| Correct answers with a valid citation | 43/44 |
| Unanswerable questions correctly refused | 14/14 |
| Hallucinated answers to unanswerable questions | 0/14 |

Adding two companies tripled the corpus (945 to 4,394 chunks). All 34 original Apple questions were still answered correctly.

**The two wrong answers:**
- *"What kinds of hardware does Microsoft say it invests in?"*: a real miss. The right passage is a risk-factor sentence, and retrieval ranked generic R&D passages above it, so the model never saw it.
- *"How much 2025 US dollar notes did Alphabet have outstanding?"*: the system's answer ($22,500 million) is correct, but my reference answer included an extra detail and the judge marked the shorter answer wrong. I left it counted as a miss.

## Bugs found by evaluating, and fixed

- **Wrong year searched.** "fiscal 2023 10-K ... filed in March 2024" was filtered to 2024. Fixed by giving explicit fiscal-year phrases priority.
- **Headings glued to paragraphs.** A cash-position paragraph was buried inside another chunk. Fixed with heading-aware chunking.
- **Vague questions failed.** "What does the company do?" returned NOT_FOUND because near-identical text from several years crowded the top results. Fixed by labelling the opening business-description chunks and defaulting to the latest filing.
- **Silent failure on deployment.** A missing API key raised `SystemExit`, which the app did not catch, so the Ask button seemed to do nothing.
- **Alphabet sections missed.** Alphabet writes headings as `ITEM 1.BUSINESS` with no space, so the parser found 3 sections instead of 24. Fixed in the heading pattern.
- **Microsoft page breaks in the text.** Every page left a bare page number and a repeated `PART I` header inside the text. Stripped in the parser.

## Honest limitations

- **Three companies, three years each.** Fiscal years differ by company (Microsoft's ends in June), so "fiscal 2025" means each company's own year.
- **Small, hand-written test set.** 60 questions is enough to catch bugs, not to claim a general accuracy figure. Near-perfect scores partly mean the questions are answerable by good retrieval.
- **Comparison questions are not in the evaluation.** Questions naming two companies work (spot-checked, for example Apple versus Microsoft R&D expense), but I have not measured them.
- **LLM judge.** Answers were graded by a Gemini model, not a human.
- **Partly tuned on test data.** Bug fixes were guided by the early questions, and the Microsoft and Alphabet questions were written after the system was built.
- **Company detection is name matching.** A question with no company name gets a "which company?" reply, and an unusual way of referring to a company may be missed.
- **No year named means latest filing only.** Questions about an older year need that year in the question.
- **Free-tier model.** Gemini's free tier is rate limited and the app falls back between models. Google may use free-tier content to improve its products, so don't enter sensitive text.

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