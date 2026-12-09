"""Corrections: an employee edits the draft reply, or corrects the answer, before sending.

A correction never changes a read (the reads are kept as they were); it is its own row in
HARE's database (runs/store.py, table corrections) for one run and one read, and the
values shown and stored are the read's values with the corrections on top. Read again
starts from a new read, so earlier corrections no longer apply to it. Every correction
is kept, with who made it and when, which gives accuracy numbers per field: how often
the reply was edited, how often the verdict was wrong.

After corrections the answer is checked again with the pipeline's own check step
(pipeline/nodes/check.py, the settings in hyperparams.py), so "complete" means the same
everywhere.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any

from hyperparams import CheckParams
from pipeline.nodes.check import check_answer


@dataclass(frozen=True)
class CorrectionRules:
    """Which values can be corrected, and of what kind."""

    fields: tuple[str, ...] = ("reply", "covered", "clauses", "deductible")
    numbers: tuple[str, ...] = ("deductible",)
    lists: tuple[str, ...] = ("clauses",)  # one entry per line
    choices: tuple[tuple[str, tuple[str, ...]], ...] = (("covered", ("yes", "partly", "no", "unclear")),)
    keep_lines: tuple[str, ...] = ("reply",)  # text whose line breaks matter


class CorrectionError(ValueError):
    """A correction that cannot be made; the message is shown to the employee."""


def check_field(field: str, rules: CorrectionRules) -> str:
    if field not in rules.fields:
        raise CorrectionError(f"{field} cannot be corrected")
    return field


def parse_amount(field: str, raw: Any) -> float:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return round(float(raw), 2)
    text = str(raw).strip().replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", text) or re.fullmatch(r"-?\d+,\d+", text):
        text = text.replace(".", "").replace(",", ".")  # 1.234,56 -> 1234.56
    text = text.replace(",", "")  # 1,234.56 -> 1234.56
    try:
        return round(float(text), 2)
    except ValueError:
        raise CorrectionError(f"{field}: '{raw}' is not an amount") from None


def parse_value(field: str, raw: Any, rules: CorrectionRules) -> Any:
    """The typed value of a correction: a number, one of the choices, a list of texts,
    text, or None (empty)."""
    name = check_field(field, rules)
    if name in rules.lists:
        items = raw if isinstance(raw, list) else str(raw or "").splitlines()
        return list(dict.fromkeys(str(i).strip() for i in items if str(i).strip()))
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return None
    if name in rules.numbers:
        return parse_amount(field, raw)
    choices = dict(rules.choices).get(name)
    if choices is not None:
        value = str(raw).strip().lower()
        if value not in choices:
            raise CorrectionError(f"{field}: choose one of {', '.join(choices)}")
        return value
    if name in rules.keep_lines:
        return str(raw).replace("\r\n", "\n").strip()
    return str(raw).strip()


def recheck(values: dict[str, Any], check: CheckParams) -> tuple[dict[str, Any], list[str]]:
    """The values with `complete` worked out again, and the check's warnings."""
    out = check_answer(values, check, None).result
    return {**values, "complete": out["complete"]}, out["warnings"]


def apply_corrections(
    values: dict[str, Any], corrections: list[dict[str, Any]], rules: CorrectionRules,
    check: CheckParams | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    """(the values with the corrections on top, field -> the value the pipeline wrote, the
    check's warnings for the corrected values). Later corrections of the same field win."""
    out = copy.deepcopy(values)
    original: dict[str, Any] = {}
    for correction in corrections:
        field = correction["field"]
        if field not in rules.fields:
            continue  # a field this version no longer corrects
        original.setdefault(field, values.get(field))
        out[field] = correction["new_value"]
    out, warnings = recheck(out, check or CheckParams())
    return out, original, warnings
