"""Answering one question mail with the pipeline API (POST /questions), and the one line
of text Horizon shows on the card. How it is answered (model, prompts) is set in
hyperparams.py, which the pipeline API uses."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote

from service.settings import RunServiceSettings


class ReadFailed(Exception):
    """The pipeline refused the mail or answered nonsense. Shown to employees."""


class PipelineDown(ReadFailed):
    """The pipeline could not be reached (e.g. still starting): the run waits and is tried again."""


# (mail bytes, file name) -> the pipeline's answer (QuestionResponse); raises ReadFailed
Read = Callable[[bytes, str], dict[str, Any]]


@dataclass(frozen=True)
class PipelineClient:
    settings: RunServiceSettings

    def __call__(self, mail: bytes, file_name: str) -> dict[str, Any]:
        request = urllib.request.Request(
            f"{self.settings.pipeline_url.rstrip('/')}/questions",
            data=mail,
            method="POST",
            headers={"Content-Type": "text/plain; charset=utf-8", "X-Filename": quote(file_name)},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.settings.pipeline_timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as e:
            raise ReadFailed(f"the pipeline refused the mail ({_detail(e.read()) or f'HTTP {e.code}'})") from e
        except TimeoutError as e:  # reached, but no answer in time: retrying could cost again
            raise ReadFailed(f"the pipeline did not answer within {self.settings.pipeline_timeout:g} seconds") from e
        except (urllib.error.URLError, OSError) as e:
            if isinstance(getattr(e, "reason", None), TimeoutError):
                raise ReadFailed(f"the pipeline did not answer within {self.settings.pipeline_timeout:g} seconds") from e
            raise PipelineDown("the pipeline could not be reached") from e
        try:
            answer = json.loads(body)
        except ValueError as e:
            raise ReadFailed("the pipeline did not answer with JSON") from e
        if not isinstance(answer, dict) or "question" not in answer:
            raise ReadFailed("the pipeline did not return an answer")
        return answer


def _detail(body: bytes) -> str | None:
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return None
    return detail if isinstance(detail, str) else None


def failed_line(reason: str) -> str:
    return f"Could not answer the question: {reason.rstrip('.')}. Needs a manual check."


COVERED_LABEL = {"yes": "covered", "partly": "partly covered", "no": "not covered", "unclear": "unclear"}


def answer_line(values: dict[str, Any]) -> str:
    """'Mette Larsen: covered (§4.2 Water damage).'"""
    who = values.get("customer") or values.get("sender") or values.get("email") or "Customer unknown"
    clauses = [c for c in values.get("clauses") or [] if isinstance(c, str)]
    where = f" ({', '.join(clauses)})" if clauses else ""
    return f"{who}: {COVERED_LABEL.get(values.get('covered') or 'unclear', 'unclear')}{where}."


def needs_check(line: str, problems: list[str]) -> str:
    shown = "; ".join(problems[:2]) + ("; …" if len(problems) > 2 else "")
    return f"{line} {shown.rstrip('.')}. Check the draft reply before sending."


def ready_line(line: str) -> str:
    return f"{line} Draft reply ready to check and send."


def short(problem: str, limit: int = 160) -> str:
    """A problem as one short line: an API error's JSON details and later lines are left out
    (the whole answer is kept in the database)."""
    line = problem.strip().splitlines()[0] if problem.strip() else problem
    for cut in (" {'", ' {"'):
        line = line.split(cut, 1)[0]
    return line if len(line) <= limit else line[: limit - 1].rstrip() + "…"


def result_line(answer: dict[str, Any]) -> tuple[str, str | None]:
    """(the one line for Horizon's card, the error if the pipeline could not answer it).
    No verdict (the answer step failed, e.g. the model's rate limit) counts as not answered:
    the page then offers Answer again."""
    problems = [short(p) for p in answer.get("problems") or [] if isinstance(p, str)]
    values = (answer.get("question") or {}).get("values") or {}
    if answer.get("status") == "failed" or not values.get("covered"):
        error = problems[0] if problems else "the pipeline could not answer it"
        return failed_line(error), error
    issues = [i for i in values.get("issues") or [] if isinstance(i, str)]
    line = answer_line(values)
    if problems or issues or answer.get("status") != "ok":
        return needs_check(line, [*issues, *problems] or ["Some parts could not be answered"]), None
    return ready_line(line), None


def structured_result(answer: dict[str, Any] | None, summary: str, error: str | None) -> dict[str, Any]:
    """What a read found, as JSON (the result columns in HARE's database):
    summary   the one line on Horizon's card
    outcome   ok | partial | failed
    values    the answer: customer, policy, covered, clauses, deductible, reply, issues, ...
    problems  what the pipeline could not do or check
    error     why the read failed, if it did"""
    a = answer or {}
    return {
        "summary": summary,
        "outcome": "failed" if error else a.get("status"),
        "values": (a.get("question") or {}).get("values") or {},
        "problems": [short(p) for p in a.get("problems") or [] if isinstance(p, str)],
        "error": error,
    }
