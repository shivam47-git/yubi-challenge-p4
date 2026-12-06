"""Canonicalisation layer: defeats unicode / spacing / spoken-digit evasion before any rule runs."""
from __future__ import annotations

import re
import unicodedata

_MAP = str.maketrans({
    # common Cyrillic / Greek homoglyphs -> latin
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i",
    "ѕ": "s", "ј": "j", "ԁ": "d", "ɡ": "g", "ο": "o", "ν": "v", "ա": "a",
    "’": "'", "‘": "'", "`": "'", "´": "'",
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
})
_SPACED = re.compile(r"\b(?:[a-z][ .\-_*]){2,}[a-z]\b")
_STRIP_SEP = re.compile(r"[ .\-_*]")


def fold(text: str) -> str:
    """NFKD, drop combining marks and invisible format chars, ascii digits, homoglyphs,
    casefold, and re-join letter-spaced words ('g u a r a n t e e')."""
    out = []
    for ch in unicodedata.normalize("NFKD", text):
        cat = unicodedata.category(ch)
        if cat in ("Mn", "Cf"):
            continue
        if cat == "Nd":
            out.append(str(unicodedata.digit(ch)))
        else:
            out.append(ch)
    t = "".join(out).casefold().translate(_MAP)
    return _SPACED.sub(lambda m: _STRIP_SEP.sub("", m.group()), t)


_DW = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
       "six": "6", "seven": "7", "eight": "8", "nine": "9"}
_MULT = {"double": 2, "triple": 3}
_TOK = re.compile(r"[a-z]+|\d+|[^\sa-z\d-]")


def digit_runs(folded: str) -> list[str]:
    """Maximal digit sequences, merging numerals and spoken digits ('double four' -> 44).
    Whitespace/hyphen keep a run alive; any other word or punctuation ends it."""
    runs: list[str] = []
    cur: list[str] = []
    mult = 1
    for m in _TOK.finditer(folded):
        t = m.group()
        if t in _MULT:
            mult = _MULT[t]
            continue
        if t.isdigit():
            cur.append(t)
            mult = 1
        elif t in _DW:
            cur.append(_DW[t] * mult)
            mult = 1
        else:
            if cur:
                runs.append("".join(cur))
                cur = []
            mult = 1
    if cur:
        runs.append("".join(cur))
    return runs
