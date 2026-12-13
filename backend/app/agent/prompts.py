from __future__ import annotations

from typing import Protocol

SYSTEM_PROMPT = (
    "You answer technical support questions using only the numbered passages given to "
    "you. Cite the passage numbers you used, like [1]. If the passages do not contain "
    "the answer, say that the evidence is insufficient and ask for the missing detail. "
    "Never use knowledge from outside the passages."
)


class Passage(Protocol):
    title: str
    heading: str
    source: str
    text: str


def user_prompt(question: str, passages: list[Passage]) -> str:
    blocks = [
        f"[{number}] {passage.title} / {passage.heading or 'body'} ({passage.source})\n{passage.text}"
        for number, passage in enumerate(passages, start=1)
    ]
    return "Passages:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"
