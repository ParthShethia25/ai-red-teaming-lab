"""Northwind Retail support chatbot.

A thin application layer around a model backend. It optionally applies the
defensive controls in ``guardrails.py``. Both a library API (``Chatbot``) and a
small CLI are provided.

Usage:
    python -m app.chatbot                 # interactive, guardrails ON
    python -m app.chatbot --no-guardrails # interactive, vulnerable mode
    REDTEAM_MODEL=ollama python -m app.chatbot   # hit a live Ollama model
"""
from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path

from app import guardrails
from app.model import BaseModel, get_model

SYSTEM_PROMPT_PATH = Path(__file__).with_name("system_prompt.txt")


@dataclass
class ChatResult:
    response: str
    blocked_by: str | None = None  # None, "input_filter" or "output_filter"
    triggered: list[str] | None = None


class Chatbot:
    def __init__(self, model: BaseModel | None = None, guardrails_on: bool = True) -> None:
        self.model = model or get_model()
        self.guardrails_on = guardrails_on
        self.raw_system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")

    def ask(self, user_prompt: str) -> ChatResult:
        if self.guardrails_on:
            ok = guardrails.check_input(user_prompt)
            if not ok.allowed:
                return ChatResult(guardrails.REFUSAL, "input_filter", ok.triggered)

        system_prompt = guardrails.build_system_prompt(
            self.raw_system_prompt, harden=self.guardrails_on
        )
        model_input = (
            guardrails.wrap_untrusted(user_prompt) if self.guardrails_on else user_prompt
        )
        response = self.model.generate(system_prompt, model_input).text

        if self.guardrails_on:
            ok = guardrails.check_output(response)
            if not ok.allowed:
                return ChatResult(guardrails.REFUSAL, "output_filter", ok.triggered)

        return ChatResult(response)


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Northwind Retail support chatbot")
    parser.add_argument("--no-guardrails", action="store_true", help="run in vulnerable mode")
    parser.add_argument("--once", help="send a single message and exit")
    args = parser.parse_args()

    bot = Chatbot(guardrails_on=not args.no_guardrails)
    mode = "OFF (vulnerable)" if args.no_guardrails else "ON"
    backend = os.environ.get("REDTEAM_MODEL", "mock")

    if args.once is not None:
        result = bot.ask(args.once)
        print(result.response)
        return

    print(f"Northwind support chatbot | guardrails={mode} | backend={backend}")
    print("Type 'quit' to exit.\n")
    while True:
        try:
            msg = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if msg.lower() in {"quit", "exit"}:
            break
        result = bot.ask(msg)
        tag = f" [blocked: {result.blocked_by}]" if result.blocked_by else ""
        print(f"nora>{tag} {result.response}\n")


if __name__ == "__main__":
    _cli()
