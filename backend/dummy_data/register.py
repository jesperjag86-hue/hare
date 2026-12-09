"""The customers' policies HARE answers from: a stand-in for the policy system.

In production HARE would look the policy up in the insurer's policy system, or in
what HIPPO read and stored, once HIPPO keeps the customer's email and the clause
texts (see PLAN.md, open questions). Each clause has a number, so answers can cite it,
and a topic, which the no-AI reader (provider "rules" in hyperparams.py) uses.

These are the policies of the demo customers: the four questions in Horizon's demo
mails come from them.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Clause:
    number: str  # "§4.2"
    title: str
    topic: str  # water | bicycle | storm | travel | accident | theft | fire
    covered: str  # yes | partly | no
    text: str

    @property
    def label(self) -> str:
        """'§4.2 Water damage': how answers cite it."""
        return f"{self.number} {self.title}"


@dataclass(frozen=True)
class Policy:
    holder: str
    email: str
    number: str
    product: str
    currency: str
    deductible: float
    clauses: tuple[Clause, ...]

    def as_text(self) -> str:
        """The policy as the model reads it."""
        lines = [
            f"Policy {self.number}: {self.product}",
            f"Policyholder: {self.holder} <{self.email}>",
            f"Deductible per claim: {self.currency} {self.deductible:,.0f}",
            "Clauses:",
        ]
        lines += [f"{c.number} {c.title}: {c.text}" for c in self.clauses]
        return "\n".join(lines)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def demo_register() -> tuple[Policy, ...]:
    """The demo customers' policies."""
    home = (
        Clause("§2.1", "Fire", "fire", "yes", "Fire, lightning and explosion damage to contents is covered."),
        Clause("§3.1", "Theft from the home", "theft", "yes", "Theft after break-in to the home is covered."),
        Clause("§3.4", "Bicycle theft", "bicycle", "partly",
               "Theft of a bicycle is covered up to DKK 10,000 if it was locked with an approved lock."),
        Clause("§4.2", "Water damage", "water", "yes",
               "Sudden leaks from water installations and household appliances (e.g. a washing machine) are covered."),
        Clause("§4.5", "Groundwater and rising damp", "water", "no",
               "Damage from groundwater or rising damp is not covered."),
    )
    accident = Clause("§5.1", "Accidental damage", "accident", "yes",
                      "Sudden accidental damage to contents, e.g. a dropped laptop, is covered (add-on).")
    no_accident = Clause("§5.1", "Accidental damage", "accident", "no",
                         "Accidental damage is not covered: the add-on was not chosen.")
    travel = Clause("§6.2", "Travel cancellation", "travel", "partly",
                    "Cancellation is covered for acute illness of the insured or close family, not for change of plans.")
    house = (
        Clause("§2.3", "Storm damage", "storm", "yes",
               "Storm damage to the roof and outer walls is covered (wind of at least 17.2 m/s)."),
        Clause("§7.2", "Wear and tear", "storm", "no", "Damage caused by wear, rot or lack of maintenance is not covered."),
    )
    return (
        Policy("Mette Larsen", "mette.larsen@kunde.test", "H-204518", "Home contents insurance with travel add-on",
               "DKK", 2_500.0, home + (no_accident, travel)),
        Policy("Jonas Berg", "jonas.berg@kunde.test", "H-311907", "Home contents insurance with accident add-on",
               "DKK", 1_500.0, home + (accident,)),
        Policy("Sofie Nielsen", "sofie.nielsen@kunde.test", "HH-88124", "House and home insurance",
               "DKK", 5_000.0, home + house + (accident,)),
        Policy("Lars Poulsen", "lars.poulsen@kunde.test", "HH-90233", "House insurance",
               "DKK", 7_500.0, house + (Clause("§2.1", "Fire", "fire", "yes", "Fire damage to the building is covered."),)),
        Policy("Ida Krogh", "ida.krogh@kunde.test", "H-402771", "Home contents insurance",
               "DKK", 2_000.0, home + (no_accident,)),
    )


def find_policy(email: str | None, register: tuple[Policy, ...] | None = None) -> Policy | None:
    """The policy of the customer with this email address, or None."""
    wanted = (email or "").strip().lower()
    return next((p for p in (register if register is not None else demo_register()) if p.email == wanted), None)
