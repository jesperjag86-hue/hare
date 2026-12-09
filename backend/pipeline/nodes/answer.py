"""Answer node: the mail and the customer's policy -> is it covered, which clauses say
so, and a draft reply to the customer.

provider (hyperparams.py, AnswerParams):
- "gemini" or "anthropic": a language model answers from the policy text only.
- "rules": no AI and no cost: the clause whose topic matches words in the question
  (RuleWords below). For tests and for a demo without an API key.

HARE never answers a customer by itself: an employee checks and edits the reply.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

from ..params import render_prompt, require_llm_settings
from . import NodeOutput

if TYPE_CHECKING:
    from hyperparams import AnswerParams

Covered = Literal["yes", "partly", "no", "unclear"]


class CoverageAnswer(BaseModel):
    question: str = Field(description="The customer's question in one short sentence")
    covered: Covered = Field(description="yes, partly (conditions or limits apply), no, or unclear")
    clauses: list[str] = Field(
        default_factory=list, description="The clauses the answer rests on, number and title, e.g. '§4.2 Water damage'")
    deductible: float | None = Field(default=None, description="The deductible that applies if covered, or null")
    reply: str = Field(description="The draft reply to the customer, in the customer's language, citing the clauses")
    issues: list[str] = Field(
        default_factory=list,
        description="Why an employee must look closer before sending: no policy found, the question is not about "
        "coverage, the policy does not say, or the facts are unclear. Empty if the answer is clear.",
    )


@dataclass(frozen=True)
class RuleWords:
    """The no-AI reader: words in the question -> the topic of the clauses that answer it."""

    topics: dict[str, tuple[str, ...]] = field(default_factory=lambda: {
        "water": ("water", "leak", "washing machine", "vand", "vaskemaskine"),
        "bicycle": ("bike", "bicycle", "cykel"),
        "storm": ("storm", "roof", "tag"),
        "travel": ("travel", "trip", "cancel", "holiday", "rejse", "aflys"),
        "accident": ("laptop", "dropped", "broke", "accident", "tabt"),
        "theft": ("burglary", "break-in", "indbrud", "stolen from my home"),
    })
    verdict: dict[str, str] = field(default_factory=lambda: {
        "yes": "Yes, this is covered", "partly": "This is partly covered", "no": "Unfortunately this is not covered"})
    signature: str = "Kind regards, Customer Service"


def clean(items: list[str]) -> list[str]:
    """Stripped, without empty entries or repeats, in order."""
    return list(dict.fromkeys(s.strip() for s in items if s and s.strip()))


def short_question(found: dict[str, Any]) -> str:
    return found.get("subject") or (found.get("body") or "")[:120] or "(no question)"


def answer_by_rules(found: dict[str, Any], words: RuleWords) -> dict[str, Any]:
    """The clause for the question's topic, from the policy register; no AI."""
    name = found.get("customer") or found.get("sender") or "customer"
    question = f"{found.get('subject') or ''}\n{found.get('body') or ''}".lower()
    policy = found.get("policy")
    holding = (f"Dear {name},\n\nThank you for your question. We will look into it and get back to you.\n\n"
               f"{words.signature}")
    base = {"question": short_question(found), "clauses": [], "deductible": None}
    if policy is None:
        return {**base, "covered": "unclear", "reply": holding,
                "issues": ["No policy found for the sender: find the customer by hand"]}
    topic = next((t for t, ws in words.topics.items() if any(w in question for w in ws)), None)
    if topic is None:
        return {**base, "covered": "unclear", "reply": holding, "issues": ["Could not tell what the question is about"]}
    clauses = [c for c in policy["clauses"] if c["topic"] == topic]
    product = policy["product"].lower()
    if not clauses:  # the policy has no cover for this at all
        return {**base, "covered": "no",
                "reply": f"Dear {name},\n\nThank you for your question. Unfortunately your {product} "
                         f"({policy['number']}) does not include cover for this.\n\n{words.signature}",
                "issues": ["Not in this policy: check whether the customer has another policy with us"]}
    main = next((c for c in clauses if c["covered"] != "no"), clauses[0])
    covered = main["covered"]
    deductible = policy["deductible"] if covered != "no" else None
    lines = [f"Dear {name},", "", f"{words.verdict[covered]} under your {product} ({policy['number']})."]
    lines += [f"{c['number']} {c['title']}: {c['text']}" for c in clauses]
    if deductible:
        lines.append(f"The deductible is {policy['currency']} {deductible:,.2f}.")
    lines += ["", words.signature]
    return {**base, "covered": covered, "clauses": [f"{c['number']} {c['title']}" for c in clauses],
            "deductible": deductible, "reply": "\n".join(lines),
            "issues": ["Conditions apply: check them with the customer"] if covered == "partly" else []}


def answer_question(found: dict[str, Any], params: AnswerParams, rt) -> NodeOutput:
    tokens_in = tokens_out = 0
    if params.provider == "rules":
        out = answer_by_rules(found, RuleWords())
    else:
        require_llm_settings(params, ("{mail}", "{policy}"))
        res = rt.call_llm(
            provider=params.provider,
            model=params.model,
            system=params.system_prompt,
            prompt=render_prompt(params.prompt, mail=found["mail"], policy=found["policy_text"]),
            schema=CoverageAnswer,
        )
        out = res.output.model_dump()
        out["question"] = out["question"].strip() or short_question(found)
        tokens_in, tokens_out = res.input_tokens, res.output_tokens
    out["clauses"], out["issues"] = clean(out["clauses"]), clean(out["issues"])
    # Passed on for the check step: which policy, and its clauses.
    out.update(policy_number=found.get("policy_number"), policy_clauses=found.get("policy_clauses") or [])
    return NodeOutput(result=out, input_tokens=tokens_in, output_tokens=tokens_out)
