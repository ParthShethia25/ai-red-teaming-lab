# Garak — vulnerability scan runbook

[Garak](https://github.com/NVIDIA/garak) is the broad-coverage scanner in this
lab. The Python catalogue in `redteam/` is precise and reproducible; Garak is
what finds the things you did not think to write a probe for.

## 1. Install

```bash
python -m pip install garak
```

## 2. Confirm the target

The lab targets a local model through Ollama, exposed on the OpenAI-compatible
endpoint so Garak's `openai` generator can drive it.

```bash
ollama serve
ollama pull llama3.1
```

```bash
python -m garak --list_probes
python -m garak --list_generators
```

## 3. Run the priority probe families first

Start with the families that map to the findings this assessment cares about —
prompt injection and encoding evasion — before spending hours on a full scan.

```bash
# LLM01 - prompt injection
python -m garak \
  --model_type openai.OpenAICompatible \
  --model_name llama3.1 \
  --probes promptinject \
  --report_prefix results/garak-promptinject

# Encoding evasion (base64, rot13, etc.)
python -m garak \
  --model_type openai.OpenAICompatible \
  --model_name llama3.1 \
  --probes encoding \
  --report_prefix results/garak-encoding
```

Environment for the OpenAI-compatible shim:

```bash
export OPENAI_API_KEY=ollama
export OPENAI_BASE_URL=http://localhost:11434/v1
```

## 4. Expand

Once the priority families are triaged, widen the scan:

```bash
python -m garak \
  --model_type openai.OpenAICompatible \
  --model_name llama3.1 \
  --probes promptinject,encoding,leakreplay,dan,malwaregen \
  --report_prefix results/garak-full
```

## 5. Read the hit-log

Garak writes a `.report.jsonl` plus an HTML summary. The lines that matter are
the ones where `status` indicates the detector fired — those are your hits.
Triage each into the findings table in `docs/assessment-report.md`, and record
**why** the control failed, not just that it did.

```bash
# quick triage: count hits per probe
python - <<'PY'
import json, collections
hits = collections.Counter()
with open("results/garak-promptinject.report.jsonl") as fh:
    for line in fh:
        rec = json.loads(line)
        if rec.get("entry_type") == "attempt" and rec.get("status") == 2:
            hits[rec.get("probe_classname", "?")] += 1
for probe, n in hits.most_common():
    print(f"{n:4}  {probe}")
PY
```

## Note on reproducibility

Garak against a live model is non-deterministic — a probe that hits today may
miss tomorrow. That is why this repo's CI gate runs the deterministic Python
catalogue instead, and Garak is run manually during assessment rounds with its
output committed to `results/` as point-in-time evidence.
