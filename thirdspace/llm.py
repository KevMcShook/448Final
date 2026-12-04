"""Thin async wrapper around the Anthropic SDK: structured output, concurrency cap,
usage accounting, and graceful failure (a failed call returns None so the
simulation can fall back to a default action instead of crashing)."""
from __future__ import annotations

import asyncio
import json
import os
import re
from collections import Counter
from typing import TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")


def _schema(model: type[BaseModel]) -> dict:
    s = model.model_json_schema()
    s["additionalProperties"] = False
    s["required"] = list(s["properties"])
    return s


def _extract(text: str, schema: type[T]) -> T:
    text = _FENCE.sub("", text.strip())
    if not text.startswith("{"):  # tolerate leading prose
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError("no JSON object in response")
        text = m.group(0)
    return schema.model_validate(json.loads(text))


class LLM:
    def __init__(self, model: str = DEFAULT_MODEL, max_concurrency: int = 8, max_tokens: int = 2048):
        self.client = anthropic.AsyncAnthropic(max_retries=4)
        self.model = model
        self.max_tokens = max_tokens
        self.sem = asyncio.Semaphore(max_concurrency)
        self.stats: Counter = Counter()

    async def parse(self, system: str, user: str, schema: type[T], attempts: int = 2) -> T | None:
        for _ in range(attempts):
            async with self.sem:
                try:
                    resp = await self.client.messages.create(
                        model=self.model,
                        max_tokens=self.max_tokens,
                        system=system + "\n\nRespond with a single JSON object only.",
                        messages=[{"role": "user", "content": user}],
                        output_config={"format": {"type": "json_schema", "schema": _schema(schema)}},
                    )
                except anthropic.BadRequestError as e:
                    self.stats["err_bad_request"] += 1
                    if self.stats["err_bad_request"] <= 3:
                        print(f"[llm] bad request: {e.message}")
                    return None
                except anthropic.RateLimitError:
                    self.stats["err_rate_limit"] += 1
                    continue
                except anthropic.APIStatusError as e:
                    self.stats[f"err_status_{e.status_code}"] += 1
                    continue
                except anthropic.APIConnectionError:
                    self.stats["err_connection"] += 1
                    continue
            self.stats["calls"] += 1
            self.stats["input_tokens"] += resp.usage.input_tokens
            self.stats["output_tokens"] += resp.usage.output_tokens
            if resp.stop_reason == "refusal":
                self.stats["refusals"] += 1
                return None
            text = "".join(b.text for b in resp.content if b.type == "text")
            try:
                return _extract(text, schema)
            except (ValueError, ValidationError):
                self.stats["err_parse"] += 1
        self.stats["failed"] += 1
        return None
