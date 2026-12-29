import threading

import pytest

from siteveriq.agent.thinker import Thinker


def test_the_question_that_decides_the_next_step_is_asked_before_opinions():
    t, begin, order = Thinker(), threading.Event(), []
    running = threading.Event()
    first = t.submit("judge", lambda: running.set() or begin.wait(5))
    assert running.wait(5)
    jobs = [t.submit(about, lambda about=about: order.append(about) or about) for about in ("judge", "next", "page", "step", "judge")]
    jobs[-1].cancel()
    begin.set()
    assert [j.result(5) for j in jobs[:4]] == ["judge", "next", "page", "step"] and first.result(5)
    assert order == ["step", "page", "next", "judge"]
    bad = t.submit("step", lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        bad.result(5)
    t.shutdown()


def test_shutting_down_drops_what_has_not_begun():
    t, begin = Thinker(), threading.Event()
    running = threading.Event()
    now, later = t.submit("step", lambda: running.set() or begin.wait(5)), t.submit("step", lambda: 2)
    assert running.wait(5)
    t.shutdown()
    begin.set()
    assert now.result(5) and later.cancelled()
