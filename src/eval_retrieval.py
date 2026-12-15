import json
import re
from pathlib import Path

from src.eval_data import load_questions
from src.search import Searcher
from src.verify_eval import CHECKS

KS = (1, 5, 10)
DEPTH = 20
RESULTS_DIR = Path("eval/results")


def norm(text):
    return re.sub(r"\s+", " ", text.replace("\xa0", " "))


def is_hit(chunk, question):
    needles = question.get("check") or CHECKS[question["id"]]
    text = norm(chunk["text"])
    for src in question["sources"]:
        if (chunk["ticker"] == src["ticker"]
                and int(chunk["fiscal_year"]) == int(src["fiscal_year"])
                and all(n in text for n in needles)):
            return True
    return False


def main():
    searcher = Searcher()
    questions = [q for q in load_questions()
                 if q["answerable"] and (q.get("check") or q["id"] in CHECKS)]

    def with_filter(fn):
        """Company + year filter, exactly as the real system detects them.
        A question that names no single company gets no results (the app
        would ask which company is meant), so it counts as a miss."""
        def run(q, k):
            tickers = searcher.detect_companies(q)
            if len(tickers) != 1:
                return []
            t = tickers[0]
            return fn(q, k, year=searcher.detect_year(q, t), ticker=t)
        return run

    methods = {
        "dense": searcher.dense,
        "keyword": searcher.keyword,
        "hybrid": searcher.hybrid,
        "dense+flt": with_filter(searcher.dense),
        "hybrid+flt": with_filter(searcher.hybrid),
        "hyb+flt+rank": lambda q, k: searcher.rerank(q, with_filter(searcher.hybrid)(q, 30), k),
    }
    ranks = {name: {} for name in methods}

    for q in questions:
        for name, search in methods.items():
            rank = None
            for pos, (i, _) in enumerate(search(q["question"], DEPTH), start=1):
                if is_hit(searcher.chunks[i], q):
                    rank = pos
                    break
            ranks[name][q["id"]] = rank

    print("\nRank of first correct chunk ('-' = not in top %d)\n" % DEPTH)
    print(f"{'question':<12}" + "".join(f"{m:>13}" for m in methods))
    for q in questions:
        row = "".join(f"{(ranks[m][q['id']] or '-')!s:>13}" for m in methods)
        print(f"{q['id']:<12}{row}")

    groups = {
        "all": questions,
        "tuned": [q for q in questions if q.get("set") != "heldout"],
        "held-out": [q for q in questions if q.get("set") == "heldout"],
    }
    summary = {}
    for gname, qs in groups.items():
        if not qs:
            continue
        print(f"\nHit rate: {gname} ({len(qs)} questions)")
        summary[gname] = {}
        for name in methods:
            parts, row = [], {}
            for k in KS:
                hits = sum(1 for q in qs
                           if ranks[name][q["id"]] is not None and ranks[name][q["id"]] <= k)
                row[f"hit@{k}"] = round(hits / len(qs), 3)
                parts.append(f"hit@{k} {hits}/{len(qs)}")
            summary[gname][name] = row
            print(f"{name:<13}" + "   ".join(parts))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / "retrieval_v4.json"
    out.write_text(json.dumps({"summary": summary, "ranks": ranks}, indent=2), encoding="utf-8")
    print("\nsaved", out)


if __name__ == "__main__":
    main()