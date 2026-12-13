from __future__ import annotations

from typing import Protocol

from app.core.copy import t


class Passage(Protocol):
    title: str
    heading: str
    source: str
    text: str


def system_prompt(*, allow_inference: bool = False) -> str:
    return t("prompts.systemInfer" if allow_inference else "prompts.system")


def user_prompt(question: str, passages: list[Passage]) -> str:
    blocks = [
        f"[{number}] {passage.title} / {passage.heading or '正文'}（{passage.source}）\n{passage.text}"
        for number, passage in enumerate(passages, start=1)
    ]
    body = "\n\n".join(blocks)
    return f"{t('prompts.userPrefix')}\n\n{body}\n\n{t('prompts.userQuestion')}：{question}"