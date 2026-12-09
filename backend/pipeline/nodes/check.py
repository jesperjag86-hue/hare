"""Check node: does the answer rest on the customer's own policy? No LLM: rules on what
the answer step wrote.

    policy    a policy was found for the sender
    clauses   every clause the answer cites is a clause of that policy
    cited     an answer of "yes" or "partly" (CheckParams.cite_for) cites at least one clause
    reply     there is a draft reply

complete is True (all right) or False (a warning says what to check).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from . import NodeOutput

if TYPE_CHECKING:
    from hyperparams import CheckParams


def clause_number(label: str) -> str | None:
    """'§4.2 Water damage' -> '§4.2'; None when it names no clause number."""
    found = re.search(r"§\s*(\d+(?:\.\d+)*)", label or "")
    return f"§{found.group(1)}" if found else None


def check_answer(answer: dict[str, Any], params: CheckParams, rt=None) -> NodeOutput:
    warnings = []
    number = answer.get("policy_number")
    if not number:
        warnings.append("check: no policy was found for the sender: find the customer by hand")
    known = {clause_number(c) for c in answer.get("policy_clauses") or []}
    for cited in answer.get("clauses") or []:
        if clause_number(cited) not in known:
            warnings.append(f"check: {cited} is not a clause of {'policy ' + number if number else 'any policy found'}")
    covered = answer.get("covered")
    if covered in params.cite_for and not answer.get("clauses"):
        warnings.append(f"check: the answer says '{covered}' but cites no clause")
    if not (answer.get("reply") or "").strip():
        warnings.append("check: the draft reply is empty")
    return NodeOutput(result={"complete": not warnings, "warnings": warnings})
