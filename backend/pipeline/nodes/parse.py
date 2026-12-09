"""Parse node: the question mail (plain text, as Horizon's mail handler hands it over)
-> who sent it, the subject and the customer's words. No LLM.

The mail is the From, To, Date and Subject lines, a blank line, then the body. Headers
may be MIME encoded (=?utf-8?q?...?=); they are decoded here.
"""

from __future__ import annotations

import re
from email.header import decode_header, make_header
from email.utils import parseaddr
from pathlib import Path
from typing import TYPE_CHECKING

from . import NodeOutput

if TYPE_CHECKING:
    from hyperparams import ParseParams


def read_mail(source: str | bytes) -> str:
    """``source`` is a path, or the mail's bytes (HTTP uploads, nothing on disk)."""
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def header(head: str, name: str) -> str:
    """One header's value, decoded; '' when it is missing."""
    found = re.search(rf"^{name}:[ \t]*(.*(?:\n[ \t].*)*)$", head, re.M | re.I)
    if not found:
        return ""
    raw = " ".join(found.group(1).split())
    try:
        return str(make_header(decode_header(raw)))
    except (ValueError, LookupError):
        return raw


def parse_mail(source: str | bytes, params: ParseParams, rt=None) -> NodeOutput:
    text = read_mail(source).strip()
    if not text:
        raise ValueError("The mail is empty")
    head, _, body = text.partition("\n\n")
    if not re.search(r"^(from|subject):", head, re.M | re.I):  # no headers: all of it is the body
        head, body = "", text
    name, email = parseaddr(header(head, "From"))
    body = body.strip()[: params.max_body_chars]
    subject = header(head, "Subject")
    if not body and not subject:
        raise ValueError("The mail has no subject and no text")
    return NodeOutput(result={
        "sender": name or email or None,
        "email": email.lower() or None,
        "subject": subject or None,
        "body": body,
        # What the answer step reads: the mail as the customer wrote it.
        "mail": "\n".join(filter(None, [f"From: {header(head, 'From')}" if head else "",
                                        f"Subject: {subject}" if subject else "", "", body])).strip(),
    })
