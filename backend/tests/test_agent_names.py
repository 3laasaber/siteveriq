"""The agent is put together from several classes. Two of them with the same name for different things would break each other without a word."""

import ast
import inspect
import re
import textwrap

from siteveriq.agent.runner import AgentRun


def test_no_part_of_the_agent_hides_a_name_of_another():
    parts = [c for c in AgentRun.__mro__ if c is not object]
    methods: dict[str, list[str]] = {}
    for c in parts:
        for n, v in vars(c).items():
            if inspect.isfunction(v) and f"super().{n}(" in inspect.getsource(v):  # it goes on to the other one on purpose
                continue
            if callable(v) or isinstance(v, property | staticmethod | classmethod):
                methods.setdefault(n, []).append(c.__name__)
    own = [c.__name__ for c in parts if c.__name__ not in ("AgentRun", "RunContext")]
    twice = {n: cs for n, cs in methods.items() if not n.startswith("__") and sum(c in own for c in cs) + ("AgentRun" in cs) > 1}
    assert not twice, twice
    stored = {t.attr for c in parts for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(c)))) if isinstance(node, ast.Assign | ast.AnnAssign)
              for target in (node.targets if isinstance(node, ast.Assign) else [node.target]) for t in ast.walk(target)
              if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" and re.match(r"[a-z_]", t.attr)}
    assert not stored & set(methods), stored & set(methods)
