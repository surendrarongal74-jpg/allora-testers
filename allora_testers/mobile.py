"""ALLORA Mobile Testers: AI testers on real Android emulators and iOS Simulators.

The heavy lifting runs on GitHub Actions (free runners on a public repo), using the
engine in ../mobile (mobile-agent-testers by Pierre Raffalli, MIT). This module is the
bridge between the ALLORA Testers web app and that workflow:

  * personas()          the 20+ ready personas from mobile/personas.json
  * dispatch(inputs)    starts .github/workflows/mobile-testers.yml
  * runs() / run(id)    run and per-phone job status
  * reports(id)         downloads the encrypted results of a finished run, decrypts them
                        with ALLORA_RESULTS_PRIVATE_KEY and returns every persona's
                        findings, report and screenshots

Env vars:
  ALLORA_GITHUB_TOKEN          token with repo + workflow scope (or fine-grained: Actions read/write)
  ALLORA_GITHUB_REPO           owner/name of this repo (default surendrarongal74-jpg/allora-testers)
  ALLORA_MOBILE_WORKFLOW       workflow file (default mobile-testers.yml)
  ALLORA_GITHUB_REF            branch the workflow runs from (default main)
  ALLORA_RESULTS_PRIVATE_KEY   PEM private key matching mobile/results_public.pem
"""
from __future__ import annotations

import io, json, os, tarfile, tempfile, time, zipfile, hashlib, threading
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent / "mobile"
API = "https://api.github.com"
CACHE = Path(tempfile.gettempdir()) / "allora-mobile"
_LOCK = threading.Lock()

FRAMEWORKS = ["auto", "flutter", "expo", "react-native", "capacitor", "nativescript", "kmp", "native", "maui"]
MODELS = [("sonnet", "Claude Sonnet (best)"), ("haiku", "Claude Haiku (cheapest)"), ("opus", "Claude Opus"),
          ("codex", "OpenAI Codex CLI"), ("gemini", "Gemini CLI")]
BRIEFS = [("AGENT_BRIEF.md", "Explore like a new user, find bugs"), ("briefs/improve.md", "Improvement report"),
          ("briefs/map.md", "Map every screen")]


def repo() -> str:
    return os.getenv("ALLORA_GITHUB_REPO", "surendrarongal74-jpg/allora-testers").strip()


def workflow() -> str:
    return os.getenv("ALLORA_MOBILE_WORKFLOW", "mobile-testers.yml").strip()


def token() -> str:
    return os.getenv("ALLORA_GITHUB_TOKEN", "").strip()


def configured() -> bool:
    return bool(token())


def can_decrypt() -> bool:
    return bool(os.getenv("ALLORA_RESULTS_PRIVATE_KEY", "").strip())


def _h():
    return {"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def _get(path, **kw):
    r = requests.get(API + path, headers=_h(), timeout=30, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"GitHub {r.status_code}: {r.text[:200]}")
    return r.json()


# ---------------------------------------------------------------- personas
def personas(platform: str | None = None):
    try:
        data = json.loads((ROOT / "personas.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    if platform:
        data = [p for p in data if p.get("platform") == platform]
    return data


# ---------------------------------------------------------------- runs
def _clean_list(v: str) -> str:
    items = [x.strip() for x in str(v or "").split(",") if x.strip()]
    return ",".join(items) or "none"


def dispatch(form: dict) -> int | None:
    """Start the workflow. Returns the new run id when GitHub shows it (usually within seconds)."""
    if not configured():
        raise RuntimeError("Mobile testing is not connected yet: set ALLORA_GITHUB_TOKEN on the server.")
    android = _clean_list(form.get("android_personas"))
    ios = _clean_list(form.get("ios_personas"))
    web = _clean_list(form.get("web_personas"))
    if android == ios == web == "none":
        raise ValueError("Pick at least one Android, iOS or web tester.")
    source = (form.get("source_repo") or "").strip().removeprefix("https://github.com/").strip("/")
    if source.endswith(".git"):
        source = source[:-4]
    if web != "none" and not (form.get("web_url") or "").startswith(("http://", "https://")):
        raise ValueError("Web testers need the site address (https://...).")
    if (android != "none" or ios != "none") and not source and not form.get("android_build") and not form.get("ios_build"):
        # empty source = the bundled demo app, fine for a first run
        pass
    inputs = {
        "android_personas": android,
        "ios_personas": ios,
        "web_personas": web,
        "web_url": (form.get("web_url") or "").strip(),
        "source_repo": source,
        "ref": (form.get("ref") or "").strip(),
        "app_dir": (form.get("app_dir") or ("." if source else "demo-app")).strip() or ".",
        "app_id": (form.get("app_id") or ("" if source else "com.example.tinytodo")).strip(),
        "framework": form.get("framework") if form.get("framework") in FRAMEWORKS else "auto",
        "model": (form.get("model") or "sonnet").strip(),
        "brief": form.get("brief") if form.get("brief") in dict(BRIEFS) else "AGENT_BRIEF.md",
        "bug_report": (form.get("bug_report") or "").strip()[:4000],
        "record_video": "true" if form.get("record_video") else "false",
    }
    for k in ("android_build", "apk_path", "ios_build", "ios_app_path", "build_args", "llm_base_url"):
        if (form.get(k) or "").strip():
            inputs[k] = form[k].strip()
    if (android != "none" or ios != "none") and not inputs["app_id"]:
        raise ValueError("Add the app id (Android package / iOS bundle id), like com.yourcompany.app.")
    # workflow_dispatch takes at most 25 inputs, all strings; drop empties the workflow defaults anyway
    inputs = {k: v for k, v in inputs.items() if v != "" or k in ("source_repo",)}
    started = time.time() - 5
    r = requests.post(f"{API}/repos/{repo()}/actions/workflows/{workflow()}/dispatches", headers=_h(),
                      json={"ref": os.getenv("ALLORA_GITHUB_REF", "main"), "inputs": inputs}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"GitHub refused the run ({r.status_code}): {r.text[:300]}")
    for _ in range(10):
        time.sleep(1.5)
        for run_ in runs(limit=5):
            if run_["event"] == "workflow_dispatch" and run_["created"] >= started:
                return run_["id"]
    return None


def _iso(ts):
    try:
        import calendar
        return calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))
    except Exception:
        return 0


def runs(limit=15):
    d = _get(f"/repos/{repo()}/actions/workflows/{workflow()}/runs", params={"per_page": limit})
    return [{"id": r["id"], "number": r["run_number"], "status": r["status"], "conclusion": r["conclusion"],
             "event": r["event"], "created": _iso(r["created_at"]), "created_at": r["created_at"],
             "url": r["html_url"], "title": r.get("display_title", "")} for r in d.get("workflow_runs", [])]


def run(run_id: int):
    r = _get(f"/repos/{repo()}/actions/runs/{int(run_id)}")
    jobs = _get(f"/repos/{repo()}/actions/runs/{int(run_id)}/jobs", params={"per_page": 100}).get("jobs", [])
    return {"id": r["id"], "number": r["run_number"], "status": r["status"], "conclusion": r["conclusion"],
            "url": r["html_url"], "created_at": r["created_at"],
            "jobs": [{"name": j["name"], "status": j["status"], "conclusion": j["conclusion"],
                      "started_at": j.get("started_at"), "completed_at": j.get("completed_at"),
                      "url": j["html_url"]} for j in jobs]}


# ---------------------------------------------------------------- decrypt
def _private_key():
    from cryptography.hazmat.primitives import serialization
    pem = os.getenv("ALLORA_RESULTS_PRIVATE_KEY", "").replace("\\n", "\n").strip().encode()
    if not pem:
        raise RuntimeError("Set ALLORA_RESULTS_PRIVATE_KEY on the server to read the encrypted reports.")
    return serialization.load_pem_private_key(pem, password=None)


def _openssl_dec(data: bytes, password: bytes) -> bytes:
    """openssl enc -d -aes-256-cbc -pbkdf2 (PBKDF2-SHA256, 10000 iterations, salted)."""
    from cryptography.hazmat.primitives import hashes, padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    if data[:8] != b"Salted__":
        raise ValueError("not an openssl salted file")
    salt, body = data[8:16], data[16:]
    kiv = PBKDF2HMAC(algorithm=hashes.SHA256(), length=48, salt=salt, iterations=10000).derive(password)
    dec = Cipher(algorithms.AES(kiv[:32]), modes.CBC(kiv[32:])).decryptor()
    raw = dec.update(body) + dec.finalize()
    unpad = padding.PKCS7(128).unpadder()
    return unpad.update(raw) + unpad.finalize()


def _decrypt_pair(key_bin: bytes, enc: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding as apad
    pw = _private_key().decrypt(key_bin, apad.OAEP(mgf=apad.MGF1(hashes.SHA1()), algorithm=hashes.SHA1(), label=None))
    return _openssl_dec(enc, pw.strip())


def _safe_extract(tgz: bytes, dest: Path):
    """Only relative regular files and dirs: the archive was made next to untrusted app code."""
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as t:
        for m in t.getmembers():
            name = m.name
            if name.startswith(("/", "\\")) or ".." in Path(name).parts or ":" in name:
                continue
            if not (m.isfile() or m.isdir()):
                continue
            target = dest / name
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            f = t.extractfile(m)
            if f:
                target.write_bytes(f.read())


def run_dir(run_id: int) -> Path:
    return CACHE / str(int(run_id))


def fetch_results(run_id: int) -> Path:
    out = run_dir(run_id)
    done = out / ".done"
    if done.exists():
        return out
    with _LOCK:
        if done.exists():
            return out
        out.mkdir(parents=True, exist_ok=True)
        arts = _get(f"/repos/{repo()}/actions/runs/{int(run_id)}/artifacts", params={"per_page": 100}).get("artifacts", [])
        arts = [a for a in arts if a["name"].startswith("results-") and not a.get("expired")]
        if not arts:
            raise RuntimeError("No reports in this run yet (still running, or they expired after 14 days).")
        for a in arts:
            persona = a["name"][len("results-"):]
            if not persona.replace("-", "").replace("_", "").isalnum():
                continue
            z = requests.get(a["archive_download_url"], headers=_h(), timeout=120)
            z.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
                names = zf.namelist()
                kb = next((n for n in names if n.endswith(".key.bin")), None)
                en = next((n for n in names if n.endswith(".tgz.enc")), None)
                if not kb or not en:
                    continue
                tgz = _decrypt_pair(zf.read(kb), zf.read(en))
            _safe_extract(tgz, out / persona)
        done.write_text(str(time.time()))
    return out


def _persona_folder(base: Path, persona: str) -> Path | None:
    for cand in (base / persona / "results" / persona, base / persona / "results"):
        if cand.is_dir():
            return cand
    return None


def reports(run_id: int):
    base = fetch_results(run_id)
    pmap = {p["id"]: p for p in personas()}
    items = []
    for d in sorted(p for p in base.iterdir() if p.is_dir()):
        persona = d.name
        folder = _persona_folder(base, persona)
        if not folder:
            continue
        findings = {}
        fj = folder / "findings.json"
        if fj.exists():
            try:
                findings = json.loads(fj.read_text(encoding="utf-8"))
            except Exception:
                findings = {}
        report = (folder / "report.md").read_text(encoding="utf-8", errors="ignore")[:20000] if (folder / "report.md").exists() else ""
        shots = sorted(str(p.relative_to(base)) for p in folder.rglob("*.png"))
        status = ""
        st = base / persona / "results" / "agent-errors.txt"
        if st.exists():
            status = st.read_text(encoding="utf-8", errors="ignore")[-600:]
        p = pmap.get(persona, {"id": persona})
        items.append({"persona": persona, "profile": p.get("profile", ""), "platform": p.get("platform", ""),
                      "device": (p.get("device") or {}).get("name") or (p.get("device") or {}).get("simulator", ""), "locale": p.get("locale", ""),
                      "score": findings.get("score"), "issues": findings.get("issues", []),
                      "report": report, "screenshots": shots[:120], "errors": status})
    sev = {"blocker": 0, "major": 0, "minor": 0, "cosmetic": 0}
    for it in items:
        for i in it["issues"]:
            s = str(i.get("severity", "")).lower()
            if s in sev:
                sev[s] += 1
    scores = [it["score"] for it in items if isinstance(it.get("score"), (int, float))]
    return {"run": int(run_id), "testers": len(items), "severity": sev,
            "avg_score": round(sum(scores) / len(scores), 1) if scores else None, "items": items}


def screenshot(run_id: int, rel: str) -> Path | None:
    base = run_dir(run_id).resolve()
    p = (base / rel).resolve()
    if base not in p.parents or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".mp4") or not p.is_file():
        return None
    return p
