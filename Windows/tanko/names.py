"""Reduces names to comparable keys: "よつばと!", "Yotsubato" and "YOTSUBA TO" all become "yotsubato"."""
import re
import unicodedata
from functools import lru_cache

ARTICLES = {"the", "le", "la", "les", "l", "un", "une", "a", "an"}
JOINERS = {"and", "et"}


def has_kana(s):
    return any(0x3041 <= ord(c) <= 0x30FF and c != "・" for c in s)


def has_hangul(s):
    return any(0xAC00 <= ord(c) <= 0xD7AF for c in s)


def has_japanese(s):
    return has_kana(s) or any(0x3400 <= ord(c) <= 0x9FFF or c == "々" for c in s)


@lru_cache(1)
def _reader():
    import pykakasi  # loaded only for Japanese names: its dictionary is large
    return pykakasi.kakasi()


@lru_cache(20_000)
def words(s):
    """Lowercase Latin words without accents, punctuation or long-vowel spelling differences."""
    s = unicodedata.normalize("NFKC", s)
    if has_japanese(s):
        s = " ".join(piece["hepburn"] for piece in _reader().convert(s))
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
    # Kentarou / Kentaroo / Kentarō
    return tuple(w.replace("ou", "o").replace("oo", "o").replace("uu", "u") for w in re.findall(r"[^\W_]+", s))


@lru_cache(20_000)
def key(title):
    """Key for a title. Falls back to the raw text for names made only of symbols."""
    found = list(words(title))
    while len(found) > 1 and found[0] in ARTICLES:
        found.pop(0)
    return "".join(w for w in found if w not in JOINERS) or title.lower().strip()


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        diagonal, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            cost = diagonal if x == y else min(diagonal, row[j], row[j - 1]) + 1
            diagonal, row[j] = row[j], cost
    return row[-1]


def similarity(a, b):
    """1 for identical strings, 0 for nothing in common."""
    return 1 - distance(a, b) / max(len(a), len(b), 1)


def same_person(a, b):
    """Handles name order, scripts, long vowels and bare surnames ("Miura" / "三浦建太郎")."""
    x, y = words(a), words(b)
    if not x or not y:
        return a == b

    def rotations(w):   # kana given names split unpredictably ("i ni o"): glued rotations are compared
        return {"".join(w[i:] + w[:i]) for i in range(len(w))}
    if sorted(x) == sorted(y) or rotations(x) & rotations(y):
        return True
    if len(x) > 1 and len(y) > 1:
        return len(x) == len(y) and similarity("".join(sorted(x)), "".join(sorted(y))) >= 0.9
    single, full, name = ("".join(x), y, b) if len(x) == 1 else ("".join(y), x, a)
    if len(single) < 3 or len(full) < 2:
        return False
    # Surname first in Japanese, last elsewhere.
    return full[0] == single or (not has_japanese(name) and full[-1] == single)


def matches(query, haystacks, typos=True):
    """Every query word must be found; long words may contain one typo."""
    plain = query.strip().lower()
    if not plain or any(plain in h.lower() for h in haystacks):
        return True
    wanted = words(query)
    if not wanted:
        return False
    found = [words(h) for h in haystacks]
    glued = ["".join(w) for w in found]
    needle = "".join(wanted)
    if len(needle) >= 3 and any(needle in g for g in glued):
        return True

    def one(w):
        if len(w) >= 2 and any(w in g for g in glued):
            return True
        for c in (c for f in found for c in f):
            if c.startswith(w):
                return True
            if typos and len(w) >= 5 and len(c) >= len(w) - 1 and (distance(w, c[:len(w)]) <= 1 or distance(w, c) <= 1):
                return True
        return False
    return all(map(one, wanted))


def natural(s):
    """Sort key putting "2" before "10"."""
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p.casefold()) for p in re.split(r"(\d+)", unicodedata.normalize("NFKC", s)) if p]
