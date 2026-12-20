"""Language-model back ends for the assistant: a local Ollama server (free, nothing leaves the machine) or Claude.

``SITEVERIQ_ASSISTANT_PROVIDER`` picks one: ``none`` (default, built-in answers only), ``ollama`` or ``anthropic``.
Both stream text. Claude costs money, so every answer is metered against a daily cap
(``SITEVERIQ_ASSISTANT_DAILY_USD``) that is stored in the database and survives restarts.
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass

from .budget import token_cost_usd
from .config import AISettings
from .planner import make_client

PROVIDERS = ("none", "ollama", "anthropic")
STATUS_TTL_S = 10.0


class Unavailable(Exception):
    """The model cannot answer now. The message is safe to show and never holds key material."""


@dataclass(frozen=True)
class AssistantSettings:
    provider: str = "none"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "gemma3:4b"
    max_tokens: int = 600
    context_tokens: int = 4096
    threads: int = 0  # 0: Ollama decides
    keep_alive: str = "10m"
    daily_usd: float = 0.25
    wait_s: float = 90.0

    @classmethod
    def from_env(cls) -> "AssistantSettings":
        e = os.environ.get
        return cls(
            provider=e("SITEVERIQ_ASSISTANT_PROVIDER", "none").strip().lower() or "none",
            ollama_url=e("SITEVERIQ_OLLAMA_URL", cls.ollama_url).strip().rstrip("/"),
            ollama_model=e("SITEVERIQ_OLLAMA_MODEL", cls.ollama_model).strip(),
            max_tokens=int(e("SITEVERIQ_ASSISTANT_MAX_TOKENS", "600")),
            context_tokens=int(e("SITEVERIQ_OLLAMA_CONTEXT", "4096")),
            threads=int(e("SITEVERIQ_OLLAMA_THREADS", "0")),
            keep_alive=e("SITEVERIQ_OLLAMA_KEEP_ALIVE", cls.keep_alive).strip(),
            daily_usd=float(e("SITEVERIQ_ASSISTANT_DAILY_USD", "0.25")),
        )


class Ollama:
    """One answer at a time: a second one on the same CPU would make both slower."""

    local, name = True, "ollama"

    def __init__(self, s: AssistantSettings):
        self.s, self.model = s, s.ollama_model
        self._one = threading.Lock()
        self._status: tuple[float, str | None] = (0.0, None)
        self._warm_after = 0.0

    def using(self, model: str) -> "Ollama":
        """The same server with another model. The lock stays shared: one answer at a time for all of them."""
        other = copy.copy(self)
        other.model, other._status, other._warm_after = model, (0.0, None), 0.0
        return other

    def _get(self, path: str) -> list[dict]:
        with urllib.request.urlopen(self.s.ollama_url + path, timeout=3) as r:
            return json.load(r).get("models") or []

    def installed(self) -> list[dict]:
        """The models on this computer. Empty when the server does not answer."""
        try:
            return [{"name": m["name"], "bytes": int(m.get("size") or 0),
                     "parameters": (m.get("details") or {}).get("parameter_size"),
                     "compression": (m.get("details") or {}).get("quantization_level")}
                    for m in self._get("/api/tags") if m.get("name")]
        except (OSError, ValueError):
            return []

    def warm(self) -> None:
        """Load the model in the background when someone opens the assistant, so the first answer waits less."""
        if self._one.locked() or time.monotonic() < self._warm_after or (self.processor() or {}).get("model") == self.model:
            return
        self._warm_after = time.monotonic() + 60

        def load() -> None:
            # The same context size as the questions: another size would make Ollama load the model again.
            body = json.dumps({"model": self.model, "keep_alive": self.s.keep_alive,
                               "options": {"num_ctx": self.s.context_tokens}}).encode()
            try:
                urllib.request.urlopen(urllib.request.Request(
                    self.s.ollama_url + "/api/generate", data=body,
                    headers={"Content-Type": "application/json"}), timeout=240).close()
            except OSError:
                pass  # the question itself reports the problem

        threading.Thread(target=load, daemon=True, name="assistant-warm").start()

    def processor(self) -> dict | None:
        """Where the loaded model runs, as Ollama reports it. None while no model is loaded."""
        try:
            loaded = self._get("/api/ps")
        except (OSError, ValueError):
            return None
        if not loaded or not loaded[0].get("size"):
            return None
        share = round(100 * min(1, (loaded[0].get("size_vram") or 0) / loaded[0]["size"]))
        return {"model": loaded[0].get("name"), "gpu_percent": share}

    def problem(self) -> str | None:
        at, known = self._status
        if at and time.monotonic() - at < STATUS_TTL_S:
            return known
        try:
            names = {m.get("name") for m in self._get("/api/tags")}
            wanted = self.model if ":" in self.model else self.model + ":latest"
            found = None if wanted in names else "model_missing"
        except (OSError, ValueError):
            found = "not_running"
        self._status = (time.monotonic(), found)
        return found

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        if not self._one.acquire(timeout=self.s.wait_s):
            raise Unavailable("busy")
        try:
            options = {"num_ctx": self.s.context_tokens, "num_predict": self.s.max_tokens, "temperature": 0.2}
            if self.s.threads:
                options["num_thread"] = self.s.threads
            body = json.dumps({"model": self.model, "stream": True, "keep_alive": self.s.keep_alive,
                               "options": options,
                               "messages": [{"role": "system", "content": system}, *messages]}).encode()
            req = urllib.request.Request(self.s.ollama_url + "/api/chat", data=body,
                                         headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    for line in r:
                        part = json.loads(line)
                        if part.get("error"):
                            raise Unavailable("model_error")
                        if text := (part.get("message") or {}).get("content"):
                            yield text
                        if part.get("done"):
                            return
            except (OSError, ValueError) as exc:
                self._status = (0.0, None)
                raise Unavailable("not_running") from exc
        finally:
            self._one.release()


class Claude:
    local, name = False, "anthropic"

    def __init__(self, s: AssistantSettings, ai: AISettings, db, client_factory=None):
        self.s, self.ai, self.db, self.model = s, ai, db, ai.model
        self.client_factory = client_factory or (lambda: make_client(timeout=60.0, max_retries=1))
        self._lock = threading.Lock()
        db.conn().execute("CREATE TABLE IF NOT EXISTS assistant_spend (day TEXT PRIMARY KEY, usd REAL NOT NULL)")

    def spent_today(self) -> float:
        row = self.db.conn().execute("SELECT usd FROM assistant_spend WHERE day=?", (_today(),)).fetchone()
        return float(row[0]) if row else 0.0

    def _add(self, usd: float) -> None:
        self.db.conn().execute("INSERT INTO assistant_spend (day, usd) VALUES (?,?) "
                               "ON CONFLICT(day) DO UPDATE SET usd = MAX(0, usd + excluded.usd)", (_today(), usd))

    def problem(self) -> str | None:
        if not self.ai.api_key_present:
            return "no_key"
        if self.ai.price_in_per_mtok is None or self.ai.price_out_per_mtok is None:
            return "no_price"
        return "daily_cap" if self.spent_today() >= self.s.daily_usd else None

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        if problem := self.problem():
            raise Unavailable(problem)
        prices = (self.ai.price_in_per_mtok, self.ai.price_out_per_mtok)
        size = len(system.encode()) + sum(len(m["content"].encode()) for m in messages)
        reserve = token_cost_usd(size // 2 + 200, self.s.max_tokens, *prices)  # worst case, settled below
        with self._lock:
            if self.spent_today() + reserve > self.s.daily_usd:
                raise Unavailable("daily_cap")
            self._add(reserve)
        cost = reserve  # unknown usage (a broken stream) stays charged in full
        try:
            with self.client_factory().messages.stream(
                model=self.ai.model, max_tokens=self.s.max_tokens, system=system, messages=messages,
                output_config={"effort": self.ai.effort},
            ) as st:
                yield from st.text_stream
                usage = st.get_final_message().usage
                cost = token_cost_usd(usage.input_tokens, usage.output_tokens, *prices)
        except Unavailable:
            raise
        except Exception as exc:  # SDK errors can quote request details: only the type is kept
            raise Unavailable(f"api_{type(exc).__name__}") from None
        finally:
            self._add(cost - reserve)


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def make_provider(s: AssistantSettings, ai: AISettings, db):
    if s.provider == "ollama":
        return Ollama(s)
    if s.provider == "anthropic":
        return Claude(s, ai, db)
    return None


class Choices:
    """What an organization can pick in Settings: a model installed here, Claude when the server has a key, or no model.

    A choice is stored as ``ollama:NAME``, ``anthropic`` or ``none``; nothing stored means the server's default.
    """

    def __init__(self, s: AssistantSettings, ai: AISettings, db):
        self.ollama = Ollama(s) if s.provider == "ollama" or os.environ.get("SITEVERIQ_OLLAMA_URL") else None
        self.claude = Claude(s, ai, db) if ai.api_key_present else None
        self._models: dict[str, Ollama] = {}

    def options(self) -> list[dict]:
        out = [{"id": f"ollama:{m['name']}", "provider": "ollama", **m} for m in self.ollama.installed()] if self.ollama else []
        if self.claude:
            out.append({"id": "anthropic", "provider": "anthropic", "name": self.claude.model})
        return [*out, {"id": "none", "provider": "none", "name": None}]

    def provider(self, choice: str | None, default):
        if not choice:
            return default
        if choice == "anthropic" and self.claude:
            return self.claude
        if choice.startswith("ollama:") and self.ollama:
            name = choice.removeprefix("ollama:")
            return self._models.setdefault(name, self.ollama.using(name))
        return None
