"""Fault signatures: deciding when two alerts describe the same problem.

During an outage the same fault fires many alerts that differ only in details:

    "Connection pool exhausted (97/100 connections)"
    "Connection pool exhausted (100/100 connections)"

Normalizing replaces the variable parts (numbers, ids, IPs, quoted values)
with placeholders, so both become

    "connection pool exhausted (<n>/<n> connections)"

and hash to the same fingerprint. Alerts with the same fingerprint are
grouped into one incident.
"""

import hashlib
import re

from .normalized import NormalizedAlert

# Order matters: specific patterns run before the general number pattern,
# otherwise a UUID would be chopped up into numbers first.
_PATTERNS = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"), "<uuid>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"\b(?=[0-9a-f]*\d)[0-9a-f]{6,}\b"), "<hex>"),
    (re.compile(r"'[^']*'|\"[^\"]*\""), "<str>"),
    (re.compile(r"\d+(?:\.\d+)?"), "<n>"),
]
_WHITESPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    text = text.lower()
    for pattern, placeholder in _PATTERNS:
        text = pattern.sub(placeholder, text)
    return _WHITESPACE.sub(" ", text).strip()


def fingerprint(alert: NormalizedAlert) -> str:
    if alert.fingerprint_override:
        return alert.fingerprint_override
    key = f"{alert.service.lower()}|{normalize(alert.signature)}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]
