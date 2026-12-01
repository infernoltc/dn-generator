import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def text(t):
    return NS(type="text", text=t)


def tool(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


class FakeClient:
    """Отдаёт заранее заготовленные ответы (или повторяет последний) и запоминает запросы."""

    def __init__(self, script=None, default="OK"):
        self.script = list(script or [])
        self.default = default
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))
        self.messages = NS(create=self._create_plain)  # обычные (не beta) запросы: импорт данных
        self.plain_reply = "{}"

    def _create_plain(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return NS(content=[text(self.plain_reply)], stop_reason="end_turn")

    def _create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        if self.script:
            step = self.script.pop(0)
            content = step(kwargs) if callable(step) else step
        else:
            content = [text(self.default)]
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
        return NS(content=content, stop_reason=stop)
