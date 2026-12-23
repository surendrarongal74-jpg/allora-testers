"""ALLORA Testers web app: submit a website, APK, product or idea and get feedback from virtual people."""
import os, threading, uuid, tempfile
from flask import Flask, render_template, request, jsonify, redirect, url_for
from . import review, targets, llm, swarm, mobile

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("ALLORA_MAX_UPLOAD_MB", "200")) * 1024 * 1024
MAX_TESTERS = int(os.getenv("ALLORA_MAX_TESTERS", "1000"))  # raise freely; the limit is your AI budget
JOBS = {}

SIMS = {}
IMAGES = {}  # id -> (mimetype, bytes); kept in memory like the rest of a run

@app.get("/")
def home():
    return render_template("index.html", demo=not llm.configured(), max_testers=MAX_TESTERS, tab="test")

@app.get("/predict")
def predict_home():
    return render_template("index.html", demo=not llm.configured(), max_testers=MAX_TESTERS, tab="predict",
                           max_agents=swarm.MAX_AGENTS, max_rounds=swarm.MAX_ROUNDS)

@app.post("/predict")
def predict_start():
    question = request.form.get("question", "").strip()
    seed = request.form.get("seed", "").strip()
    url = request.form.get("url", "").strip()
    f = request.files.get("file")
    try:
        if url:
            seed = (seed + "\n\n" + targets.from_url(url)).strip()
        if f and f.filename:
            seed = (seed + "\n\n" + f.read(2_000_000).decode("utf-8", "ignore")).strip()
        if not seed or not question:
            raise ValueError("Add some seed material (text, a link or a .txt/.md file) and the question you want predicted.")
    except Exception as e:
        return render_template("index.html", demo=not llm.configured(), max_testers=MAX_TESTERS, tab="predict",
                               max_agents=swarm.MAX_AGENTS, max_rounds=swarm.MAX_ROUNDS, error=str(e))
    sid = uuid.uuid4().hex[:10]
    job = SIMS[sid] = {"question": question, "stage": "queued", "done": False}
    n = int(request.form.get("agents", 20) or 20); rounds = int(request.form.get("rounds", 5) or 5)
    def work():
        try:
            swarm.simulate(job, seed, question, n, rounds, seed_id=sid)
        except Exception as e:
            job.update(error=str(e)[:300], done=True, stage="error")
    threading.Thread(target=work, daemon=True).start()
    return redirect(url_for("sim", sid=sid))

@app.get("/s/<sid>")
def sim(sid):
    return render_template("sim.html", sid=sid, job=SIMS.get(sid), tab="predict")

@app.get("/api/s/<sid>")
def sim_api(sid):
    j = SIMS.get(sid)
    if not j:
        return jsonify(error="not found"), 404
    return jsonify({k: v for k, v in j.items()})

@app.post("/api/s/<sid>/chat")
def sim_chat(sid):
    j = SIMS.get(sid)
    if not j or not j.get("done"):
        return jsonify(error="simulation not ready"), 400
    d = request.get_json(force=True)
    try:
        return jsonify(reply=swarm.chat_with(j, d.get("target", "report"), str(d.get("message", ""))[:1000]))
    except Exception as e:
        return jsonify(error=str(e)[:200]), 500

@app.post("/test")
def start():
    kind = request.form.get("kind", "idea")
    n = max(1, min(MAX_TESTERS, int(request.form.get("testers", 20))))
    desc = request.form.get("text", "").strip()
    try:
        if kind == "website":
            material = targets.from_url(request.form["url"].strip())
        elif kind == "apk":
            f = request.files["apk"]
            tmp = tempfile.NamedTemporaryFile(suffix=".apk", delete=False); f.save(tmp.name)
            material = targets.from_apk(tmp.name, desc); os.unlink(tmp.name)
        else:
            material = targets.from_text(kind, desc)
    except Exception as e:
        return render_template("index.html", demo=not llm.configured(), max_testers=MAX_TESTERS, tab="test", error=str(e))
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"kind": kind, "n": n, "results": [], "summary": None, "done": False}
    def work():
        res, summ = review.run(material, n, seed=jid, on_result=JOBS[jid]["results"].append)
        JOBS[jid].update(summary=summ, done=True)
    threading.Thread(target=work, daemon=True).start()
    return redirect(url_for("result", jid=jid))

@app.get("/r/<jid>")
def result(jid):
    return render_template("result.html", jid=jid, job=JOBS.get(jid), tab="test")

@app.get("/api/r/<jid>")
def api(jid):
    j = JOBS.get(jid)
    if not j:
        return jsonify(error="not found"), 404
    return jsonify(done=j["done"], n=j["n"], count=len(j["results"]), summary=j["summary"], results=j["results"][-200:])

@app.post("/api/s/<sid>/reply")
def sim_reply(sid):
    j = SIMS.get(sid)
    if not j or not j.get("feed"):
        return jsonify(error="simulation not ready"), 400
    text = request.form.get("text", "").strip()
    link = request.form.get("link", "").strip()
    f = request.files.get("file")
    shared, image = [], None
    try:
        if link:
            try:
                shared.append(targets.from_url(link, limit=2500))
            except Exception as e:
                shared.append(f"Link {link} (could not be opened: {str(e)[:80]})")
        if f and f.filename:
            data = f.read(5_000_000)
            if (f.mimetype or "").startswith("image/"):
                iid = uuid.uuid4().hex[:12]; IMAGES[iid] = (f.mimetype, data); image = f"/img/{iid}"
                shared.append(f"An image/screenshot named '{f.filename}' (shown to everyone in the feed).")
            else:
                shared.append(f"File '{f.filename}':\n" + data.decode("utf-8", "ignore")[:2500])
        if not text and not shared:
            return jsonify(error="Write something or attach a link or file."), 400
        new = swarm.user_reply(j, int(request.form.get("post_id", 0)), text or "(shared an attachment)",
                               "\n\n".join(shared), image, request.form.get("others", "1") == "1")
        return jsonify(posts=new)
    except Exception as e:
        return jsonify(error=str(e)[:200]), 500

@app.get("/img/<iid>")
def img(iid):
    if iid not in IMAGES:
        return "not found", 404
    mt, data = IMAGES[iid]
    return app.response_class(data, mimetype=mt)

# ---------------------------------------------------------------- Mobile testing environment
def _mobile_page(**kw):
    recent, err = [], kw.pop("error", None)
    if mobile.configured():
        try:
            recent = mobile.runs(limit=10)
        except Exception as e:
            err = err or f"Could not read runs from GitHub: {str(e)[:200]}"
    return render_template("mobile.html", tab="mobile", configured=mobile.configured(), can_decrypt=mobile.can_decrypt(),
                           repo=mobile.repo(), android=mobile.personas("android"), ios=mobile.personas("ios"),
                           web=mobile.personas("web"), frameworks=mobile.FRAMEWORKS, models=mobile.MODELS,
                           briefs=mobile.BRIEFS, recent=recent, error=err, form=kw.get("form") or {})

@app.get("/mobile")
def mobile_home():
    return _mobile_page()

@app.post("/mobile")
def mobile_start():
    form = request.form.to_dict()
    for k in ("android_personas", "ios_personas", "web_personas"):
        form[k] = ",".join(request.form.getlist(k))
    try:
        rid = mobile.dispatch(form)
    except Exception as e:
        return _mobile_page(error=str(e), form=form)
    if rid:
        return redirect(url_for("mobile_run", rid=rid))
    return _mobile_page(error="Run started. GitHub is still queueing it: it will appear under Recent runs in a few seconds.")

@app.get("/m/<int:rid>")
def mobile_run(rid):
    return render_template("mobile_run.html", tab="mobile", rid=rid, repo=mobile.repo(), can_decrypt=mobile.can_decrypt())

@app.get("/api/m/<int:rid>")
def mobile_run_api(rid):
    try:
        return jsonify(mobile.run(rid))
    except Exception as e:
        return jsonify(error=str(e)[:300]), 502

@app.get("/api/m/<int:rid>/reports")
def mobile_reports_api(rid):
    try:
        return jsonify(mobile.reports(rid))
    except Exception as e:
        return jsonify(error=str(e)[:300]), 400

@app.get("/m/<int:rid>/file/<path:rel>")
def mobile_file(rid, rel):
    from flask import send_file
    p = mobile.screenshot(rid, rel)
    if not p:
        return "not found", 404
    return send_file(p)

@app.get("/api/mobile/personas")
def mobile_personas_api():
    return jsonify(mobile.personas())

def serve(host="0.0.0.0", port=8089):
    app.run(host=host, port=port, threaded=True)
