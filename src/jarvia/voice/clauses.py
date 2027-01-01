"""Cuts a long sentence into clauses, so the speech engine can start on the first one sooner.

Piper returns the sound of a text only when the whole text is ready, so a shorter text is
heard sooner.

split_into_clauses("First we look at the plan, then we pick the parts, and then we build it.")
# ["First we look at the plan,", "then we pick the parts, and then we build it."]
"""

import re

LONGEST_UNSPLIT_CHARACTERS = 60
SHORTEST_CLAUSE_CHARACTERS = 25

# A comma, semicolon or colon with a space after it. A comma in `1,000` has none.
_CUT_AFTER_MARK = re.compile(r"(?<=[,;:]) ")


def split_into_clauses(sentence: str) -> list[str]:
    """The clauses of the sentence. Joined with one space each, they are the sentence again."""
    if len(sentence) <= LONGEST_UNSPLIT_CHARACTERS:
        return [sentence]
    clauses: list[str] = []
    short_start = ""
    for piece in _CUT_AFTER_MARK.split(sentence):
        clause = f"{short_start} {piece}" if short_start else piece
        if len(clause) < SHORTEST_CLAUSE_CHARACTERS:
            short_start = clause
        else:
            clauses.append(clause)
            short_start = ""
    if short_start and clauses:
        clauses[-1] = f"{clauses[-1]} {short_start}"
    elif short_start:
        clauses.append(short_start)
    return clauses
