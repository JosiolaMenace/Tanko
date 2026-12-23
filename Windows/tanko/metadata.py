"""Reads what people put in file and folder names."""
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePath

from . import known, names


@dataclass
class ParsedName:
    name: str = ""
    volume: float | None = None
    chapter: float | None = None
    subtitle: str = ""
    artists: list = field(default_factory=list)
    year: int | None = None
    language: str | None = None
    label: str = ""          # "Perfect Edition" and the like
    explicit: bool = False   # the number was written as a volume or chapter, not guessed from a bare digit

    @property
    def number(self):
        return self.volume if self.volume is not None else self.chapter


@dataclass
class BookInfo:
    series: str = ""
    aliases: list = field(default_factory=list)
    artists: list = field(default_factory=list)
    folder_artist: str | None = None   # parent folder that is probably the artist, used only when nothing better exists
    volume: float | None = None
    chapter: float | None = None
    subtitle: str = ""
    year: int | None = None
    language: str | None = None
    label: str = ""
    left_to_right: bool = False
    strip: bool = False
    pages: int | None = None
    guessed: bool = False   # the series is a guess from the file name, not a folder someone named

    @property
    def number(self):
        return self.volume if self.volume is not None else self.chapter


# "[^\W_]" is any letter or digit
VOLUME = [r"第\s*(\d+(?:\.\d+)?)\s*[巻集]", r"(\d+(?:\.\d+)?)\s*巻",
          r"(?<![^\W_])(?:volumes?|vol|tome|tomo|band|t|v)\s*[.\-]?\s*(\d+(?:\.\d+)?)(?![^\W_])(?:\s*-\s*[tv]?\d+(?=\s*$))?"]
CHAPTER = [r"第\s*(\d+(?:\.\d+)?)\s*[話章回]", r"(\d+(?:\.\d+)?)\s*話",
           r"(?<![^\W_])(?:chapters?|chapitre|chap|ch|c|episode|épisode|ep)\s*[.\-]?\s*(\d+(?:\.\d+)?)(?![^\W_])",
           r"#\s*(\d+(?:\.\d+)?)"]
LOOSE = [r"(?:^|(?<=[\s\-]))(\d{1,4}(?:\.\d+)?)(?=\s*$|\s+-|\s*-\s|\.\s)"]
EDITIONS = [(re.compile(p, re.I), label) for p, label in [
    (r"perfect[\s-]*edition|kanzenban|完全版", "Perfect Edition"),
    (r"(edition|édition)\s+(de\s*)?luxe|deluxe(\s+(edition|édition))?|愛蔵版|豪華版", "Deluxe"),
    (r"(full|digital)[\s-]*colou?r(ed)?(\s*(edition|comics))?|フルカラー版?|カラー版", "Colour"),
    (r"新装版", "New Edition"), (r"文庫版", "Bunko"), (r"\bomnibus\b", "Omnibus"),
    (r"(édition|edition)\s+originale|original\s+edition", "Original Edition"), (r"ultimate\s+(edition|édition)", "Ultimate")]]
LANGUAGES = {w: code for code, spellings in {
    "fr": "fr french vf francais fre fra", "en": "en eng english anglais",
    "ja": "ja jp jpn japanese japonais raw raws nihongo", "es": "es spanish espanol espagnol",
    "it": "it ita italian italiano italien", "de": "de german deutsch allemand", "ko": "ko kr korean coreen",
    "zh": "zh cn chinese chinois", "pt": "pt portuguese portugues portugais"}.items() for w in spellings.split()}
LANGUAGE_NAMES = {"fr": "French", "en": "English", "ja": "Japanese", "es": "Spanish", "it": "Italian", "de": "German",
                  "ko": "Korean", "zh": "Chinese", "pt": "Portuguese"}
TECHNICAL = re.compile(
    r"\d|digital|scan|raws?\b|team|group|empire|fansub|\brip\b|web|fixed|complete|integrale|intégrale|repack|manga|comics?|press|"
    r"couleur|noir|rajout|end\b|fin\b|trad|ebook|kindle|kobo|one.?shot|^完$|全.*巻|漫画|マンガ|コミック|雑誌|カラー|版$", re.I)
WESTERN = {"bd", "bds", "bandedessinee", "bandesdessinees", "comic", "comics"}
STRIPS = {"webtoon", "webtoons", "manhwa", "manhwas", "manhua"}
GENERIC = WESTERN | STRIPS | set(
    "manga mangas books library bibliotheque livres shonen shojo seinen josei kodomo toread alire read lu lus reading finished "
    "termines termine ongoing encours completed complete downloads telechargements new nouveau nouveautes misc divers autres other "
    "others oneshot oneshots artbooks series collection 漫画 コミック samples archives volumes chapters chapitres tomes".split())


def language_name(code):
    return LANGUAGE_NAMES.get(code, code)


def tidy(s):
    return re.sub(r"\s+", " ", s).strip(" -–—_.,:~")


def number_text(n):
    return str(int(n)) if n == int(n) else str(n)


def _number(s, patterns, last=False):
    for pattern in patterns:
        found = list(re.finditer(pattern, s, re.I))
        if found:
            m = found[-1 if last else 0]
            return float(m.group(1)), m.span()
    return None


def language_of_folder(name):
    """Folder names must match entirely: "French", not "The French Connection"."""
    if name == "日本語":
        return "ja"
    found = [w for w in names.words(name) if w not in ("manga", "mangas", "comics", "scans")]
    return LANGUAGES.get(found[0]) if len(found) == 1 else None


def _language_of_script(s):
    return "ja" if names.has_kana(s) or "巻" in s or "話" in s else "ko" if names.has_hangul(s) else None


def people(s):
    """Splits "Obata & Ohba", flips "Miura, Kentaro"."""
    commas = [p.strip() for p in s.split(",")]
    if len(commas) == 2 and all(p and " " not in p for p in commas) and not names.has_japanese(s):
        return [commas[1] + " " + commas[0]]
    return [p.strip() for p in re.split(r"\s+(?:et|and|x)\s+|[&/;,、×+]", s) if p.strip()]


def _is_name(s):
    return 2 <= len(s) <= 60 and not TECHNICAL.search(s) and not any(w in LANGUAGES and len(w) > 2 for w in names.words(s))


def _looks_like_person(s):
    parts = re.split(r",? ", s)
    return 2 <= len(parts) <= 4 and len(parts[0]) >= 2 and all(p and p[0].isupper() and all(c.isalpha() or c in "'’.-" for c in p) for p in parts)


def _read_tags(tags, out):
    for i, (text, square, leading) in enumerate(tags):
        if re.fullmatch(r"\d{4}", text) and 1900 <= int(text) <= 2100:
            if out.year is None:
                out.year = int(text)
            if i > 0 and not out.artists and not tags[i - 1][1] and _is_name(tags[i - 1][0]):   # "(Miura) (2004)"
                out.artists = people(tags[i - 1][0])
            continue
        found = names.words(text)
        if out.language is None and len(found) <= 3:
            code = next((LANGUAGES[w] for w in found if w in LANGUAGES), None)
            if code:
                out.language = code
                continue
        if out.artists or not _is_name(text):
            continue
        if (leading and square and names.has_japanese(text)) or known.artist(text) or _looks_like_person(text):
            inner = re.search(r"\(([^)]+)\)?", text)   # "Circle (Artist)"
            out.artists = people(inner.group(1) if inner else text)


def parse(raw, loose=True):
    """`loose` also accepts bare numbers ("Akira 03"); too risky for folder names ("Area 51")."""
    out = ParsedName()
    text = unicodedata.normalize("NFKC", raw).replace("_", " ")
    plain, tags, at = "", [], 0
    for m in re.finditer(r"\[([^\]]*)\]|\(([^)]*)\)|【([^】]*)】", text):
        plain += text[at:m.start()]
        group = next(g for g in (1, 2, 3) if m.group(g) is not None)
        tags.append((m.group(group).strip(), group != 2, not plain.strip()))
        plain += " "
        at = m.end()
    plain += text[at:]

    if m := re.match(r"\s*((?:19|20)\d\d)(?:\s*-\s*(?:19|20)\d\d\s+|\s+-\s*)(?=\S)", plain):
        out.year = int(m.group(1))
        plain = plain[m.end():]
    _read_tags(tags, out)
    for pattern, label in EDITIONS:
        if any(pattern.search(s) for s in [plain] + [t[0] for t in tags]):
            out.label = label
        plain = pattern.sub(" ", plain)

    whole, spans = tidy(plain), []
    # A famous title may end in a number: "Eyeshield 21", "Mob Psycho 100".
    if known.index(names.key(whole)) is None:
        if hit := _number(plain, VOLUME):
            out.volume = hit[0]
            spans.append(hit[1])
        hit = _number(plain, CHAPTER)
        if hit and not any(a < hit[1][1] and hit[1][0] < b for a, b in spans):
            out.chapter = hit[0]
            spans.append(hit[1])
        out.explicit = bool(spans)
        if not spans and loose and (hit := _number(plain, LOOSE, last=True)):
            out.volume = hit[0]
            spans.append(hit[1])
    if spans:
        out.name = tidy(plain[:min(a for a, _ in spans)])
        out.subtitle = tidy(plain[max(b for _, b in spans):])
    else:
        out.name = whole
    if not out.artists:   # "Title - Known Artist"
        for piece in [out.subtitle] + out.name.split(" - ")[1:]:
            artist = known.artist(piece) if piece else None
            if artist:
                out.artists = [artist]
                if piece == out.subtitle:
                    out.subtitle = ""
                else:
                    out.name = tidy(out.name.replace(" - " + piece, ""))
                break
    if out.language is None:
        out.language = _language_of_script(plain)
    return out


def _is_generic(folder):
    return folder.startswith("_") or language_of_folder(folder) is not None or "".join(names.words(folder)) in GENERIC or folder in GENERIC


def _is_part(folder, parent):
    """Is `folder` one volume (or dated issue) of the series named by its parent, rather than a series itself?"""
    p = parse(folder, loose=False)
    if p.volume is None and p.chapter is None and p.year is None:
        return False
    return not p.name or names.key(p.name) == names.key(parent) or re.match(r"\s*(?:19|20)\d\d\s*-", folder) is not None


def read(books, probes=None):
    """Reads all books together, because a folder's other files tell whether it holds one series or many."""
    probes, groups, result = probes or {}, defaultdict(list), {}
    for book in books:
        chain, inner = list(book.folders), []
        while len(chain) >= 2 and not _is_generic(chain[-2]) and _is_part(chain[-1], chain[-2]):
            inner.insert(0, chain.pop())
        folder = chain[-1] if chain and not _is_generic(chain[-1]) else None
        above = chain[-2] if folder and len(chain) > 1 and not _is_generic(chain[-2]) else None
        groups[(book.root, tuple(chain))].append((book, parse(book.title), folder, above, inner))
    for group in groups.values():
        keys = {names.key(own.name) for _, own, *_ in group if own.number is not None and own.name}
        folder_key = names.key(group[0][2]) if group[0][2] else ""
        foreign = [k for k in keys if folder_key not in k and k not in folder_key]
        # A folder named after the artist written in the files holds that artist's works.
        artists = any(own.name and names.key(own.name) != folder_key and any(names.same_person(folder, a) for a in own.artists)
                      for _, own, folder, *_ in group if folder)
        mixed = group[0][2] is None or len(foreign) >= 2 or artists
        shared = len(keys) == 1 and len(group) > 1
        for book, own, folder, above, inner in group:
            info = BookInfo(volume=own.volume, chapter=own.chapter, subtitle=own.subtitle, artists=list(own.artists), year=own.year,
                            language=own.language, label=own.label)
            if folder and not mixed:
                parsed = parse(folder, loose=False)
                info.series = parsed.name or folder
                if shared and own.explicit and own.name:
                    info.aliases.append(own.name)
                info.artists = info.artists or parsed.artists
                info.language = info.language or parsed.language
                info.label = info.label or parsed.label
                if above and not re.search(r"\d", above) and not set(names.words(above)) & set(names.words(info.series)):
                    info.folder_artist = above
                # "T01 - L'incal noir" reads better with its own title; "HS - …" has no number at all.
                if own.number is None:
                    info.subtitle = own.name
            else:
                info.guessed = True
                info.series = own.name or (book.folders[-1] if book.folders else own.subtitle) or book.title
            if inner:
                outer = [parse(f) for f in inner]
                if info.volume is None and own.chapter is not None:
                    info.volume = next((p.volume for p in outer if p.volume is not None), None)
                places = (" ".join(([str(p.year)] if p.year else []) + ([f"Volume {number_text(p.volume)}"] if p.volume is not None else [])) for p in outer)
                info.subtitle = " · ".join(s for s in (next((p for p in places if p), ""), own.name) if s)
            folders = list(book.folders) + [PurePath(book.root).name]
            found = {"".join(names.words(f)) for f in folders}
            info.strip = bool(found & STRIPS)
            info.left_to_right = info.strip or bool(found & WESTERN)
            if info.language is None:
                info.language = next((c for c in map(language_of_folder, reversed(folders)) if c), None)
            if info.language is None and found & (WESTERN - {"comic", "comics"}):
                info.language = "fr"
            if book.id in probes:
                _apply(probes[book.id], info)
            result[book.id] = info
    return result


def _apply(probe, info):
    info.pages = probe.get("pages")
    series = probe.get("series")
    if series and series != info.series:
        info.aliases.append(info.series if info.guessed else series)
        if info.guessed:
            info.series = series
    info.artists = probe.get("artists") or info.artists
    if info.number is None:
        info.volume = probe.get("number")
    info.subtitle = info.subtitle or probe.get("title") or ""
    info.language = probe.get("language") or info.language
    info.year = info.year or probe.get("year")
    if probe.get("right_to_left") is not None:
        info.left_to_right = not probe["right_to_left"]


def missing(owned):
    """Whole volumes absent between the first and last owned."""
    whole = {int(n) for n in owned if n == int(n) and 0 <= n < 2000}
    return [n for n in range(min(1, *whole), max(whole) + 1) if n > 0 and n not in whole] if len(whole) > 1 else []


def ranges(numbers):
    """"3, 7–9"."""
    parts = []
    for n in numbers:
        if parts and parts[-1][1] == n - 1:
            parts[-1][1] = n
        else:
            parts.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in parts)
