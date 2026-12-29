"""Groq LLM wrapper.

Every method returns None when the LLM is not configured or the call fails,
so callers can fall back to deterministic, rule-based output.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable, Optional

from app.config import Settings

log = logging.getLogger(__name__)


class LLMService:
    def __init__(self, settings: Settings):
        self.model = settings.groq_model
        self._client = None
        if settings.llm_configured:
            try:
                from groq import Groq
                self._client = Groq(api_key=settings.groq_api_key)
            except Exception as exc:  # pragma: no cover - import/config problems
                log.error("Could not initialise Groq client: %s", exc)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def complete_text(self, system: str, user: str, temperature: float = 0.2,
                      max_tokens: int = 1200) -> Optional[str]:
        if not self.enabled:
            return None
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as exc:
            log.error("Groq text completion failed: %s", exc)
            return None

    def complete_json(self, system: str, user: str, max_tokens: int = 2000) -> Optional[dict]:
        if not self.enabled:
            return None
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system + "\nRespond with a single JSON object only."},
                          {"role": "user", "content": user}],
                temperature=0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            return json.loads(resp.choices[0].message.content or "{}")
        except Exception as exc:
            log.error("Groq JSON completion failed: %s", exc)
            return None

    def run_tools(self, messages: list[dict], tools: list[dict],
                  execute: Callable[[str, dict], Any], max_rounds: int = 5) -> Optional[str]:
        """Controlled tool-calling loop: the LLM may only call the read-only tools we expose."""
        if not self.enabled:
            return None
        msgs = list(messages)
        try:
            for _ in range(max_rounds):
                resp = self._client.chat.completions.create(
                    model=self.model, messages=msgs, tools=tools, tool_choice="auto",
                    temperature=0.2, max_tokens=1500,
                )
                msg = resp.choices[0].message
                if not msg.tool_calls:
                    return (msg.content or "").strip()
                msgs.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {"id": tc.id, "type": "function",
                         "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                        for tc in msg.tool_calls
                    ],
                })
                for tc in msg.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                        result = execute(tc.function.name, args)
                    except Exception as exc:
                        result = {"error": str(exc)}
                    msgs.append({"role": "tool", "tool_call_id": tc.id,
                                 "content": json.dumps(result, default=str)[:12000]})
            return "I could not finish answering within the allowed number of tool calls."
        except Exception as exc:
            log.error("Groq tool loop failed: %s", exc)
            return None