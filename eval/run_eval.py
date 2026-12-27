"""Run a question set against the analyst, in process or against a live URL: python eval/run_eval.py [file] [--url URL]"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)

def close(value, gold):
    if isinstance(gold, str):
        return isinstance(value, str) and (gold.lower() in value.lower() or value.lower() in gold.lower())
    if not isinstance(value, (int, float)): return False
    forms = [value, value / 100, value * 100]                       # fraction or percent
    return any(abs(v - gold) <= max(abs(gold) * 0.01, 0.0005) for v in forms)

def grade(case, out):
    t, exp = out.get("type"), case["expect"]
    if exp == "refuse": return t == "refusal"
    if exp == "clarify": return t == "clarify"
    return t == "answer" and close(out.get("value"), case["gold_value"])

def main():
    args = sys.argv[1:]
    url = args[args.index("--url") + 1] if "--url" in args else None
    path = args[0] if args and not args[0].startswith("--") else os.path.join(ROOT, "eval/test_questions.json")
    if url:
        import httpx
        ask = lambda q: (lambda r: {**r, "type": r.get("type", "answer")})(httpx.post(url.rstrip("/") + "/api/ask", json={"question": q}, timeout=60).json())
    else:
        from app.analyst import ask
    results, tally = [], {"correct": 0, "asked_instead": 0, "wrong": 0}
    for c in json.load(open(path)):
        out = ask(c["question"]); ok = grade(c, out)
        status = "correct" if ok else ("asked_instead" if out.get("type") == "clarify" else "wrong")
        tally[status] += 1
        results.append({"id": c["id"], "question": c["question"], "expect": c["expect"], "gold": c.get("gold_value"), "got_type": out.get("type"), "got": out.get("value"), "status": status})
        print(f"{c['id']:>2} {status:13} {c['question'][:80]!r} gold={c.get('gold_value')} got={out.get('type')}:{out.get('value')}")
    print(tally, f"accuracy {tally['correct']}/{len(results)}")
    return tally, results

if __name__ == "__main__":
    main()
