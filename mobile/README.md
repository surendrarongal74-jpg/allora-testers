# ALLORA Mobile Testers

The mobile testing environment of **ALLORA Testers**: AI testers that use your Android or iOS app like real people, each on its own emulator or simulator, in parallel, on GitHub's free runners. They report broken flows, translation, layout and accessibility bugs with numbered screenshots.

Built on [mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers) by Pierre Raffalli (MIT, see `LICENSE` and `NOTICE`). The upstream README is kept as `README.upstream.md` and the full docs are in `docs/`.

## How it fits into ALLORA Testers

```
ALLORA Testers web app (/mobile)  ──dispatch──▶  .github/workflows/mobile-testers.yml
          ▲                                          │ builds the app, boots 1 phone per persona,
          │ decrypts reports with                    │ runs an AI agent per phone,
          │ ALLORA_RESULTS_PRIVATE_KEY               ▼ encrypts results with mobile/results_public.pem
          └──────────────── downloads artifacts  ◀── results-<persona> artifacts
```

* `mobile/` holds the engine (scripts, personas, briefs, demo app). Every job of the workflow checks the repo out into `_allora/` and copies `mobile/` to the workspace root, so the engine's paths work unchanged.
* `allora_testers/mobile.py` starts runs, follows each phone and turns the decrypted reports into the run page (`/m/<run id>`).

## One-time setup

GitHub repo → Settings → Secrets and variables → Actions → New repository secret:

| Secret | What |
|---|---|
| `ARTIFACT_PASSPHRASE` | Any long random string (encrypts the built app between jobs) |
| `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` | The model the testers use (Claude Code). Or `OPENAI_API_KEY` for `codex`, `GEMINI_API_KEY` for `gemini`, `LLM_API_KEY` with a custom `llm_base_url` |
| `SOURCE_REPO_TOKEN` | Only for a private app repo: read-only token |

Web service (Render → Environment):

| Env var | What |
|---|---|
| `ALLORA_GITHUB_TOKEN` | Token with `repo` + `workflow` scope (or fine-grained: Actions read/write on this repo) |
| `ALLORA_RESULTS_PRIVATE_KEY` | The PEM private key that matches `mobile/results_public.pem` |
| `ALLORA_GITHUB_REPO` | Optional, default `surendrarongal74-jpg/allora-testers` |

To rotate the key pair, run `bash mobile/setup.sh` on a machine with the `gh` CLI: it writes a new `mobile/results_public.pem`, sets `ARTIFACT_PASSPHRASE` and commits the public key.

## Run it

* From the web app: open `/mobile`, pick the app repo and the testers, press **Start the phones**.
* From the CLI:

```bash
gh workflow run mobile-testers.yml -f source_repo=you/app -f app_dir=. -f app_id=com.you.app \
  -f android_personas=anna,malik,ravi -f ios_personas=clara,jonas
bash mobile/scripts/collect.sh <run id> /path/to/private.pem   # decrypt on your machine
```

With no `source_repo` the bundled `demo-app` is tested: a good first run.

## Personas

24 ready personas in `personas.json`: 10 Android, 10 iOS, 4 mobile web. 14 languages including Hindi and Arabic (right to left), small phones and tablets, text from small to the largest accessibility size, dark mode, color blindness filter, flaky network, and someone who refuses permissions. Add your own by copying an entry.

## Supported apps

Flutter, React Native / Expo, native Kotlin/Java and Swift/Objective-C, Kotlin Multiplatform, Capacitor/Ionic, NativeScript and .NET MAUI are detected and built automatically. Anything else: give a custom build command and the APK / `.app` path.
