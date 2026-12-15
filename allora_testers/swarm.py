"""ALLORA Predict: swarm-intelligence prediction with virtual people.

The workflow follows the idea popularised by MiroFish (https://github.com/666ghj/MiroFish):
  1. Graph      - pull the key entities and relationships out of your seed material
  2. Agents     - turn them (plus ALLORA personas) into a crowd of agents with their own stance
  3. Simulation - agents post, reply and react to each other on a shared feed over several rounds
  4. Report     - a report agent reads the whole simulated world and writes a prediction
  5. Interact   - chat with any agent, or ask the report agent follow-up questions

This is an independent, lightweight implementation written for ALLORA Testers. It shares no code
with MiroFish, needs no Zep or OASIS, and runs on any OpenAI-compatible model (or demo mode).
"""
import json, random, hashlib, statistics, re
from concurrent.futures import ThreadPoolExecutor
from . import llm
from .personas import make_persona

MAX_AGENTS = 60
MAX_ROUNDS = 12


def _ask_json(system, user, retries=2, temperature=0.8):
    err = None
    for attempt in range(retries + 1):
        try:
            extra = "" if attempt == 0 else "\n\nIMPORTANT: reply with the JSON object only."
            return llm.parse_json(llm.chat(system, user + extra, temperature=temperature))
        except Exception as e:  # free models sometimes skip the JSON
            err = e
    raise err


def _rng(*parts):
    return random.Random(int(hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest(), 16))


# ---------- 1. Graph ----------
GRAPH_SYS = ("You build a knowledge graph from seed material for a social simulation. Reply ONLY with JSON: "
             "{\"entities\":[{\"name\":\"...\",\"type\":\"person|organisation|group|place|product|idea\",\"summary\":\"one line\"}],"
             "\"relations\":[{\"source\":\"name\",\"target\":\"name\",\"label\":\"short verb phrase\"}],"
             "\"topic\":\"one line: what the world is about\"}. Up to 12 entities and 16 relations. English.")


def build_graph(seed, question):
    if not llm.configured():
        return _demo_graph(seed)
    g = _ask_json(GRAPH_SYS, f"Seed material:\n{seed[:8000]}\n\nPrediction question: {question}", temperature=0.3)
    g.setdefault("entities", []); g.setdefault("relations", []); g.setdefault("topic", question)
    names = {e.get("name") for e in g["entities"]}
    g["relations"] = [r for r in g["relations"] if r.get("source") in names and r.get("target") in names]
    return g


def _demo_graph(seed):
    words = [w for w in re.findall(r"\b[A-Z][a-zA-Z]{2,}\b", seed)]
    uniq = list(dict.fromkeys(words))[:8] or ["Product", "Customers", "Competitors", "Media"]
    ents = [{"name": w, "type": "idea", "summary": f"[DEMO] mentioned in your seed"} for w in uniq]
    rels = [{"source": uniq[i], "target": uniq[i + 1], "label": "relates to"} for i in range(len(uniq) - 1)]
    return {"entities": ents, "relations": rels, "topic": "[DEMO] " + seed[:80]}


# ---------- 2. Agents ----------
def build_agents(graph, n, seed_id):
    agents = []
    actors = [e for e in graph["entities"] if e.get("type") in ("person", "organisation", "group")]
    for i, e in enumerate(actors[: max(0, n // 4)]):  # up to a quarter of the crowd are key players from the graph
        r = _rng(seed_id, "actor", i)
        agents.append({"id": len(agents), "name": e["name"], "role": "key player", "bio": e.get("summary", ""),
                       "stance": round(r.uniform(-0.6, 0.6), 2), "influence": round(r.uniform(0.6, 1.0), 2),
                       "persona": None})
    i = 0
    while len(agents) < n:
        p = make_persona(i, seed_id); r = _rng(seed_id, "agent", i); i += 1
        agents.append({"id": len(agents), "name": p.name, "role": p.occupation,
                       "bio": p.describe(), "stance": round(r.uniform(-0.3, 0.3), 2),
                       "influence": round(r.uniform(0.1, 0.7), 2), "persona": p.to_dict()})
    return agents


# ---------- 3. Simulation ----------
ACT_SYS = ("You are one person in a simulated social network reacting to a developing story. Stay fully in character. "
           "Read the recent feed and decide what you do this round. Reply ONLY with JSON: "
           "{\"action\":\"post|reply|like|ignore\",\"reply_to\":post id or null,\"text\":\"what you write (empty if like/ignore), max 280 chars\","
           "\"stance\":number -1 (strongly against / thinks NO) to 1 (strongly for / thinks YES),\"emotion\":\"one word\"}. English.")


def _feed_text(feed, k=12):
    return "\n".join(f"#{p['id']} {p['author']} ({p['stance']:+.1f}): {p['text']}" for p in feed[-k:]) or "(the feed is empty)"


def _act(agent, ctx, feed, rnd):
    if not llm.configured():
        r = _rng(agent["id"], rnd, len(feed))
        drift = (statistics.mean([p["stance"] for p in feed[-8:]]) if feed else 0) * 0.3
        st = max(-1, min(1, agent["stance"] + drift + r.uniform(-0.25, 0.25)))
        act = r.choice(["post", "reply", "like", "ignore"]) if feed else "post"
        return {"action": act, "reply_to": feed[-1]["id"] if act == "reply" and feed else None,
                "text": f"[DEMO] {agent['name']} feels {'positive' if st > 0 else 'negative'} about it." if act in ("post", "reply") else "",
                "stance": round(st, 2), "emotion": r.choice(["curious", "excited", "worried", "doubtful", "angry", "hopeful"])}
    user = (f"You are: {agent['name']}, {agent['role']}. {agent['bio']}\nYour current stance: {agent['stance']:+.2f}\n\n"
            f"World: {ctx}\n\nRound {rnd}. Recent feed:\n{_feed_text(feed)}\n\nWhat do you do?")
    return _ask_json(ACT_SYS, user, retries=1, temperature=0.95)


def simulate(job, seed, question, n_agents=20, rounds=5, seed_id="allora", workers=12):
    """Runs the full pipeline and writes progress into `job` (a dict) as it goes."""
    n_agents = max(4, min(MAX_AGENTS, n_agents)); rounds = max(1, min(MAX_ROUNDS, rounds))
    job.update(stage="graph", graph=None, agents=[], feed=[], timeline=[], report=None, done=False, error=None,
               rounds=rounds, round=0)
    graph = build_graph(seed, question); job["graph"] = graph
    job["stage"] = "agents"
    agents = build_agents(graph, n_agents, seed_id); job["agents"] = agents
    ctx = f"{graph.get('topic','')}. Question everyone is debating: {question}. Seed: {seed[:1500]}"
    feed = job["feed"]
    job["stage"] = "simulation"
    for rnd in range(1, rounds + 1):
        job["round"] = rnd
        r = _rng(seed_id, "round", rnd)
        active = [a for a in agents if r.random() < 0.35 + 0.6 * a["influence"]] or agents[:3]
        snapshot = list(feed)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            outs = list(pool.map(lambda a: (a, _safe(_act, a, ctx, snapshot, rnd)), active))
        for a, o in outs:
            if not o:
                continue
            try:
                a["stance"] = round(max(-1.0, min(1.0, float(o.get("stance", a["stance"])))), 2)
            except Exception:
                pass
            a["emotion"] = o.get("emotion", "")
            act = o.get("action", "ignore")
            if act in ("post", "reply") and o.get("text"):
                feed.append({"id": len(feed) + 1, "round": rnd, "author": a["name"], "agent": a["id"], "kind": act,
                             "reply_to": o.get("reply_to") if act == "reply" else None, "text": str(o["text"])[:400],
                             "stance": a["stance"], "likes": 0})
            elif act == "like" and feed:
                tgt = o.get("reply_to")
                for p in feed:
                    if p["id"] == tgt:
                        p["likes"] += 1; break
                else:
                    feed[-1]["likes"] += 1
        st = [a["stance"] for a in agents]
        job["timeline"].append({"round": rnd, "avg": round(statistics.mean(st), 3),
                                "yes": round(100 * sum(s > 0.15 for s in st) / len(st)),
                                "no": round(100 * sum(s < -0.15 for s in st) / len(st)),
                                "posts": sum(p["round"] == rnd for p in feed)})
    job["stage"] = "report"
    job["report"] = report(graph, agents, feed, job["timeline"], question)
    job["stage"] = "done"; job["done"] = True
    return job


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None


# ---------- 4. Report ----------
REPORT_SYS = ("You are ALLORA's report agent. You observed a full multi-agent social simulation. Write a clear, honest prediction. "
              "Reply ONLY with JSON: {\"prediction\":\"one-sentence answer to the question\",\"probability\":0-100,"
              "\"confidence\":\"low|medium|high\",\"summary\":\"4-6 sentence narrative of how opinion moved\","
              "\"drivers\":[\"key reason\"],\"risks\":[\"what could flip it\"],\"segments\":[\"how different groups reacted\"],"
              "\"scenarios\":[{\"name\":\"...\",\"likelihood\":0-100,\"what_happens\":\"...\"}],\"recommendations\":[\"...\"]}. English.")


def report(graph, agents, feed, timeline, question):
    st = [a["stance"] for a in agents]
    stats = {"agents": len(agents), "posts": len(feed), "final_avg_stance": round(statistics.mean(st), 2),
             "yes_pct": timeline[-1]["yes"] if timeline else 0, "no_pct": timeline[-1]["no"] if timeline else 0}
    if not llm.configured():
        p = round(50 + 50 * stats["final_avg_stance"])
        return {"prediction": f"[DEMO] Leaning {'yes' if p >= 50 else 'no'}.", "probability": p, "confidence": "low",
                "summary": "[DEMO MODE] Connect an AI model (ALLORA_AI_BASE_URL) for a real simulated world and report.",
                "drivers": ["demo data"], "risks": ["demo data"], "segments": [], "scenarios": [],
                "recommendations": ["Set ALLORA_AI_BASE_URL, ALLORA_AI_KEY and ALLORA_AI_MODEL"], "stats": stats}
    top = sorted(feed, key=lambda p: -p["likes"])[:15]
    user = (f"Question: {question}\nWorld: {graph.get('topic','')}\nStats: {json.dumps(stats)}\n"
            f"Opinion by round: {json.dumps(timeline)}\nMost-liked posts:\n{_feed_text(top, 15)}\n"
            f"Latest posts:\n{_feed_text(feed, 20)}\nAgents (name, role, final stance): "
            + "; ".join(f"{a['name']} ({a['role']}) {a['stance']:+.2f}" for a in agents[:40]))
    try:
        rep = _ask_json(REPORT_SYS, user, temperature=0.4)
    except Exception as e:
        rep = {"prediction": "The report agent could not finish.", "probability": round(50 + 50 * stats["final_avg_stance"]),
               "confidence": "low", "summary": str(e)[:200]}
    rep["stats"] = stats
    return rep


# ---------- 5. Interact ----------
def chat_with(job, target, message):
    """target: 'report' or an agent id."""
    if target == "report":
        system = ("You are ALLORA's report agent. Answer questions about the simulation you observed, citing what agents said. "
                  f"Your report: {json.dumps(job.get('report'))[:3000]}\nRecent feed:\n{_feed_text(job['feed'], 25)}")
    else:
        a = job["agents"][int(target)]
        mine = [p for p in job["feed"] if p["agent"] == a["id"]]
        system = (f"You are {a['name']}, {a['role']}. {a['bio']} You just took part in an online debate about: "
                  f"{job['question']}. Your final stance is {a['stance']:+.2f} (-1 no, +1 yes). Your posts:\n"
                  f"{_feed_text(mine, 10)}\nStay in character and answer in 1-4 sentences.")
    if not llm.configured():
        return "[DEMO] Connect an AI model to chat with the simulated world."
    return llm.chat(system, message, temperature=0.8)
