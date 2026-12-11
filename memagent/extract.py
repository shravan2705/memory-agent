"""Decide what is worth remembering from a user message (offline rules).

In live mode Claude makes this decision itself through a save_memory tool.
Rules are predictable, which makes them good for learning and for tests.
"""
from __future__ import annotations

import re
from typing import List, Tuple

# (pattern, key, template, importance)
RULES: List[Tuple[str, str, str, float]] = [
    (r"\bmy name is ([a-z][a-z \-']{0,30}?)(?:[.,!]|$| and )", "user.name", "The user's name is {0}.", 0.9),
    (r"\bi(?:'m| am) an? ([a-z \-]{2,40}?)(?:[.,!]|$| at | and )", "user.role", "The user is a {0}.", 0.7),
    (r"\b(?:we|i) (?:moved|migrated|switched) (?:from [a-z0-9 ]+? )?to ([a-z0-9 ]{2,20}?)(?:[.,!]|$| last| this| and )",
     "user.cloud", "The team runs on {0} (changed recently).", 0.8),
    (r"\bwe (?:run|are) on ([a-z0-9 ]{2,20}?)(?:[.,!]|$| and | with )", "user.cloud", "The team runs on {0}.", 0.8),
    (r"\bi prefer ([a-z0-9 +#\-]{2,40}?)(?: over [a-z0-9 +#\-]+?)?(?:[.,!]|$| because )", "user.preference.{slug}",
     "The user prefers {0}.", 0.6),
    (r"\bi(?:'m| am) allergic to ([a-z ]{2,30}?)(?:[.,!]|$)", "user.allergy", "The user is allergic to {0}.", 0.95),
    (r"\bremember (?:that )?(.{5,120}?)(?:[.!]|$)", "note.{slug}", "{0}", 0.7),
]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:30]


def extract(message: str) -> List[Tuple[str, str, float]]:
    """Return [(key, text, importance)] found in the message."""
    found = []
    low = message.lower().strip()
    for pattern, key, template, importance in RULES:
        for m in re.finditer(pattern, low):
            value = m.group(1).strip()
            if not value:
                continue
            # keep the user's original capitalisation for the value
            start = low.find(value, m.start(1))
            original = message[start:start + len(value)] if start >= 0 else value
            found.append((key.format(slug=_slug(value.split(" over ")[0])), template.format(original), importance))
    return found
