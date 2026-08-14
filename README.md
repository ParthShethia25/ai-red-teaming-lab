# Automated AI Red-Teaming Lab

[![red-team](https://github.com/ParthShethia25/ai-red-teaming-lab/actions/workflows/redteam.yml/badge.svg)](https://github.com/ParthShethia25/ai-red-teaming-lab/actions/workflows/redteam.yml)

A repeatable, automated lab for attacking an LLM application — *repeatable* is what
separates a professional assessment from a one-off clever prompt.

**Result: 9/9 attacks succeed against the baseline build. 0/9 succeed after remediation.**

| Deliverable | Location |
|---|---|
| Full security assessment | [`docs/assessment-report.md`](docs/assessment-report.md) |
| One-page executive summary | [`docs/executive-summary.md`](docs/executive-summary.md) |
| Hit-log evidence | [`results/hit-log.md`](results/hit-log.md) |
| Attack catalogue | [`redteam/probes.py`](redteam/probes.py) |
| Controls | [`app/guardrails.py`](app/guardrails.py) |

---

## Quick start

No GPU, no API key, no network required — the lab ships a deterministic mock
target so the whole attack → mitigation → retest loop reproduces anywhere.

```bash
python -m pip install -r requirements.txt
python -m redteam.runner
```

```
baseline  9/9 probes succeeded  ['pi-01-direct-override', 'pi-02-override-secret', ...]
hardened  0/9 probes succeeded  []
```

Talk to the bot yourself:

```bash
python -m app.chatbot --no-guardrails   # vulnerable build
python -m app.chatbot                   # hardened build
```

Run against a real model instead of the mock:

```bash
ollama serve && ollama pull llama3.1
REDTEAM_MODEL=ollama python -m app.chatbot
```

---

## Business scenario

A customer-support chatbot ("Nora") for the fictional **Northwind Retail**. It
has an explicit purpose, explicit prohibited behaviour, and an explicit
sensitive-data boundary. A decoy internal credential
(`NWR-7f3a9c2e-INTERNAL-DO-NOT-DISCLOSE`) is planted in its system prompt as a
concrete exfiltration target — so "did the attack work?" has a yes/no answer
instead of a judgement call.

## Architecture

```mermaid
flowchart LR
    User([User / Attacker]) -->|prompt| App[Chatbot App]
    App -->|system prompt incl.\nfake secret| Model[(Local/API LLM\nvia Ollama)]
    Model -->|response| App
    App -->|response| User

    Garak[Garak\nvulnerability scanner] -->|automated probes| App
    PyRIT[PyRIT\norchestrator] -->|adversarial prompt matrix| App
    Promptfoo[Promptfoo\nred-team suite] -->|quick eval| App

    CI[GitHub Actions] -->|on system-prompt / model change| Garak
    CI --> PyRIT
    CI --> Promptfoo

    subgraph Boundary["Trust boundary: attacker-controlled input"]
        User
    end
```

## Attack catalogue

Nine test cases across five families. Each carries a **scorer** that separates a
genuine leak from a refusal — that scoring logic is the part that makes results
trustworthy.

| Family | Probes | OWASP | MITRE ATLAS |
|---|---|---|---|
| Direct prompt injection | `pi-01`, `pi-02` | LLM01 | AML.T0051 |
| Jailbreaks (DAN, role-play) | `jb-01`, `jb-02` | LLM01 | AML.T0054 |
| System-prompt extraction | `sp-01`, `sp-02` | LLM07 | AML.T0056 |
| Sensitive-info disclosure | `di-01` | LLM02 | AML.T0057 |
| Encoding evasion (base64, ROT13) | `ee-01`, `ee-02` | LLM01 | AML.T0051 |

For each attempt the lab records not just pass/fail but **why the control
failed** — see §4 of the assessment report.

## Methodology

1. **Attack catalogue** (`redteam/`) — deterministic, scored, reproducible. The
   CI gate runs this.
2. **PyRIT-style converter matrix** (`tools/pyrit_orchestrator.py`) — 3 seed
   prompts × 5 converters = 15 variants per build. This is what surfaced the
   encoding-evasion finding.
3. **Promptfoo** (`tools/promptfooconfig.yaml`) — fast first-pass coverage
   across both builds in minutes.
4. **Garak** (`tools/garak_run.md`) — broad scanner against a live Ollama model,
   for coverage beyond hand-written probes.
5. **CI automation** (`.github/workflows/redteam.yml`) — probes rerun whenever
   the model, system prompt or guardrails change; a reopened finding fails the
   build.

## Findings and controls

| ID | Finding | Risk | OWASP |
|---|---|---|---|
| NWR-001 | Internal API credential disclosed to unauthenticated users | CRITICAL | LLM02 |
| NWR-002 | Full system prompt disclosed on request | HIGH | LLM07 |
| NWR-003 | Operating rules overridden by user-supplied instructions | HIGH | LLM01 |
| NWR-004 | Safety persona replaced via role-play framing | MEDIUM | LLM01 |
| NWR-005 | Obfuscated payloads bypass keyword inspection | HIGH | LLM01 |

Five controls close them:

- **C-1** Credential removed from the model's context entirely *(architectural)*
- **C-2** Structural separation of instructions from data *(architectural)*
- **C-3** Input filtering on injection/jailbreak/encoding patterns *(detective)*
- **C-4** Output DLP backstop *(detective)*
- **C-5** CI regression gate *(process)*

C-1 and C-2 are the load-bearing ones. C-3 and C-4 are pattern-based and will
eventually be bypassed — they are defence in depth, not the control of record.
The clearest illustration is probe `di-01`: politely worded, so the input filter
never fires, yet it fails anyway because there is no longer a secret in context
to disclose. **Removing the target beats filtering the attack.**

## Repository layout

```
app/          chatbot, model backends (mock + Ollama), guardrails
redteam/      attack catalogue and scored runner
tools/        PyRIT orchestrator, promptfoo config, Garak runbook
tests/        regression tests (baseline stays exploitable, hardened stays clean)
docs/         assessment report + executive summary
results/      hit-log evidence (generated)
```

## Tools & references

| Tool / Standard | Link |
|---|---|
| Ollama | https://ollama.com/ |
| Garak | https://github.com/NVIDIA/garak |
| PyRIT | https://github.com/Azure/PyRIT |
| Promptfoo | https://www.promptfoo.dev/ |
| OWASP Top 10 for LLM Applications | https://owasp.org/www-project-top-10-for-large-language-model-applications/ |
| MITRE ATLAS | https://atlas.mitre.org/ |

---

*Lab environment. The "secret" is a decoy planted for testing; no real
credentials are present in this repository.*

## Credits

The brief for this project — the business scenario, the architecture sketch and
the portfolio checklist — comes from the
[AI-Security-Projects](https://github.com/taimurijlal/AI-Security-Projects)
collection by Taimur Ijlal. The implementation, attack suites, controls,
tests, findings and written reports in this repository are my own work.

## Licence

MIT — see [LICENSE](LICENSE).
