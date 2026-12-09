"""Everything that makes dummy data: the sample question mails with their answer files
(questions.py), and the demo customers' policies (register.py).

    uv run python -m dummy_data [folder]     (default folder: .data)
"""

from __future__ import annotations

import json
from pathlib import Path

from .questions import question_specs


def make_all(root: Path) -> list[Path]:
    """Write every sample question (.txt) and its answer file (.json) into root/<customer>/."""
    written = []
    for spec in question_specs():
        folder = root / spec.folder
        folder.mkdir(parents=True, exist_ok=True)
        mail = folder / spec.filename
        mail.write_text(spec.mail(), encoding="utf-8")
        answer = mail.with_suffix(".json")
        answer.write_text(json.dumps(spec.expected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written += [mail, answer]
    return written
