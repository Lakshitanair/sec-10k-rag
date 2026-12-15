import os
import sys
import time
from pathlib import Path

# Make "src" importable when running: streamlit run app/app.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

# On Streamlit Community Cloud, keys live in st.secrets; copy them to env vars
# so src/llm.py can read them the same way it does locally (.env).
try:
    for _key in ("GEMINI_API_KEY", "GEMINI_MODELS", "GEMINI_MODEL"):
        if _key in st.secrets:
            os.environ.setdefault(_key, str(st.secrets[_key]))
except Exception:
    pass  # no secrets configured (local run uses .env)

from src import llm  # noqa: E402
from src.answer import COMPANY_NAMES, answer_question  # noqa: E402
from src.search import Searcher  # noqa: E402

APP_VERSION = "multi-1"
MAX_QUESTIONS_PER_SESSION = 15
DAILY_LIMIT = 150  # across all visitors, protects the free API quota
EXAMPLES = [
    "What was Apple's cost of sales for Services in fiscal 2025?",
    "What were Microsoft's total revenue and net income in fiscal 2025?",
    "What was Alphabet's total long-term debt as of December 31, 2025?",
    "Compare Apple's and Microsoft's research and development expense in fiscal 2025.",
    "What one-time income tax charge did Apple record in fiscal 2024 related to the State Aid Decision?",
    "What was Microsoft's total revenue in fiscal 2019?",
]

st.set_page_config(page_title="10-K Q&A", page_icon="📄")


@st.cache_resource(show_spinner=False)
def get_searcher():
    return Searcher()


@st.cache_resource
def usage():
    return {"day": "", "count": 0}


def over_daily_limit():
    u = usage()
    today = time.strftime("%Y-%m-%d")
    if u["day"] != today:
        u["day"], u["count"] = today, 0
    return u["count"] >= DAILY_LIMIT


def peak_memory_mb():
    try:
        import resource  # Linux/macOS only

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except Exception:
        return None


def use_example(text):
    st.session_state.question = text


if "count" not in st.session_state:
    st.session_state.count = 0
if "question" not in st.session_state:
    st.session_state.question = ""

st.title("Ask Apple, Microsoft and Alphabet's 10-K filings")
st.caption(
    "Annual reports: Apple fiscal 2023-2025, Microsoft fiscal 2024-2026, Alphabet fiscal 2023-2025. "
    "Name the company in your question. Every answer cites the passages it used, and the "
    "system says Not found when the filings do not contain the answer."
)

st.write("Try an example:")
for i, example in enumerate(EXAMPLES):
    st.button(example, key=f"ex{i}", on_click=use_example, args=(example,))

question = st.text_input("Your question", key="question")
ask = st.button("Ask", type="primary")

# Results area sits right under the Ask button so it is visible without scrolling.
results_area = st.container()

if ask and not question.strip():
    results_area.info("Type a question above, or click one of the examples, then press Ask.")

if ask and question.strip():
    with results_area:
        if st.session_state.count >= MAX_QUESTIONS_PER_SESSION:
            st.warning("You have reached the question limit for this session.")
            st.stop()
        if over_daily_limit():
            st.warning("This demo has reached its daily question limit. Please come back tomorrow.")
            st.stop()
        st.session_state.count += 1
        usage()["count"] += 1

        started = time.time()
        status = st.status("Working...", expanded=True)
        try:
            status.write("Step 1/3: loading the search index (the first question can take a minute)...")
            searcher = get_searcher()
            status.write(f"Step 2/3: index ready ({time.time() - started:.0f}s). Searching the filings...")
            status.write("Step 3/3: asking the language model for a cited answer...")
            result = answer_question(searcher, question.strip())
            status.update(label="Done", state="complete", expanded=False)
        except (Exception, SystemExit) as exc:
            status.update(label="Failed", state="error", expanded=True)
            st.exception(exc)
            st.stop()
        elapsed = time.time() - started

        if result.get("needs_company"):
            st.info(result["answer"])
            st.stop()
        if result["refused"]:
            st.warning("Not found. The filings in this index do not answer that question.")
        else:
            st.markdown(result["answer"])

        years = result.get("year_filters", {})
        filters = ", ".join(
            f"{COMPANY_NAMES.get(t, t)} " + (f"fiscal {y}" if y else "all years")
            for t, y in years.items()
        )
        mem = peak_memory_mb()
        mem_text = f" | peak memory {mem:.0f} MB" if mem else ""
        st.caption(
            f"Filing filter: {filters or 'none'} | "
            f"model: {llm.LAST_MODEL} | {elapsed:.0f}s{mem_text}"
        )

        st.subheader("Sources")
        by_id = {c["id"]: c for c in searcher.chunks}
        for n, cid in enumerate(result["retrieved"], start=1):
            chunk = by_id[cid]
            cited = cid in result["cited"]
            label = f"[{n}] {chunk['header']}" + ("  (cited)" if cited else "")
            with st.expander(label, expanded=cited):
                st.text(chunk["text"])

st.caption(
    "Your question is sent to Google's Gemini API (free tier, which Google may use "
    "to improve its products). Please do not enter personal information."
)
st.caption(f"build {APP_VERSION}")