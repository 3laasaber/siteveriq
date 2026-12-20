import pytest

from siteveriq.budget import BudgetError, BudgetLimits, BudgetMeter, token_cost_usd


def test_limits_validated_against_caps(settings):
    BudgetLimits.validated(10, 60, 0.5, settings)
    with pytest.raises(BudgetError):
        BudgetLimits.validated(0, 60, 0, settings)
    with pytest.raises(BudgetError):
        BudgetLimits.validated(settings.max_steps_cap + 1, 60, 0, settings)
    with pytest.raises(BudgetError):
        BudgetLimits.validated(10, settings.max_seconds_cap + 1, 0, settings)
    with pytest.raises(BudgetError):
        BudgetLimits.validated(10, 60, settings.max_ai_cost_cap_usd + 0.01, settings)


def test_step_and_time_exhaustion():
    now = [0.0]
    m = BudgetMeter(BudgetLimits(2, 30, 0), clock=lambda: now[0])
    m.start()
    assert m.exhausted_reason() is None
    m.record_step()
    m.record_step()
    assert m.exhausted_reason() == "max_steps"
    m2 = BudgetMeter(BudgetLimits(5, 30, 0), clock=lambda: now[0])
    m2.start()
    now[0] = 30.0
    assert m2.exhausted_reason() == "max_seconds"


def test_ai_reservation_never_exceeds_budget():
    m = BudgetMeter(BudgetLimits(5, 30, 0.10))
    assert m.try_reserve_ai(0.06)
    assert not m.try_reserve_ai(0.05)  # would exceed while first is outstanding
    m.settle_ai(0.06, 0.01)
    assert m.ai_spent_usd == pytest.approx(0.01)
    assert m.try_reserve_ai(0.09)
    assert not m.try_reserve_ai(0.001)
    m.release_ai(0.09)
    assert m.ai_reserved_usd == 0


def test_zero_budget_refuses_any_call():
    m = BudgetMeter(BudgetLimits(5, 30, 0.0))
    assert not m.try_reserve_ai(0.000001)


def test_token_cost():
    assert token_cost_usd(1_000_000, 0, 4.0, 20.0) == pytest.approx(4.0)
    assert token_cost_usd(1000, 500, 4.0, 20.0) == pytest.approx(0.014)
