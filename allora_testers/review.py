"""Ask many virtual people what they think, in parallel, and aggregate the results."""
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from . import llm
from .personas import generate

SYSTEM = ("You are role-playing a real person testing a product. Stay fully in character: your background, budget, "
          "device, tech skill, tastes and personality shape every opinion. Be honest, even harsh. Write every JSON value in clear English so the product owner can read it. "
          "Give a full review. Reply ONLY with JSON: {\"score\":1-10,\"would_use\":bool,\"would_pay\":bool,"
          "\"good\":[what works well],\"broken\":[bugs, errors, things that don't work],"
          "\"add\":[features or content you want added],\"remove\":[things you'd remove or simplify],"
          "\"likes\":[...],\"dislikes\":[...],\"confusing\":\"...\",\"suggestion\":\"top suggestion\","
          "\"full_review\":\"3-6 sentence review in your own voice\",\"quote\":\"one sentence in your own voice\"}")

def _one(persona, material):
    prompt = f"You are: {persona.describe()}\n\nHere is what you are testing:\n{material}\n\nGive your honest reaction."
    err = None
    for attempt in range(3):  # free models sometimes reply without JSON; ask again
        try:
            extra = "" if attempt == 0 else "\n\nIMPORTANT: reply with the JSON object only, nothing else."
            data = llm.parse_json(llm.chat(SYSTEM, prompt + extra))
            data["score"] = max(1, min(10, int(data.get("score", 5))))
            return {"persona": persona.to_dict(), **data}
        except Exception as e:
            err = e
    return {"persona": persona.to_dict(), "error": str(err)[:200]}

def run(material: str, n: int = 20, seed: str = "allora", workers: int = 16, on_result=None):
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(lambda p: _one(p, material), generate(n, seed)):
            results.append(res)
            if on_result:
                on_result(res)
    return results, summarize(results)

def summarize(results):
    ok = [r for r in results if "error" not in r]
    if not ok:
        return {"testers": len(results), "errors": len(results)}
    def seg(key):
        groups = {}
        for r in ok:
            groups.setdefault(r["persona"][key], []).append(r["score"])
        return {k: round(statistics.mean(v), 1) for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:8]}
    return {
        "testers": len(results), "errors": len(results) - len(ok),
        "avg_score": round(statistics.mean(r["score"] for r in ok), 1),
        "would_use_pct": round(100 * sum(bool(r.get("would_use")) for r in ok) / len(ok)),
        "would_pay_pct": round(100 * sum(bool(r.get("would_pay")) for r in ok) / len(ok)),
        "top_good": Counter(x.lower() for r in ok for x in r.get("good", []) if x).most_common(8),
        "top_broken": Counter(x.lower() for r in ok for x in r.get("broken", []) if x).most_common(8),
        "top_add": Counter(x.lower() for r in ok for x in r.get("add", []) if x).most_common(8),
        "top_remove": Counter(x.lower() for r in ok for x in r.get("remove", []) if x).most_common(8),
        "top_likes": Counter(x.lower() for r in ok for x in r.get("likes", [])).most_common(5),
        "top_dislikes": Counter(x.lower() for r in ok for x in r.get("dislikes", [])).most_common(5),
        "by_tech_skill": seg("tech_savviness"), "by_budget": seg("budget"), "by_country": seg("country"),
    }
