"""Cuts a paragraph into sentences. On its own, because the helper program that opens reports needs little else."""

import re

SENTENCE_END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”’)]))\s+(?=[A-Z“\"(•])")
ABBREVIATION = re.compile(
    r"\b(?:U\.S|U\.K|E\.U|Inc|Corp|Co|Ltd|Pte|No|Nos|vs|v|al|Mr|Ms|Mrs|Dr|Jr|St|e\.g|i\.e|[A-Z]|Items?\s\d+[A-Z]?)\.$"
)


def sentences(paragraph: str) -> list[str]:
    out: list[str] = []
    for part in SENTENCE_END.split(paragraph):
        if out and ABBREVIATION.search(out[-1]):
            out[-1] += " " + part
        else:
            out.append(part)
    return [s for s in out if s.strip()]
