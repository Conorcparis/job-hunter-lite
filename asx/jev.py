"""Jev question builders (typed System One questions, sent through asx.call.jev_call via OpenRouter).
noul: P(yes). choice: one option + probabilities + confidence; always carries an exit option so odd input becomes
"unclear" instead of a wrong class. score: 2-10 ordered levels, lowest first; Jev answers 0-indexed.
No arithmetic, counting or date maths inside a question: compute it in code and put the result in the state."""
from typing import Any

EXIT_OPTIONS = ("unclear", "other")


def noul(instructions: str, true: str = "The statement holds.", false: str = "The statement does not hold.") -> dict:
    return {"type": "noul", "instructions": instructions, "criteria": {"true": true, "false": false}}


def choice(instructions: str, options: dict[str, str]) -> dict:
    opts = dict(options)
    if not any(e in opts for e in EXIT_OPTIONS):
        opts["unclear"] = "The state does not allow a reliable choice."
    return {"type": "choice", "instructions": instructions, "criteria": opts}


def score(instructions: str, levels: list[str]) -> dict:
    if not 2 <= len(levels) <= 10:
        raise ValueError("score needs 2-10 ordered levels")
    return {"type": "score", "instructions": instructions, "criteria": list(levels)}


def noul_confidence(p: float) -> float:
    """0 at p=0.5 (coin flip), 1 at p=0 or p=1. Noul answers carry no confidence of their own."""
    return abs(2.0 * p - 1.0)


def confident(answer: dict[str, Any], min_confidence: float = 0.4) -> bool:
    """For full answers (jev_call(..., full=True)): low confidence means 'unknown', never a low score."""
    return answer.get("confidence", 0.0) >= min_confidence
