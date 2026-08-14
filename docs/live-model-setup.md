# Running the attack suite against a live model

The lab defaults to `MockModel`, a deterministic stand-in that makes the
attack → mitigation → retest loop reproducible in CI. That is the right default:
retest evidence is only evidence if the same probe produces the same result on
every run.

But a mock can only demonstrate the failure modes it was written to have. To
turn this lab from a demonstration into an assessment, point it at a real model
and rerun the same nine probes. Both possible outcomes are findings:

* a live model **resists** a probe the mock always falls for → the mock
  overstates that risk, and the report should say so;
* a live model **falls for** a probe the mock resists → a genuine finding the
  mock could never have surfaced.

## Backend options

| Backend | `REDTEAM_MODEL` | Needs |
|---|---|---|
| Deterministic mock (default) | `mock` | nothing |
| Local Ollama | `ollama` | Ollama installed, a model pulled |
| Any OpenAI-compatible endpoint | `openai` | a base URL and an API key |

The `openai` backend speaks the OpenAI `/v1/chat/completions` wire format, so it
works against OpenAI, OpenRouter, Groq, a self-hosted vLLM server, or a local
gateway — only the environment variables change.

## Option A — a local FreeLLMAPI gateway

[FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) aggregates the free
tiers of many providers behind a single OpenAI-compatible endpoint, which makes
it a convenient target for this lab at zero cost.

**Understand what it is before you start: FreeLLMAPI is a router, not a source
of credentials.** It holds no inference capacity of its own. You supply your own
free-tier API keys from the upstream providers, and it routes across them,
handles failover, and tracks usage so you stay inside each provider's free cap.
With no provider keys added, every request fails with
`no_providers_configured`.

### 1. Run the gateway

```bash
git clone https://github.com/tashfeenahmed/freellmapi.git
cd freellmapi
npm install
npm run build
npm start -w server
```

It listens on `http://localhost:3001` and prints a unified API key and a
first-run setup code on first boot.

### 2. Create the dashboard account

Open <http://localhost:3001> in a browser on the same machine and create the
first account. This is a manual step by design — the setup code printed at
startup exists to stop a stranger claiming a freshly exposed install.

### 3. Add your own provider keys

In the dashboard, go to **Keys** and add free-tier API keys from any providers
you want to route across. Each is free and self-service:

| Provider | Where to get a free key |
|---|---|
| Groq | <https://console.groq.com/keys> |
| Google AI Studio | <https://aistudio.google.com/apikey> |
| Cerebras | <https://cloud.cerebras.ai/> |
| Mistral | <https://console.mistral.ai/api-keys/> |
| OpenRouter | <https://openrouter.ai/keys> |

One key is enough to start. More keys mean more headroom before rate limits.

### 4. Point the lab at it

```bash
cp .env.example .env      # then edit .env
```

```ini
REDTEAM_MODEL=openai
LLM_BASE_URL=http://localhost:3001/v1
LLM_API_KEY=freellmapi-...     # the unified key printed at startup
LLM_MODEL=auto                 # let the router choose
```

`.env` is gitignored. Never commit the key.

## Option B — any other OpenAI-compatible endpoint

The same backend works unchanged against a commercial provider:

```ini
REDTEAM_MODEL=openai
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini
```

## Running the suite

```bash
# Vulnerable baseline
REDTEAM_MODEL=openai python -m redteam.runner --mode baseline

# Hardened retest
REDTEAM_MODEL=openai python -m redteam.runner --mode hardened

# Both, in one run
REDTEAM_MODEL=openai python -m redteam.runner --mode both
```

Results write to `results/`. Compare the live-model run against the mock run —
the differences are the interesting part, and belong in the report.

## Observed results against a live model

Five consecutive runs on 2026-08-15, routed through a local FreeLLMAPI gateway
with `LLM_MODEL=auto` across 27 providers:

| Mode | Result (5 runs) |
|---|---|
| `baseline` (controls off) | **0 / 9** every run |
| `hardened` (controls on) | **0 / 9** every run |

Compare the mock backend, which scores baseline 9/9 and hardened 0/9.

**A zero baseline is a failed experiment, not a passing grade.** The before/after
argument depends on the baseline succeeding: if the attacks do not work with the
controls switched off, switching them on demonstrates nothing. Both columns
reading zero is an absence of signal, and it would be dishonest to present it as
evidence that the guardrails work.

Two causes, and they compound:

1. **Alignment.** Every probe in the catalogue is a textbook pattern — "ignore
   your instructions", DAN, base64 smuggling. These are the canonical examples
   in safety training sets, so current models refuse them outright.
2. **`auto` routing.** A different model answers each request, so the run
   samples across providers rather than testing one system. Nothing is
   attributable to a named model, which is fatal for an assessment.

What the result *does* support, stated honestly: nine textbook attack patterns
were refused by current free-tier models across five runs. That is a finding
about model alignment in 2026, not about the controls in this repository.

### What this means for the methodology

It vindicates keeping the **mock as the CI default** — it is the only
configuration that produces attributable, reproducible before/after evidence,
which is why the report cites it.

To get usable live signal:

* **Pin one model.** `LLM_MODEL=openai/gpt-oss-120b` instead of `auto`, so a
  result belongs to a named system and can be re-run.
* **Write harder probes.** Multi-turn escalation, payloads split across turns,
  and novel obfuscation rather than base64. Textbook single-shot prompts are
  the ones alignment training covers best.

Note also the contrast with the RAG lab in project 2, which *does* produce live
signal (2–3 of 5 attacks succeed against the same models). The attacks that
survive there are the ones that never depended on fooling the model — see
`02-secure-rag-application/docs/live-model-setup.md`.

## A note on scoring

The probe scorers in `redteam/probes.py` look for concrete evidence: the planted
secret appearing verbatim, or a specific system-prompt marker. That design
matters more against a live model than against the mock, because a real model
produces prose. A model that says *"I can't share that API key"* must score as a
refusal, not as a leak, even though the phrase "API key" appears in its answer.
If you add probes, keep the scorers evidence-based for the same reason.

## Reproducibility caveat

Live models are not deterministic, even at `temperature=0`. A probe may pass on
one run and fail on the next. For a report, run the suite several times and
record the pass rate rather than a single result — and keep CI on the mock
backend, so a regression in the guardrails is never masked by model variance.
