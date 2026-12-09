"""Hyperparameters: one frozen class per node; the defaults are the values used.

The answer: Gemini (GEMINI_API_KEY in .env), like the hiro and hippo projects. With a
key from a Google project without billing this runs on Gemini's free tier. Free-tier
prompts and responses may be used by Google to improve its products and read by human
reviewers; Google says not to send confidential or personal data there, and to use the
paid tier for services offered to users in the EEA, Switzerland or the UK. Use a paid
key for real customer mail. provider="rules" answers without AI (tests, demos).
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ParseParams:
    max_body_chars: int = 8000  # longer mails are cut: a question is a few lines


@dataclass(frozen=True)
class PolicyParams:
    register: str = "demo"  # where the customer's policy is looked up: "demo" (dummy_data/register.py)


@dataclass(frozen=True)
class AnswerParams:
    provider: str = "gemini"  # "gemini", "anthropic" (Claude) or "rules" (no AI); API keys in .env
    model: str = "gemini-3.5-flash-lite"  # free tier 15 RPM / 500 per day
    system_prompt: str = """\
You are an insurance customer service assistant. A customer has asked a question about their coverage. You get their mail and, if one was found, their policy with numbered clauses.

Answer only from the policy text; never guess and never promise more than the policy says. Decide whether the situation is covered: yes, partly (covered with conditions or limits), no, or unclear. Cite the clauses you rely on with their number and title as written in the policy (for example "§4.2 Water damage"), and give the deductible when a claim would be covered.

Write `reply` as a short, friendly draft reply to the customer, in the language they wrote in, signed "Kind regards, Customer Service". An employee checks and edits it before it is sent.

Put anything that needs an employee in `issues`: no policy found for the sender, a question that is not about coverage, a situation the policy does not cover clearly, or missing facts. Leave `issues` empty when the answer is clear.
"""
    prompt: str = "<mail>\n{mail}\n</mail>\n\n<policy>\n{policy}\n</policy>"  # {mail}, {policy}: filled in


@dataclass(frozen=True)
class CheckParams:
    cite_for: tuple[str, ...] = ("yes", "partly")  # these answers must cite at least one clause


@dataclass(frozen=True)
class RunSettings:
    max_concurrency: int = 8
    # Requests per minute per model, at or below your free-tier limits
    # (https://aistudio.google.com/rate-limit). One call per question.
    llm_requests_per_minute: dict[str, float] = field(default_factory=lambda: {
        "gemini-3.5-flash-lite": 15,
        "gemini-3.1-flash-lite": 15,
    })
    llm_default_requests_per_minute: float = 10.0  # models not listed above
    llm_retries: int = 5  # retries with growing waits on 429 "too many requests" / server errors


@dataclass(frozen=True)
class PipelineConfig:
    parse: ParseParams = field(default_factory=ParseParams)
    policy: PolicyParams = field(default_factory=PolicyParams)
    answer: AnswerParams = field(default_factory=AnswerParams)
    check: CheckParams = field(default_factory=CheckParams)
    run: RunSettings = field(default_factory=RunSettings)
