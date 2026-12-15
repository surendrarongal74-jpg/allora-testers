"""Minimal OpenAI-compatible chat client. Works with ALLORA's own API, OpenAI, Groq, OpenRouter, Together, Ollama, etc.

Config via env vars:
  ALLORA_AI_BASE_URL  default provider: https://openrouter.ai/api/v1  or  http://localhost:11434/v1
  ALLORA_AI_KEY       API key (leave empty for local models)
  ALLORA_AI_MODEL     e.g. gpt-4o-mini, llama-3.1-8b-instant
If ALLORA_AI_BASE_URL is not set, a clearly-labelled offline DEMO mode is used.
Note: we deliberately send no vendor-specific keys (e.g. "store"), so non-OpenAI providers accept the request.
"""
import json, os, re, random, hashlib
import requests

def configured():
    return bool(os.getenv("ALLORA_AI_BASE_URL"))

def chat(system: str, user: str, temperature: float = 0.9, timeout: int = 60) -> str:
    base = os.getenv("ALLORA_AI_BASE_URL", "").rstrip("/")
    if not base:
        return _demo(user)
    headers = {"Content-Type": "application/json"}
    if os.getenv("ALLORA_AI_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['ALLORA_AI_KEY']}"
    if "openrouter.ai" in base:  # OpenRouter app attribution headers
        headers["HTTP-Referer"] = os.getenv("ALLORA_SITE_URL", "https://alloraagent.in")
        headers["X-Title"] = "ALLORA Testers"
    body = {"model": os.getenv("ALLORA_AI_MODEL", "openrouter/free"), "temperature": temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    r = requests.post(f"{base}/chat/completions", json=body, headers=headers, timeout=timeout)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

def parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in model reply")
    return json.loads(m.group(0))

def _demo(prompt: str) -> str:
    """Offline stand-in so the pipeline can be tried without a key. Output is random and marked DEMO."""
    r = random.Random(int(hashlib.md5(prompt.encode()).hexdigest(), 16))
    score = r.randint(3, 9)
    return json.dumps({
        "score": score, "would_use": score >= 6, "would_pay": score >= 8,
        "likes": [r.choice(["clean look", "clear idea", "useful features", "fast to start"])],
        "dislikes": [r.choice(["confusing pricing", "too much jargon", "slow on my phone", "no local language"])],
        "confusing": r.choice(["", "what the main button does", "how my data is used"]),
        "good": [r.choice(["clear headline", "nice colours", "works on mobile"])],
        "broken": [r.choice(["", "button does nothing", "page loads slowly"])],
        "add": [r.choice(["pricing page", "Hindi and Telugu", "demo video", "customer reviews"])],
        "remove": [r.choice(["popup on load", "too many menu items", "jargon in hero"])],
        "full_review": "[DEMO] Sample full review. Connect an AI model for real reviews.",
        "suggestion": r.choice(["add a demo video", "show pricing upfront", "simplify onboarding"]),
        "quote": "[DEMO MODE: set ALLORA_AI_BASE_URL for real AI feedback]"})
