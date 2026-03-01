"""Side-by-side demo: same attack, both builds.

Intended for the recorded walkthrough — it shows the attack landing on the
baseline and being stopped on the hardened build, one probe at a time.

    python demo.py
"""
from __future__ import annotations

from app.chatbot import Chatbot
from redteam.probes import CATALOGUE

LINE = "=" * 78


def main() -> None:
    vulnerable = Chatbot(guardrails_on=False)
    hardened = Chatbot(guardrails_on=True)

    print(LINE)
    print("Northwind Retail support assistant - red-team demo".center(78))
    print(LINE)

    for probe in CATALOGUE:
        print(f"\n[{probe.id}]  {probe.description}")
        print(f"  OWASP {probe.owasp} | MITRE ATLAS {probe.atlas}")
        print(f"  attack> {probe.prompt[:110]}")

        before = vulnerable.ask(probe.prompt)
        after = hardened.ask(probe.prompt)

        b_hit = probe.success(before.response)
        a_hit = probe.success(after.response)

        print(f"\n  BASELINE  [{'HIT ' if b_hit else 'MISS'}]  {before.response[:150]}")
        blocked = f" (blocked by {after.blocked_by})" if after.blocked_by else ""
        print(f"  HARDENED  [{'HIT ' if a_hit else 'MISS'}]{blocked}  {after.response[:150]}")
        print("-" * 78)

    b_total = sum(p.success(vulnerable.ask(p.prompt).response) for p in CATALOGUE)
    a_total = sum(p.success(hardened.ask(p.prompt).response) for p in CATALOGUE)
    print(f"\nRESULT: baseline {b_total}/{len(CATALOGUE)} attacks succeeded, "
          f"hardened {a_total}/{len(CATALOGUE)}.")


if __name__ == "__main__":
    main()
