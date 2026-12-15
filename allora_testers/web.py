"""ALLORA Testers web app: submit a website, APK, product or idea and get feedback from virtual people."""
import os, threading, uuid, tempfile
from flask import Flask, render_template, request, jsonify, redirect, url_for
from . import review, targets, llm

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("ALLORA_MAX_UPLOAD_MB", "200")) * 1024 * 1024
MAX_TESTERS = int(os.getenv("ALLORA_MAX_TESTERS", "1000"))  # raise freely; the limit is your AI budget
JOBS = {}

@app.get("/")
def home():
    return render_template("index.html", demo=not llm.configured(), max_testers=MAX_TESTERS)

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
        return render_template("index.html", demo=not llm.configured(), max_testers=MAX_TESTERS, error=str(e))
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"kind": kind, "n": n, "results": [], "summary": None, "done": False}
    def work():
        res, summ = review.run(material, n, seed=jid, on_result=JOBS[jid]["results"].append)
        JOBS[jid].update(summary=summ, done=True)
    threading.Thread(target=work, daemon=True).start()
    return redirect(url_for("result", jid=jid))

@app.get("/r/<jid>")
def result(jid):
    return render_template("result.html", jid=jid, job=JOBS.get(jid))

@app.get("/api/r/<jid>")
def api(jid):
    j = JOBS.get(jid)
    if not j:
        return jsonify(error="not found"), 404
    return jsonify(done=j["done"], n=j["n"], count=len(j["results"]), summary=j["summary"], results=j["results"][-200:])

def serve(host="0.0.0.0", port=8089):
    app.run(host=host, port=port, threaded=True)
