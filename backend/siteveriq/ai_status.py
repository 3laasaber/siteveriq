"""AI provider readiness: configuration status and a free connection check.

The key is read from ``ANTHROPIC_API_KEY`` or a secret file named by ``ANTHROPIC_API_KEY_FILE`` (never from a
request, never stored by SiteVeriq, never returned). The connection check calls the Models API
(``client.models.retrieve``), which bills no tokens: it proves that the key is accepted and that it can use the
configured model, without spending anything.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, FastAPI, HTTPException

from .config import EFFORTS, KeyFileError, Settings
from .planner import make_client

CHECK_COOLDOWN_S = 30.0


def check_connection(ai, client_factory: Callable[[], object]) -> dict:
    """Ask the Models API about the configured model. Never raises; never includes key material."""
    import anthropic

    if ai.provider != "anthropic":
        return {"ok": False, "reason": "not_configured", "message": "The AI provider is not enabled."}
    if not ai.api_key_present:
        return {"ok": False, "reason": "not_configured", "message": ai.key_problem or "No API key is configured."}
    try:
        client = client_factory()
        m = client.models.retrieve(ai.model)
    except KeyFileError as exc:
        return {"ok": False, "reason": "not_configured", "message": str(exc)}
    except anthropic.AuthenticationError:
        return {"ok": False, "reason": "key_rejected", "message": "The API key was rejected (401)."}
    except anthropic.PermissionDeniedError:
        return {"ok": False, "reason": "no_permission", "message": "The API key may not use this resource (403)."}
    except anthropic.NotFoundError:
        return {"ok": False, "reason": "model_unavailable",
                "message": f"The model {ai.model} is not available to this key (404)."}
    except anthropic.RateLimitError:
        return {"ok": False, "reason": "rate_limited", "message": "Rate limited (429). Try again later."}
    except anthropic.APIStatusError as exc:
        return {"ok": False, "reason": "api_error", "message": f"The API answered {exc.status_code}."}
    except anthropic.APIConnectionError:
        return {"ok": False, "reason": "network", "message": "Could not reach the API (network or timeout)."}
    return {"ok": True, "reason": "ok", "message": "The key is accepted and the model is available.",
            "model": m.id, "display_name": getattr(m, "display_name", None),
            "max_input_tokens": getattr(m, "max_input_tokens", None)}


@dataclass
class AIDeps:
    settings: Settings
    admin: Callable
    owner: Callable
    billing: object


def register_ai_routes(app: FastAPI, d: AIDeps) -> None:
    ai = d.settings.ai
    state = {"last": None, "at": 0.0}
    lock = threading.Lock()
    app.state.ai_client_factory = lambda: make_client(timeout=15.0, max_retries=0)

    def status_view(p) -> dict:
        e = d.billing.entitlement(p.org_id)
        return {
            "provider": ai.provider, "model": ai.model, "effort": ai.effort, "efforts": list(EFFORTS),
            "configured": ai.configured, "missing": ai.missing, "key_source": ai.key_source,
            "price_in_per_mtok": ai.price_in_per_mtok, "price_out_per_mtok": ai.price_out_per_mtok,
            "max_output_tokens": ai.max_output_tokens, "max_ai_cost_per_run_usd": d.settings.max_ai_cost_cap_usd,
            "plan_ai_budget_usd": e["ai_budget_usd"], "plan_ai_left_usd": e["ai_left_usd"],
            "last_check": state["last"] and state["last"] | {"at": state["at"]},
        }

    @app.get("/api/ai/status")
    def ai_status(p=Depends(d.admin)):
        return status_view(p)

    @app.post("/api/ai/check")
    def ai_check(p=Depends(d.owner)):
        with lock:
            if time.time() - state["at"] < CHECK_COOLDOWN_S:
                raise HTTPException(429, f"Checked less than {CHECK_COOLDOWN_S:g} s ago.")
            state["at"] = time.time()
        state["last"] = check_connection(ai, app.state.ai_client_factory)
        return status_view(p)
