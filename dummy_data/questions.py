"""The sample question mails, with what the answer must say.

Each question is a plain-text mail, the way Horizon's mail handler hands it to HARE
(From, To, Date, Subject, a blank line, the customer's words), written to
.data/<customer>/<name>.txt with its answer file <name>.json next to it. The answer
file holds what a right answer says: the customer, the policy and whether it is
covered. `python main.py` compares the pipeline's answer with it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QuestionSpec:
    folder: str  # the customer's folder in .data/
    filename: str
    sender: str  # 'Mette Larsen <mette.larsen@kunde.test>'
    subject: str
    body: str
    expected: dict[str, Any]  # the answer file

    def mail(self) -> str:
        return (f"From: {self.sender}\nTo: questions@company.test\nDate: Tue, 08 Dec 2026 11:00:00 +0000\n"
                f"Subject: {self.subject}\n\n{self.body.strip()}\n")


def expect(customer: str | None, policy: str | None, covered: str) -> dict[str, Any]:
    return {"customer": customer, "policy_number": policy, "covered": covered}


def question_specs() -> list[QuestionSpec]:
    return [
        QuestionSpec("mette_larsen", "washing_machine.txt", "Mette Larsen <mette.larsen@kunde.test>",
                     "Am I covered? Water damage from my washing machine",
                     "Hi,\n\nMy washing machine leaked last night and the kitchen floor is soaked. Am I covered?\n\n"
                     "Best regards\nMette Larsen",
                     expect("Mette Larsen", "H-204518", "yes")),
        QuestionSpec("mette_larsen", "cancelled_trip.txt", "Mette Larsen <mette.larsen@kunde.test>",
                     "Trip cancelled",
                     "Hello,\n\nWe have to cancel our holiday to Greece because my father fell ill. "
                     "Will my insurance pay the tickets back?\n\nMette",
                     expect("Mette Larsen", "H-204518", "partly")),
        QuestionSpec("lars_poulsen", "vandskade.txt", "Lars Poulsen <lars.poulsen@kunde.test>",
                     "Er jeg dækket? Vandskade",
                     "Hej,\n\nVores vaskemaskine er gået i stykker og har lavet vandskade i bryggerset. "
                     "Er jeg dækket?\n\nVenlig hilsen\nLars Poulsen",
                     expect("Lars Poulsen", "HH-90233", "no")),
        QuestionSpec("sofie_nielsen", "dropped_laptop.txt", "Sofie Nielsen <sofie.nielsen@kunde.test>",
                     "Dropped my laptop",
                     "Hi,\n\nI dropped my laptop on the floor and the screen broke. Is this covered?\nSofie Nielsen",
                     expect("Sofie Nielsen", "HH-88124", "yes")),
        QuestionSpec("sofie_nielsen", "storm_roof.txt", "Sofie Nielsen <sofie.nielsen@kunde.test>",
                     "Storm damage to my roof",
                     "Hi,\n\nThe storm last night took part of our roof. Is that covered?\n\nSofie",
                     expect("Sofie Nielsen", "HH-88124", "yes")),
        QuestionSpec("jonas_berg", "cancelled_trip.txt", "Jonas Berg <jonas.berg@kunde.test>",
                     "Cancelled trip - is it covered?",
                     "Hello,\n\nI have to cancel our trip to Spain because my mother is in hospital. "
                     "Am I covered?\nJonas Berg",
                     expect("Jonas Berg", "H-311907", "no")),
        QuestionSpec("ida_krogh", "dropped_laptop.txt", "Ida Krogh <ida.krogh@kunde.test>",
                     "Laptop broken",
                     "Hi,\n\nI dropped my laptop and it does not start any more. Can I claim it?\n\nIda",
                     expect("Ida Krogh", "H-402771", "no")),
        QuestionSpec("ida_krogh", "bike_stolen.txt", "Ida Krogh <ida.krogh@kunde.test>",
                     "My bike was stolen",
                     "Hi,\n\nMy bike was stolen outside the train station yesterday. Am I covered?\n\nIda Krogh",
                     expect("Ida Krogh", "H-402771", "partly")),
        QuestionSpec("unknown", "storm_stranger.txt", "Karl Ukendt <karl@kunde.test>",
                     "Am I covered for storm damage?",
                     "Hi,\n\nA tree fell on my car in the storm. Am I covered?\n\nKarl",
                     expect(None, None, "unclear")),
    ]
