import html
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

APP_VERSION = "multi-2"
MAX_QUESTIONS_PER_SESSION = 15
DAILY_LIMIT = 150  # across all visitors, protects the free API quota

COVERAGE = [
    ("Apple", "FY2023-25"),
    ("Microsoft", "FY2024-26"),
    ("Alphabet", "FY2023-25"),
]

# (short label on the button, full question that is sent)
EXAMPLES = [
    ("Apple: cost of Services", "What was Apple's cost of sales for Services in fiscal 2025?"),
    ("Microsoft: revenue and net income", "What were Microsoft's total revenue and net income in fiscal 2025?"),
    ("Alphabet: long-term debt", "What was Alphabet's total long-term debt as of December 31, 2025?"),
    ("Compare: Apple vs Microsoft R&D", "Compare Apple's and Microsoft's research and development expense in fiscal 2025."),
    ("Apple: State Aid tax charge", "What one-time income tax charge did Apple record in fiscal 2024 related to the State Aid Decision?"),
    ("Microsoft: currency impact", "How did foreign exchange rate fluctuations affect Microsoft's reported revenue and expenses from international operations in fiscal year 2024?"),
]

CSS = """
<style>
.block-container { max-width: 820px; padding-top: 4.5rem; padding-bottom: 3rem; }
.hero .eyebrow { font-size: .72rem; letter-spacing: .14em; text-transform: uppercase;
  color: #5CC4A3; font-weight: 600; margin-bottom: .5rem; }
.hero h1 { font-family: Georgia, 'Times New Roman', serif; font-size: 2.7rem; line-height: 1.1;
  font-weight: 600; margin: 0 0 .7rem 0; padding: 0; color: #F2F5F3; }
.hero p { font-size: 1.02rem; color: #A3AFA9; max-width: 40rem; margin: 0 0 1rem 0; line-height: 1.55; }
.chips { display: flex; flex-wrap: wrap; gap: .5rem; margin-bottom: .4rem; }
.chip { border: 1px solid #2C3733; background: #18201D; border-radius: 999px;
  padding: .25rem .85rem; font-size: .82rem; color: #C9D3CE; }
.chip b { color: #5CC4A3; margin-right: .35rem; font-weight: 600; }
.section-label { font-size: .72rem; letter-spacing: .12em; text-transform: uppercase;
  color: #8C9893; font-weight: 600; margin: 1.7rem 0 .55rem 0; }
.hint { font-size: .85rem; color: #8C9893; margin: .35rem 0 .8rem 0; }
div[data-testid="stButton"] button { border-radius: 10px; border: 1px solid #2C3733;
  background: #18201D; color: #E6ECE8; font-weight: 500; }
div[data-testid="stButton"] button:hover { border-color: #5CC4A3; color: #5CC4A3; }
div[data-testid="stButton"] button[kind="primary"] { background: #2A7D68; color: #FFFFFF;
  border-color: #2A7D68; padding: .5rem 1.8rem; }
div[data-testid="stButton"] button[kind="primary"]:hover { background: #339680; color: #FFFFFF; border-color: #339680; }
div[data-testid="stTextInput"] input { border-radius: 10px; padding: .75rem .95rem; font-size: 1rem;
  border: 1px solid #2C3733; }
div[data-testid="stExpander"] { border-radius: 10px; background: #18201D; border-color: #2C3733; }
.meta { font-size: .78rem; color: #8C9893; margin-top: .6rem; }
.footer { font-size: .76rem; color: #7F8B86; margin-top: 2.2rem; line-height: 1.5; }
</style>
"""

st.set_page_config(page_title="10-K Q&A", page_icon="📄")
st.markdown(CSS, unsafe_allow_html=True)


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

# ---- Header ---------------------------------------------------------------
chips = "".join(
    f'<span class="chip"><b>{html.escape(name)}</b>{html.escape(years)}</span>'
    for name, years in COVERAGE
)
st.markdown(
    f"""
<div class="hero">
  <div class="eyebrow">SEC Form 10-K &middot; Cited Q&amp;A</div>
  <h1>Ask the annual reports</h1>
  <p>Plain-English questions about the latest annual filings of Apple, Microsoft and
  Alphabet. Every answer points to the passages it came from, and the system says so
  when the filings don't contain the answer.</p>
  <div class="chips">{chips}</div>
</div>
""",
    unsafe_allow_html=True,
)

# ---- Examples -------------------------------------------------------------
st.markdown('<div class="section-label">Try an example</div>', unsafe_allow_html=True)
cols = st.columns(2)
for i, (label, full_question) in enumerate(EXAMPLES):
    with cols[i % 2]:
        st.button(
            label,
            key=f"ex{i}",
            on_click=use_example,
            args=(full_question,),
            use_container_width=True,
            help=full_question,
        )



# ---- Question -------------------------------------------------------------
st.markdown('<div class="section-label">Your question</div>', unsafe_allow_html=True)
question = st.text_input(
    "Your question",
    key="question",
    placeholder="e.g. What was Alphabet's total revenue in 2024?",
    label_visibility="collapsed",
)
st.markdown(
    '<div class="hint">Name the company in your question. With no year, the latest filing is used.</div>',
    unsafe_allow_html=True,
)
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

        with st.container(border=True):
            if result["refused"]:
                st.markdown("**Not found**")
                st.write("The filings in this index do not answer that question.")
            else:
                # "$" would otherwise be read as the start of a math formula
                st.markdown(result["answer"].replace("$", r"\$"))

            years = result.get("year_filters", {})
            filters = ", ".join(
                f"{COMPANY_NAMES.get(t, t)} " + (f"fiscal {y}" if y else "all years")
                for t, y in years.items()
            )
            mem = peak_memory_mb()
            mem_text = f" &middot; peak memory {mem:.0f} MB" if mem else ""
            st.markdown(
                f'<div class="meta">Searched: {html.escape(filters or "none")} &middot; '
                f"model: {html.escape(str(llm.LAST_MODEL))} &middot; {elapsed:.0f}s{mem_text}</div>",
                unsafe_allow_html=True,
            )

        st.markdown('<div class="section-label">Sources</div>', unsafe_allow_html=True)
        by_id = {c["id"]: c for c in searcher.chunks}
        for n, cid in enumerate(result["retrieved"], start=1):
            chunk = by_id[cid]
            cited = cid in result["cited"]
            label = f"[{n}] {chunk['header']}" + ("  ·  cited" if cited else "")
            with st.expander(label, expanded=cited):
                st.text(chunk["text"])

st.markdown(
    '<div class="footer">Your question is sent to Google\'s Gemini API (free tier, which Google '
    "may use to improve its products). Please do not enter personal information.<br>"
    f"Built on public SEC filings &middot; build {APP_VERSION}</div>",
    unsafe_allow_html=True,
)

