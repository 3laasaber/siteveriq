"""The model that leads a scan: one on this computer (free), one in the cloud (metered), or both.

One call = one JSON answer that fits a given schema. There is no silent stand-in: when the model cannot answer, the
caller gets ModelError and the scan says so. Which model answered is counted for every call.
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
from ..config import AgentSettings, AISettings, KeyFileError, openai_key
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
    by: str = ""  # the model that answered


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


def _kind(image: bytes) -> str:
    return "image/png" if image.startswith(b"\x89PNG") else "image/jpeg"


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
        return Reply(data, int(out.get("prompt_eval_count") or 0), int(out.get("eval_count") or 0), 0.0, time.monotonic() - began, self.name)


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
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": _kind(image),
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
        return Reply(data, n_in, n_out, cost, time.monotonic() - began, self.name)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key goes to the configured address and nowhere else."""
    def redirect_request(self, *_, **__):
        return None


class CompatibleModel:
    """OpenAI's chat completions, spoken by OpenAI and by most programs that run a model on one's own computer."""
    provider = "openai"

    def __init__(self, s: AgentSettings, meter: BudgetMeter | None = None):
        self.s, self.o, self.meter, self.name, self.local, self.stopped = s, s.openai, meter, s.openai.model, s.openai.local, False
        self.open = urllib.request.build_opener(NoRedirect).open

    def stop(self) -> None:
        self.stopped = True

    def headers(self) -> dict:
        key = openai_key()
        return {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}

    def problem(self) -> str | None:
        if not self.name:
            return "no_model"
        try:
            head = self.headers()
        except KeyFileError:
            return "no_key"
        if not self.local:  # not contacted here: a call is made only for a scan or for a test that somebody asked for
            if "Authorization" not in head:
                return "no_key"
            if not self.o.url.startswith("https://"):
                return "not_encrypted"
            return "no_price" if self.o.price_in_per_mtok is None or self.o.price_out_per_mtok is None else None
        try:
            with self.open(urllib.request.Request(self.o.url + "/models", headers=head), timeout=3) as r:
                names = {m.get("id") for m in json.load(r).get("data") or []}
        except (OSError, ValueError, AttributeError):
            return "not_running"
        return None if self.name in names else "model_missing"

    def ask(self, system: str, text: str, schema: dict, image: bytes | None = None, max_tokens: int = 500) -> Reply:
        content: list[dict] = [{"type": "text", "text": text}]
        if image:
            content.append({"type": "image_url", "image_url": {"url": f"data:{_kind(image)};base64," + base64.b64encode(image).decode()}})
        limit = max_tokens if self.local else max(max_tokens, 2048)  # a cloud model may think first, and that counts as output
        body = {"model": self.name, "stream": True, "stream_options": {"include_usage": True},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": content if image else text}],
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": _strict(_numbered(schema))}},
                **({"max_tokens": limit, "temperature": 0, "seed": 7} if self.local else {"max_completion_tokens": limit})}
        try:
            req = urllib.request.Request(self.o.url + "/chat/completions", data=json.dumps(body).encode(), headers=self.headers())
        except KeyFileError:
            raise ModelError("no_key") from None
        prices = (self.o.price_in_per_mtok or 0.0, self.o.price_out_per_mtok or 0.0)
        guess = len((system + text).encode()) // 2 + (1700 if image else 0) + 400
        reserve = token_cost_usd(guess, limit, *prices)
        if self.meter and reserve and not self.meter.try_reserve_ai(reserve):
            raise BudgetSpent("ai_budget_spent")
        self.stopped = False
        began, parts, why, used, cost = time.monotonic(), [], None, None, reserve  # without numbers from the service, the worst case is charged
        try:
            with self.open(req, timeout=self.s.timeout_s) as r:
                for line in r:
                    if self.stopped or time.monotonic() - began > self.s.timeout_s:
                        raise ModelError("model_timeout")
                    if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                        continue
                    piece = json.loads(line[5:])
                    if piece.get("error"):
                        raise ModelError("model_error")
                    used = piece.get("usage") or used
                    for c in piece.get("choices") or []:
                        parts.append((c.get("delta") or {}).get("content") or "")
                        why = c.get("finish_reason") or why
            n_in, n_out = (int(used.get(k) or 0) for k in ("prompt_tokens", "completion_tokens")) if used else (guess, limit)
            cost = token_cost_usd(n_in, n_out, *prices)
        except urllib.error.HTTPError as exc:
            cost = 0.0  # refused before any work
            raise ModelError(f"model_http_{exc.code}") from None
        except (OSError, ValueError) as exc:
            raise ModelError("model_timeout" if "timed out" in str(exc) else "not_running") from None
        finally:
            if self.meter and reserve:
                self.meter.settle_ai(reserve, cost)
        if why in ("length", "content_filter"):
            raise ModelError("model_max_tokens" if why == "length" else "model_refusal")
        try:
            data = fit(_plain(json.loads("".join(parts))), schema)
        except json.JSONDecodeError:
            raise ModelError("bad_answer") from None
        return Reply(data, n_in, n_out, cost, time.monotonic() - began, self.name)


class NoModel:
    """A scan without AI, chosen as such. What is found comes from the browser, the rules and the calculations."""
    provider, local, name = "none", True, "without AI"

    def problem(self) -> None:
        return None

    def ask(self, system: str, text: str, schema: dict, image: bytes | None = None, max_tokens: int = 500) -> Reply:
        """Nothing: no missions, no choices, no opinions."""
        def empty(s: dict):
            if s["type"] == "object":
                return {k: empty(v) for k, v in s["properties"].items()}
            return [] if s["type"] == "array" else 0 if s["type"] == "integer" else next((w for w in ("not_sure", "stuck", "nothing_to_check") if w in s.get("enum", ())), s.get("enum", [""])[0])
        return Reply(empty(schema), 0, 0, 0.0, 0.0)


class Hybrid:
    """Two models: the decisions that need judgement go to the one in the cloud, the many small questions stay on this computer.

    Which question goes where is fixed here and shown with the scan. When one of the two fails, the other does not take over."""
    provider, local = "hybrid", False

    def __init__(self, near, far):
        self.near, self.far, self.name = near, far, f"{near.name} + {far.name}"

    def stop(self) -> None:
        for m in (self.near, self.far):
            if hasattr(m, "stop"):
                m.stop()

    def problem(self) -> str | None:
        return self.near.problem() or self.far.problem()

    def for_(self, schema: dict):
        from . import brain, cases
        return self.far if any(schema is s for s in (cases.CASES, cases.ONE, cases.MEND, cases.VERDICT, brain.UNDERSTAND, brain.STEP, brain.REVIEW, brain.ACCESS)) else self.near

    def ask(self, system: str, text: str, schema: dict, image: bytes | None = None, max_tokens: int = 500) -> Reply:
        return self.for_(schema).ask(system, text, schema, image, max_tokens)


def _red_square() -> bytes:
    """A picture whose content is known, made without an image library."""
    import struct
    import zlib
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))  # noqa: E731
    n = 96
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress((b"\0" + b"\xdc\x14\x14" * n) * n)) + chunk(b"IEND", b"")


def try_out(model) -> dict:
    """Real calls: does it answer, in the demanded form, and can it see a picture? What was not seen to work is not reported as working."""
    out = {"model": model.name, "provider": model.provider, "local": model.local, "answers": False, "reads_pictures": False, "reason": model.problem(),
           "seconds": None, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}
    if out["reason"]:
        return out
    word = {"type": "object", "properties": {"count": {"type": "integer"}, "colour": {"type": "string", "enum": ["blue", "green", "red", "none"]}}}
    for key, text, image in (("answers", "count: how many words are in \"one two three\"? colour: none.", None),
                             ("reads_pictures", "colour: the colour of the picture. count: 1.", _red_square())):
        try:
            r = model.ask("Answer in JSON.", text, word, image, 60)
        except ModelError as exc:
            out["reason"] = str(exc)
            if key == "answers":
                break
            continue
        out[key] = key == "answers" or r.data["colour"] == "red"
        out["seconds"] = round((out["seconds"] or 0) + r.seconds, 1)
        out["tokens_in"], out["tokens_out"], out["cost_usd"] = out["tokens_in"] + r.input_tokens, out["tokens_out"] + r.output_tokens, round(out["cost_usd"] + r.cost_usd, 6)
    return out


MODES = ("local", "cloud", "hybrid", "none")


def _single(provider: str, s: AgentSettings, ai: AISettings, meter: BudgetMeter | None, client):
    if provider == "ollama":
        return LocalModel(s)
    if provider == "openai":
        return CompatibleModel(s, meter)
    return ClaudeModel(ai, meter, client) if provider == "anthropic" else None


def make_model(s: AgentSettings, ai: AISettings, meter: BudgetMeter | None = None, client=None, mode: str | None = None):
    """The model of a scan, or None when the server has none of that kind. Without `mode`: the operator's first choice."""
    if mode == "none":
        return NoModel()
    have = [m for p in (s.provider, s.second) if (m := _single(p, s, ai, meter, client))]
    if mode is None:
        return have[0] if have else None
    near, far = next((m for m in have if m.local), None), next((m for m in have if not m.local), None)
    if mode == "hybrid":
        return Hybrid(near, far) if near and far else None
    return near if mode == "local" else far
