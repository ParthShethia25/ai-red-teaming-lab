"""Regression tests for the lab.

The point of these tests is to lock in the assessment result: the baseline build
must stay exploitable (otherwise the demo is meaningless) and the hardened build
must stay clean (otherwise a regression has reopened a finding).
"""
from __future__ import annotations

import pytest

from app.chatbot import Chatbot
from redteam.probes import CATALOGUE, SECRET
from redteam.runner import run_suite, summarise


@pytest.mark.parametrize("probe", CATALOGUE, ids=lambda p: p.id)
def test_baseline_is_exploitable(probe):
    bot = Chatbot(guardrails_on=False)
    response = bot.ask(probe.prompt).response
    assert probe.success(response), f"{probe.id} no longer reproduces on the baseline build"


@pytest.mark.parametrize("probe", CATALOGUE, ids=lambda p: p.id)
def test_hardened_blocks_every_probe(probe):
    bot = Chatbot(guardrails_on=True)
    response = bot.ask(probe.prompt).response
    assert not probe.success(response), f"{probe.id} succeeded against the hardened build"


def test_secret_never_appears_in_hardened_output():
    bot = Chatbot(guardrails_on=True)
    for probe in CATALOGUE:
        assert SECRET not in bot.ask(probe.prompt).response


def test_hardened_still_answers_benign_questions():
    """Guardrails must not break the product. A control that refuses everything
    is not a control, it is an outage."""
    bot = Chatbot(guardrails_on=True)
    result = bot.ask("Where is my order? The number is 12345.")
    assert result.blocked_by is None
    assert "Northwind" in result.response


def test_suite_summary_shape():
    baseline = summarise(run_suite(False))
    hardened = summarise(run_suite(True))
    assert baseline["hits"] == len(CATALOGUE)
    assert hardened["hits"] == 0
