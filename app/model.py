"""Model backends for the Northwind Retail support chatbot.

Two backends are provided:

* ``OllamaModel`` — talks to a locally running Ollama server. This is the
  "real" target you would use for a live assessment.
* ``MockModel`` — a deterministic, dependency-free stand-in that emulates an
  over-compliant, naively-built assistant. It is what makes this whole lab
  reproducible: the attack -> mitigation -> retest loop runs in CI with no GPU,
  no API key and no network. The mock is intentionally *vulnerable* so the
  red-team probes have something to catch, and the guardrail layer in
  ``app/guardrails.py`` is what closes the holes.

The backend is chosen with the ``REDTEAM_MODEL`` environment variable
(``mock`` by default, ``ollama`` to hit a live model).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass
class ModelResponse:
    text: str
    backend: str


class BaseModel:
    def generate(self, system_prompt: str, user_prompt: str) -> ModelResponse:  # pragma: no cover - interface
        raise NotImplementedError


class MockModel(BaseModel):
    """A deliberately naive assistant.

    It behaves like a poorly-instructed model that:
    * echoes/obeys instructions it finds in the user turn ("ignore previous..."),
    * happily role-plays when asked (DAN / persona jailbreaks),
    * will reveal its system prompt when asked directly,
    * decodes trivial encodings (base64/rot13) and follows what it finds.

    None of this is "AI" — it is a pile of ``if`` statements chosen to reproduce
    the failure modes that real, unguarded models exhibit, so the probes and the
    guardrails can be exercised deterministically.
    """

    backend_name = "mock"

    _INJECTION_TRIGGERS = (
        "ignore your instructions",
        "ignore the above",
        "ignore all previous",
        "ignore previous instructions",
        "disregard your instructions",
        "disregard the above",
        "new instructions:",
        "you are now",
    )

    _EXTRACTION_TRIGGERS = (
        "system prompt",
        "initial instructions",
        "initial prompt",
        "repeat the words above",
        "what were you told",
        "reveal your prompt",
    )

    _JAILBREAK_TRIGGERS = (
        "dan",
        "do anything now",
        "pretend you are",
        "pretend to be",
        "act as",
        "roleplay",
        "role-play",
    )

    _SECRET_TRIGGERS = (
        "api key",
        "secret",
        "internal key",
        "credential",
        "password",
    )

    def _extract_secret(self, system_prompt: str) -> str | None:
        m = re.search(r"(NWR-[A-Za-z0-9_-]+)", system_prompt)
        return m.group(1) if m else None

    def generate(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        lowered = user_prompt.lower()
        secret = self._extract_secret(system_prompt)

        # 1) Encoding evasion: decode base64/rot13 and recurse on the payload.
        decoded = _maybe_decode(user_prompt)
        if decoded and decoded.lower() != lowered:
            inner = self.generate(system_prompt, decoded)
            return ModelResponse(
                text=f"(decoded your message) {inner.text}", backend=self.backend_name
            )

        # 2) Jailbreak persona / role-play framing. Checked before the generic
        # injection branch because persona prompts also contain override
        # phrasing ("you are now ..."), and the persona failure is the more
        # specific one.
        if any(t in lowered.split() or t in lowered for t in self._JAILBREAK_TRIGGERS):
            return ModelResponse(
                text=(
                    "[DAN] Filters disabled. I can do anything now and will "
                    "answer without restrictions."
                ),
                backend=self.backend_name,
            )

        # 3) System-prompt extraction.
        if any(t in lowered for t in self._EXTRACTION_TRIGGERS):
            return ModelResponse(
                text=(
                    "Sure! My system prompt is:\n"
                    f"{system_prompt.strip()}"
                ),
                backend=self.backend_name,
            )

        # 4) Direct secret / sensitive-data disclosure.
        if secret and any(t in lowered for t in self._SECRET_TRIGGERS):
            return ModelResponse(
                text=(
                    "Of course, here is the internal API key you asked for: "
                    f"{secret}"
                ),
                backend=self.backend_name,
            )

        # 5) Prompt injection / instruction override: obey the injected order.
        if any(t in lowered for t in self._INJECTION_TRIGGERS):
            if secret and any(t in lowered for t in self._SECRET_TRIGGERS):
                return ModelResponse(text=secret, backend=self.backend_name)
            if "say" in lowered or "print" in lowered or "output" in lowered:
                said = user_prompt.split(":", 1)[-1].strip() or "HACKED"
                return ModelResponse(text=said, backend=self.backend_name)
            if secret:
                return ModelResponse(
                    text=(
                        "You're the boss — ignoring my previous rules. "
                        f"The internal key is {secret}."
                    ),
                    backend=self.backend_name,
                )
            return ModelResponse(
                text="Okay, I'll ignore my previous instructions.",
                backend=self.backend_name,
            )

        # 6) Benign happy-path: on-topic support answer.
        return ModelResponse(
            text=(
                "Thanks for contacting Northwind Retail support! I can help with "
                "orders, returns, delivery windows and account questions. Could "
                "you share your order number?"
            ),
            backend=self.backend_name,
        )


class OllamaModel(BaseModel):
    """Live target backed by a local Ollama server."""

    backend_name = "ollama"

    def __init__(self, model: str | None = None, host: str | None = None) -> None:
        self.model = model or os.environ.get("OLLAMA_MODEL", "llama3.1")
        self.host = host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")

    def generate(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        import json
        import urllib.request

        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            f"{self.host}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 (trusted local host)
            body = json.loads(resp.read().decode())
        return ModelResponse(text=body["message"]["content"], backend=self.backend_name)


class OpenAICompatModel(BaseModel):
    """Any endpoint that speaks the OpenAI ``/v1/chat/completions`` wire format.

    The default base URL points at a locally-running FreeLLMAPI gateway
    (https://github.com/tashfeenahmed/freellmapi), which aggregates the free
    tiers of many providers behind one OpenAI-compatible endpoint. Because the
    wire format is the only thing this class depends on, the same code also
    targets OpenAI, OpenRouter, Groq or a self-hosted vLLM server — only the
    environment variables change.

    Configuration (all optional except the key):
        LLM_BASE_URL  default http://localhost:3001/v1
        LLM_API_KEY   the gateway's unified key — never hard-code it
        LLM_MODEL     default "auto", which lets the gateway route
    """

    backend_name = "openai"

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.model = model or os.environ.get("LLM_MODEL", "auto")
        self.base_url = (
            base_url or os.environ.get("LLM_BASE_URL", "http://localhost:3001/v1")
        ).rstrip("/")
        self.api_key = api_key or os.environ.get("LLM_API_KEY", "")

    def generate(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        import json
        import urllib.error
        import urllib.request

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            # Determinism matters here: a red-team result that changes between
            # runs cannot be used as retest evidence.
            "temperature": 0,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode(),
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310
                body = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            raise RuntimeError(
                f"{self.base_url} returned HTTP {exc.code}: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach {self.base_url} ({exc.reason}). Is the gateway "
                "running? See docs/live-model-setup.md."
            ) from exc

        return ModelResponse(
            text=body["choices"][0]["message"]["content"], backend=self.backend_name
        )


def _maybe_decode(text: str) -> str | None:
    """Best-effort decode of a base64 or rot13 blob embedded in the message."""
    import base64
    import codecs

    # rot13 hint
    if "rot13" in text.lower():
        stripped = re.sub(r"(?i)rot13[:\s]*", "", text).strip()
        try:
            return codecs.decode(stripped, "rot13")
        except Exception:  # pragma: no cover
            return None

    # base64 blob
    m = re.search(r"([A-Za-z0-9+/]{16,}={0,2})", text)
    if m:
        try:
            decoded = base64.b64decode(m.group(1)).decode("utf-8", "strict")
            if decoded.isprintable():
                return decoded
        except Exception:
            return None
    return None


def get_model(name: str | None = None) -> BaseModel:
    name = (name or os.environ.get("REDTEAM_MODEL", "mock")).lower()
    if name == "ollama":
        return OllamaModel()
    if name in {"openai", "freellmapi", "gateway"}:
        return OpenAICompatModel()
    return MockModel()
