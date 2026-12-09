"""Policy node: who asked -> the customer's policy, looked up by the sender's email
address. No LLM.

The register is set in hyperparams.py (PolicyParams.register): "demo" is the demo
customers' policies (dummy_data/register.py). The mail's parts are passed on, so
the answer step has the mail and the policy together.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from . import NodeOutput

if TYPE_CHECKING:
    from hyperparams import PolicyParams


def load_register(name: str):
    if name == "demo":
        from dummy_data.register import demo_register

        return demo_register()
    raise NotImplementedError(f"Policy register '{name}' is not implemented (use 'demo')")


def find_policy(parsed: dict[str, Any], params: PolicyParams, rt=None) -> NodeOutput:
    from dummy_data.register import find_policy as lookup

    register = load_register(params.register)
    policy = lookup(parsed.get("email"), register)
    found: dict[str, Any] = {
        "customer": None, "policy_number": None, "product": None, "currency": None,
        "policy_clauses": [], "policy": None,
        "policy_text": f"No policy was found for the sender {parsed.get('sender') or 'unknown'} "
                       f"<{parsed.get('email') or 'no address'}>.",
    }
    if policy is not None:
        found = {
            "customer": policy.holder,
            "policy_number": policy.number,
            "product": policy.product,
            "currency": policy.currency,
            "policy_clauses": [c.label for c in policy.clauses],
            "policy": policy.to_json(),  # every clause with its topic and cover, for the rules reader
            "policy_text": policy.as_text(),
        }
    return NodeOutput(result={**parsed, **found})
