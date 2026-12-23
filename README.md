# ALLORA Testers

**Test anything with virtual people.** Websites, Android apps (APK), products, or raw ideas. Each virtual tester has a different age, country, job, budget, device, tech skill, personality, language, accessibility needs, and taste, and gives honest, AI-written feedback.

Three engines in one:

| Engine | What it does | Scale |
|---|---|---|
| **Persona feedback** (`allora_testers`) | AI testers review your website, APK, product or idea: score, would use, would pay, likes, dislikes, confusion, suggestion, quote. Results grouped by tech skill, budget and country. | No hard limit. Persona #N is generated on demand; cost = one AI call per tester. |
| **ALLORA Predict** (`allora_testers/swarm.py`) | Swarm-intelligence prediction: seed material → knowledge graph → a crowd of agents → multi-round simulated social feed → prediction report → chat with any agent or the report agent. Web: `/predict`. | Up to 60 agents × 12 rounds per run in the web app. |
| **Mobile Testers** (`mobile/`, `allora_testers/mobile.py`) | AI testers on real Android emulators and iOS Simulators: each persona installs your app, uses it like a new user and writes a bug report with screenshots. Runs on GitHub Actions; web: `/mobile`. See [mobile/README.md](mobile/README.md). | Up to 20 phones in parallel per run on free runners. |
| **Persona load testing** (Locust core) | Thousands of simulated users hit your site, each with a persona-based think time, device user agent and language. | Unlimited in principle: add Locust worker machines to scale out. |

## Quick start

```bash
pip install -e .
# Connect any OpenAI-compatible model (ALLORA's API, OpenAI, Groq, OpenRouter, Ollama...)
export ALLORA_AI_BASE_URL=https://openrouter.ai/api/v1
export ALLORA_AI_KEY=sk-or-...
export ALLORA_AI_MODEL=openrouter/free   # or any OpenRouter model id

allora-testers serve               # web app on http://localhost:8089
```
Without `ALLORA_AI_BASE_URL` the app runs in a clearly labelled **demo mode** with random sample feedback.

## CLI

```bash
allora-testers personas -n 5
allora-testers review --url https://alloraagent.in --testers 50 --out report.json
allora-testers review --apk app-release.apk --desc "AI agent for small shops" --testers 100
allora-testers review --idea "Rent a personal AI agent for ₹99/month" --testers 200
allora-testers predict "Will Tier-2 students pay ₹99/month for an AI agent?" --seed-file launch-plan.md --agents 30 --rounds 6 --out sim.json
allora-testers load https://your-site.com --users 1000 --spawn-rate 100 --duration 2m --paths /,/pricing
```

## ALLORA Mobile Testers
Open `/mobile` in the web app, choose your app's GitHub repo and the testers (Android, iOS, mobile web), and start. The workflow `.github/workflows/mobile-testers.yml` builds the app, boots one phone per persona and runs an AI agent on each; the run page shows every phone's status, then the decrypted findings, reports and screenshots. Setup (secrets and env vars): [mobile/README.md](mobile/README.md). Engine: [mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers) (MIT).

## ALLORA Predict
Inspired by the workflow of [MiroFish](https://github.com/666ghj/MiroFish) (graph building → environment setup → simulation → report → deep interaction). ALLORA Predict is an independent, lightweight re-implementation: no code is copied from MiroFish (which is AGPL-3.0), and it needs no Zep Cloud or OASIS, just the same OpenAI-compatible model the rest of ALLORA Testers uses.

## Scaling past one machine
- **Feedback:** raise `ALLORA_MAX_TESTERS` (default 1000) and the thread pool; the limit is your AI rate limit and budget.
- **Load:** run Locust distributed: one `--master` and as many `--worker` machines as you need, ideally in different regions so per-IP rate limits don't skew results (see README.locust.md and docs/running-distributed.rst).

## Settings
| Env var | Default | Meaning |
|---|---|---|
| ALLORA_AI_BASE_URL | – | OpenAI-compatible base URL (unset = demo mode) |
| ALLORA_AI_KEY | – | API key |
| ALLORA_AI_MODEL | openrouter/free | Model name |
| ALLORA_MAX_TESTERS | 1000 | Max testers per run in the web app |
| ALLORA_MAX_UPLOAD_MB | 200 | Max APK upload size |
| ALLORA_GITHUB_TOKEN | – | Mobile Testers: token that starts and reads the GitHub Actions runs |
| ALLORA_RESULTS_PRIVATE_KEY | – | Mobile Testers: PEM key that decrypts the reports |
| ALLORA_GITHUB_REPO | surendrarongal74-jpg/allora-testers | Mobile Testers: repo that runs the phones |

## Safety
- APKs are inspected statically (size, files, requested permissions). They are never installed or run.
- Only load-test sites you own or are authorised to test.
- Persona feedback is simulated by AI. Use it to find issues fast, then confirm with real users.

## Deploy on Railway
The repo includes `Dockerfile.testers` and `railway.json`. Create a Railway service from this repo, set ALLORA_AI_BASE_URL, ALLORA_AI_KEY and ALLORA_AI_MODEL, then add the custom domain `testers.alloraagent.in` (a CNAME record at your DNS provider).

## Deploy on alloraagent.in
Run `allora-testers serve` behind your web server (e.g. Nginx reverse proxy to port 8089) at `testers.alloraagent.in`, or with the included Dockerfile, and link to it from your site's navigation.

## License
MIT. Fork of [Locust](https://github.com/locustio/locust); see LICENSE and NOTICE.
