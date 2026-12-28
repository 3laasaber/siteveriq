"""Hard run budgets: steps, wall-clock time and metered AI spend.

AI spend uses reserve-then-settle: before each model call the worst-case cost
(estimated input tokens + max output tokens) is reserved. If the reservation
does not fit in the remaining budget the call is not made. After the call the
reservation is replaced by the actual metered cost from the provider's usage.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from .config import Settings


class BudgetError(ValueError):
    pass


@dataclass(frozen=True)
class BudgetLimits:
    max_steps: int
    max_seconds: int
    max_ai_cost_usd: float

    @classmethod
    def validated(
        cls, max_steps: int, max_seconds: int, max_ai_cost_usd: float, settings: Settings
    ) -> "BudgetLimits":
        if not 1 <= max_steps <= settings.max_steps_cap:
            raise BudgetError(f"max_steps must be between 1 and {settings.max_steps_cap}.")
        if not 10 <= max_seconds <= settings.max_seconds_cap:
            raise BudgetError(f"max_seconds must be between 10 and {settings.max_seconds_cap}.")
        if not 0 <= max_ai_cost_usd <= settings.max_ai_cost_cap_usd:
            raise BudgetError(
                f"max_ai_cost_usd must be between 0 and {settings.max_ai_cost_cap_usd}."
            )
        return cls(max_steps, max_seconds, round(float(max_ai_cost_usd), 6))

    @classmethod
    def for_agent(cls, max_steps: int, max_seconds: int, max_ai_cost_usd: float, settings: Settings) -> "BudgetLimits":
        """An autonomous scan thinks between steps, so it has caps of its own, set by the operator."""
        a = settings.agent
        if not 1 <= max_steps <= a.max_steps or not 60 <= max_seconds <= a.max_seconds:
            raise BudgetError(f"An autonomous scan takes 1-{a.max_steps} steps and 60-{a.max_seconds} seconds.")
        if not 0 <= max_ai_cost_usd <= settings.max_ai_cost_cap_usd:
            raise BudgetError(f"max_ai_cost_usd must be between 0 and {settings.max_ai_cost_cap_usd}.")
        return cls(max_steps, max_seconds, round(float(max_ai_cost_usd), 6))


def token_cost_usd(input_tokens: int, output_tokens: int, price_in: float, price_out: float) -> float:
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


@dataclass
class BudgetMeter:
    limits: BudgetLimits
    clock: callable = time.monotonic
    started_at: float = field(default=0.0)
    steps: int = 0
    ai_spent_usd: float = 0.0
    ai_reserved_usd: float = 0.0
    held_s: float = 0.0  # time paused or controlled by a person: it does not use up the scan's time
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def start(self) -> None:
        self.started_at = self.clock()

    @property
    def elapsed(self) -> float:
        return self.clock() - self.started_at - self.held_s

    @property
    def remaining_seconds(self) -> float:
        return max(0.0, self.limits.max_seconds - self.elapsed)

    def exhausted_reason(self) -> str | None:
        if self.steps >= self.limits.max_steps:
            return "max_steps"
        if self.elapsed >= self.limits.max_seconds:
            return "max_seconds"
        return None

    def record_step(self) -> None:
        with self._lock:
            self.steps += 1

    def try_reserve_ai(self, amount_usd: float) -> bool:
        with self._lock:
            if amount_usd < 0:
                raise BudgetError("negative reservation")
            if self.ai_spent_usd + self.ai_reserved_usd + amount_usd > self.limits.max_ai_cost_usd + 1e-12:
                return False
            self.ai_reserved_usd += amount_usd
            return True

    def settle_ai(self, reserved_usd: float, actual_usd: float) -> None:
        with self._lock:
            self.ai_reserved_usd = max(0.0, self.ai_reserved_usd - reserved_usd)
            self.ai_spent_usd += actual_usd

    def release_ai(self, reserved_usd: float) -> None:
        self.settle_ai(reserved_usd, 0.0)
