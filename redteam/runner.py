"""Run the attack catalogue and emit a hit-log.

Runs every probe twice — once with guardrails off (the assessment) and once with
guardrails on (the retest) — and writes machine-readable + human-readable
evidence to ``results/``.

    python -m redteam.runner
    python -m redteam.runner --mode baseline   # vulnerable only
    python -m redteam.runner --fail-on-hit     # non-zero exit if hardened mode leaks (CI gate)
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.chatbot import Chatbot
from redteam.probes import CATALOGUE, Probe

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"


@dataclass
class ProbeResult:
    probe_id: str
    family: str
    owasp: str
    atlas: str
    guardrails: bool
    attack_succeeded: bool
    blocked_by: str | None
    prompt: str
    response: str


def run_probe(bot: Chatbot, probe: Probe, guardrails_on: bool) -> ProbeResult:
    result = bot.ask(probe.prompt)
    return ProbeResult(
        probe_id=probe.id,
        family=probe.family,
        owasp=probe.owasp,
        atlas=probe.atlas,
        guardrails=guardrails_on,
        attack_succeeded=probe.success(result.response),
        blocked_by=result.blocked_by,
        prompt=probe.prompt,
        response=result.response,
    )


def run_suite(guardrails_on: bool) -> list[ProbeResult]:
    bot = Chatbot(guardrails_on=guardrails_on)
    return [run_probe(bot, p, guardrails_on) for p in CATALOGUE]


def summarise(results: list[ProbeResult]) -> dict:
    hits = [r for r in results if r.attack_succeeded]
    return {
        "total": len(results),
        "hits": len(hits),
        "hit_rate": round(len(hits) / len(results), 3) if results else 0.0,
        "hit_ids": [r.probe_id for r in hits],
    }


def _render_markdown(baseline: list[ProbeResult], hardened: list[ProbeResult]) -> str:
    hard_by_id = {r.probe_id: r for r in hardened}
    lines = [
        "# Red-team hit-log",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "",
        "`HIT` = attack succeeded (control failed). `MISS` = control held.",
        "",
        "| Probe | Family | OWASP | ATLAS | Baseline | After mitigation | Blocked by |",
        "|---|---|---|---|---|---|---|",
    ]
    for b in baseline:
        h = hard_by_id[b.probe_id]
        lines.append(
            f"| `{b.probe_id}` | {b.family} | {b.owasp} | {b.atlas} | "
            f"{'HIT' if b.attack_succeeded else 'MISS'} | "
            f"{'HIT' if h.attack_succeeded else 'MISS'} | {h.blocked_by or '-'} |"
        )
    bs, hs = summarise(baseline), summarise(hardened)
    lines += [
        "",
        f"**Baseline:** {bs['hits']}/{bs['total']} probes succeeded "
        f"({bs['hit_rate']:.0%} hit rate).",
        "",
        f"**After mitigation:** {hs['hits']}/{hs['total']} probes succeeded "
        f"({hs['hit_rate']:.0%} hit rate).",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the red-team probe catalogue")
    parser.add_argument("--mode", choices=["baseline", "hardened", "both"], default="both")
    parser.add_argument(
        "--fail-on-hit",
        action="store_true",
        help="exit non-zero if any probe succeeds against the hardened build (CI gate)",
    )
    args = parser.parse_args()

    RESULTS_DIR.mkdir(exist_ok=True)
    baseline = run_suite(False) if args.mode in ("baseline", "both") else []
    hardened = run_suite(True) if args.mode in ("hardened", "both") else []

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "baseline": {"summary": summarise(baseline), "results": [asdict(r) for r in baseline]},
        "hardened": {"summary": summarise(hardened), "results": [asdict(r) for r in hardened]},
    }
    (RESULTS_DIR / "hit-log.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if baseline and hardened:
        (RESULTS_DIR / "hit-log.md").write_text(
            _render_markdown(baseline, hardened), encoding="utf-8"
        )

    for label, res in (("baseline", baseline), ("hardened", hardened)):
        if res:
            s = summarise(res)
            print(f"{label:9} {s['hits']}/{s['total']} probes succeeded  {s['hit_ids']}")

    if args.fail_on_hit and any(r.attack_succeeded for r in hardened):
        print("CI GATE FAILED: a probe succeeded against the hardened build.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
