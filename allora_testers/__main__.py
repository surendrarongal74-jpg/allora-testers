import argparse, json, sys

def main():
    ap = argparse.ArgumentParser(prog="allora-testers", description="Virtual people that test your products, ideas, APKs and websites.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="start the web app"); s.add_argument("--port", type=int, default=8089)
    r = sub.add_parser("review", help="get AI persona feedback")
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--url"); g.add_argument("--apk"); g.add_argument("--idea"); g.add_argument("--product")
    r.add_argument("--desc", default=""); r.add_argument("--testers", type=int, default=20); r.add_argument("--out")
    l = sub.add_parser("load", help="persona-driven load test (Locust engine)")
    l.add_argument("host"); l.add_argument("--users", type=int, default=100); l.add_argument("--spawn-rate", type=int, default=50)
    l.add_argument("--duration", default="1m"); l.add_argument("--paths", default="/")
    pr = sub.add_parser("predict", help="swarm prediction: simulate a crowd of agents and get a forecast")
    pr.add_argument("question"); pr.add_argument("--seed", default=""); pr.add_argument("--seed-file"); pr.add_argument("--url")
    pr.add_argument("--agents", type=int, default=20); pr.add_argument("--rounds", type=int, default=5); pr.add_argument("--out")
    p = sub.add_parser("personas", help="print sample personas"); p.add_argument("-n", type=int, default=5)
    a = ap.parse_args()

    if a.cmd == "serve":
        from .web import serve; serve(port=a.port)
    elif a.cmd == "personas":
        from .personas import generate
        for x in generate(a.n): print(x.describe())
    elif a.cmd == "review":
        from . import targets, review
        m = (targets.from_url(a.url) if a.url else targets.from_apk(a.apk, a.desc) if a.apk
             else targets.from_text("idea", a.idea) if a.idea else targets.from_text("product", a.product))
        res, summ = review.run(m, a.testers, on_result=lambda x: print(f"  {x['persona']['name']:<22} {x.get('score','ERR')}/10  {x.get('quote', x.get('error',''))[:90]}"))
        print(json.dumps(summ, indent=2, ensure_ascii=False))
        if a.out: json.dump({"summary": summ, "results": res}, open(a.out, "w"), indent=2, ensure_ascii=False)
    elif a.cmd == "predict":
        from . import swarm, targets
        seed = a.seed + ("\n" + open(a.seed_file, encoding="utf-8").read() if a.seed_file else "") + ("\n" + targets.from_url(a.url) if a.url else "")
        job = {"question": a.question}
        swarm.simulate(job, seed.strip() or a.question, a.question, a.agents, a.rounds)
        print(json.dumps(job["report"], indent=2, ensure_ascii=False))
        if a.out: json.dump(job, open(a.out, "w"), indent=2, ensure_ascii=False)
    elif a.cmd == "load":
        from . import load
        print("Only load-test sites you own or are authorised to test.")
        load.run(a.host, a.users, a.spawn_rate, a.duration, a.paths.split(","))

if __name__ == "__main__":
    main()
