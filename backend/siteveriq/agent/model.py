"""The model that leads a scan: a local vision model through Ollama (free) or Claude (metered).

One call = one JSON answer that fits a given schema. There is no silent stand-in: when the model cannot answer, the
caller gets ModelError and the scan says so.
"""

from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from ..budget import BudgetMeter, token_cost_usd
from ..config import AgentSettings, AISettings
from ..planner import make_client


class ModelError(Exception):
    """The message is safe to show and never holds key material."""


class BudgetSpent(ModelError):
    pass


@dataclass
class Reply:
    data: dict
    input_tokens: int
    output_tokens: int
    cost_usd: float
    seconds: float


def _numbered(schema: dict) -> dict:
    """Ollama fills properties in alphabetical order. Numbered names keep the order in which we want it to think."""
    out = dict(schema)
    if out.get("type") == "object":
        names = {k: f"{chr(97 + i)}_{k}" for i, k in enumerate(schema["properties"])}
        out["properties"] = {names[k]: _numbered(v) for k, v in schema["properties"].items()}
        out["required"] = [names[k] for k in schema["properties"]]
    elif out.get("type") == "array":
        out["items"] = _numbered(schema["items"])
    return out


def _plain(value):
    if isinstance(value, dict):
        return {re.sub(r"^[a-z]_", "", k): _plain(v) for k, v in value.items()}
    return [_plain(v) for v in value] if isinstance(value, list) else value


def _strict(schema: dict) -> dict:
    """Claude's structured outputs: every property required, nothing extra, no length limits."""
    out = {k: v for k, v in schema.items() if k not in ("maxLength", "maxItems")}
    if out.get("type") == "object":
        out["properties"] = {k: _strict(v) for k, v in schema["properties"].items()}
        out["required"], out["additionalProperties"] = list(schema["properties"]), False
    elif out.get("type") == "array":
        out["items"] = _strict(schema["items"])
    return out


def fit(value, schema: dict):
    """Check an answer against its schema and cut what is too long. Raises ModelError when it does not fit."""
    kind = schema["type"]
    if kind == "object":
        if not isinstance(value, dict):
            raise ModelError("bad_answer")
        return {k: fit(value.get(k), s) for k, s in schema["properties"].items()}
    if kind == "array":
        if not isinstance(value, list):
            raise ModelError("bad_answer")
        return [fit(v, schema["items"]) for v in value[: schema.get("maxItems", 20)]]
    if kind == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ModelError("bad_answer")
        return value
    if not isinstance(value, str) or ("enum" in schema and value not in schema["enum"]):
        raise ModelError("bad_answer")
    return re.sub(r"\s+", " ", value).strip()[: schema.get("maxLength", 300)]


class LocalModel:
    provider, local = "ollama", True

    def __init__(self, s: AgentSettings):
        self.s, self.name, self.stopped = s, s.model, False

    def stop(self) -> None:
        self.stopped = True

    def problem(self) -> str | None:
        try:
            with urllib.request.urlopen(self.s.url + "/api/tags", timeout=3) as r:
                names = {m.get("name") for m in json.load(r).get("models") or []}
        except (OSError, ValueError):
            return "not_running"
        return None if (self.name if ":" in self.name else self.name + ":latest") in names else "model_missing"

    def ask(self, system: str, text: str, schema: dict, image: bytes | None = None, max_tokens: int = 500) -> Reply:
        user: dict = {"role": "user", "content": text}
        if image:
            user["images"] = [base64.b64encode(image).decode()]
        options = {"num_ctx": self.s.context, "num_predict": max_tokens, "temperature": 0, "seed": 7}
        if self.s.threads:
            options["num_thread"] = self.s.threads
        self.stopped = False
        body = json.dumps({"model": self.name, "stream": True, "think": False, "keep_alive": "15m", "options": options,
                           "format": _numbered(schema), "messages": [{"role": "system", "content": system}, user]}).encode()
        began = time.monotonic()
        req = urllib.request.Request(self.s.url + "/api/chat", data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.s.timeout_s) as r:
                parts, out = [], {}
                for line in r:  # piece by piece, so that the end of a scan also ends the work (closing the connection stops it)
                    if self.stopped or time.monotonic() - began > self.s.timeout_s:
                        raise ModelError("model_timeout")
                    out = json.loads(line)
                    parts.append((out.get("message") or {}).get("content") or "")
        except urllib.error.HTTPError as exc:
            raise ModelError(f"model_http_{exc.code}") from None
        except (OSError, ValueError) as exc:
            raise ModelError("model_timeout" if "timed out" in str(exc) else "not_running") from None
        try:
            data = fit(_plain(json.loads("".join(parts))), schema)
        except (KeyError, json.JSONDecodeError):
            raise ModelError("bad_answer") from None  # cut off at max_tokens, usually
        return Reply(data, int(out.get("prompt_eval_count") or 0), int(out.get("eval_count") or 0), 0.0, time.monotonic() - began)


class ClaudeModel:
    provider, local = "anthropic", False

    def __init__(self, ai: AISettings, meter: BudgetMeter | None = None, client=None):
        self.ai, self.meter, self.name, self._client = ai, meter, ai.model, client

    def problem(self) -> str | None:
        if self.ai.key_problem or not self.ai.api_key_present:
            return "no_key"
        return "no_price" if self.ai.price_in_per_mtok is None or self.ai.price_out_per_mtok is None else None

    def ask(self, system: str, text: str, schema: dict, image: bytes | None = None, max_tokens: int = 500) -> Reply:
        if self._client is None:
            self._client = make_client(timeout=60.0, max_retries=1)
        prices = (self.ai.price_in_per_mtok, self.ai.price_out_per_mtok)
        limit = max(max_tokens, self.ai.max_output_tokens)  # thinking counts as output
        reserve = token_cost_usd(len((system + text).encode()) // 2 + (1700 if image else 0) + 400, limit, *prices)
        if self.meter and not self.meter.try_reserve_ai(reserve):
            raise BudgetSpent("ai_budget_spent")
        content: list[dict] = [{"type": "text", "text": text}]
        if image:
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                           "data": base64.b64encode(image).decode()}})
        began, cost = time.monotonic(), 0.0
        try:
            r = self._client.messages.create(
                model=self.ai.model, max_tokens=limit, system=system, messages=[{"role": "user", "content": content}],
                output_config={"effort": self.ai.effort, "format": {"type": "json_schema", "schema": _strict(schema)}})
            n_in = sum(int(getattr(r.usage, k, 0) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            n_out = int(getattr(r.usage, "output_tokens", 0) or 0)
            cost = token_cost_usd(n_in, n_out, *prices)
        except Exception as exc:  # noqa: BLE001 - SDK errors can quote request details: only the type is kept
            raise ModelError(f"api_{type(exc).__name__}") from None
        finally:
            if self.meter:
                self.meter.settle_ai(reserve, cost)
        if r.stop_reason in ("refusal", "max_tokens"):
            raise ModelError(f"model_{r.stop_reason}")
        try:
            data = fit(json.loads(next(b.text for b in r.content if b.type == "text")), schema)
        except (StopIteration, json.JSONDecodeError):
            raise ModelError("bad_answer") from None
        return Reply(data, n_in, n_out, cost, time.monotonic() - began)


def make_model(s: AgentSettings, ai: AISettings, meter: BudgetMeter | None = None, client=None):
    if s.provider == "ollama":
        return LocalModel(s)
    if s.provider == "anthropic":
        return ClaudeModel(ai, meter, client)
    return None
