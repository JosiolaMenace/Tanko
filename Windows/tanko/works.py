"""Finds which books are the same work, even under different names or in different languages."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import known, metadata, names


@dataclass
class Edition:
    """Books of one work in one language (and one kind of edition)."""
    id: str
    language: str | None
    label: str
    books: list
    missing: list
    numbered: bool   # most books have a volume or chapter number, so numbers make good labels

    @property
    def name(self):
        return " · ".join(s for s in (metadata.language_name(self.language) if self.language else "", self.label) if s)


@dataclass
class Work:
    id: str            # stable while files keep their names: the smallest group id
    groups: list
    title: str
    other_titles: list
    artists: list
    editions: list
    search: list

    @property
    def books(self):
        return [b for e in self.editions for b in e.books]


@dataclass
class _Group:
    id: str
    name: str
    title: str
    aliases: list
    artists: list
    language: str | None
    label: str
    books: list
    artists_edited: bool = False

    @property
    def keys(self):
        return {names.key(n) for n in [self.title, *self.aliases]}


@dataclass
class Catalog:
    works: list = field(default_factory=list)
    infos: dict = field(default_factory=dict)
    of_book: dict = field(default_factory=dict)
    suggestions: list = field(default_factory=list)   # (work id, work id, reason)


def _common(values):
    values = list(values)
    return Counter(values).most_common(1)[0][0] if values else None   # ties: the first seen


def _groups(books, infos):
    """One group per series name, language and kind of edition."""
    def place(b):
        return b.parent, names.key(infos[b.id].series)
    nearby = defaultdict(Counter)   # a volume of unknown language takes that of its neighbours
    for b in books:
        if infos[b.id].language:
            nearby[place(b)][infos[b.id].language] += 1
    grouped = defaultdict(list)
    for b in books:
        info = infos[b.id]
        near = nearby[place(b)]
        language = info.language or (min(near, key=lambda c: (-near[c], c)) if near else None)
        grouped[(names.key(info.series), language or "", info.label)].append(b)
    for (key, language, label), members in sorted(grouped.items()):
        all_ = [infos[b.id] for b in members]
        name = _common(i.series for i in all_) or ""
        # An artist printed on a couple of files speaks for the series; the folder is a last resort.
        artists = list(_common(tuple(i.artists) for i in all_ if i.artists) or ())
        if not artists and (folder := _common(i.folder_artist for i in all_ if i.folder_artist)):
            artists = metadata.people(folder)
        yield _Group(f"{key}|{language}|{label}", name, name, sorted({a for i in all_ for a in i.aliases}), artists, language or None, label, members)


def _unify_artists(groups):
    """Gives every artist one spelling, and fills in artists of well-known works."""
    for g in groups:
        if g.artists_edited:
            continue
        found = next((i for k in sorted(g.keys) if (i := known.index(k)) is not None), None)
        if found is None:
            continue
        theirs = known.WORKS[found][1]
        if not g.artists:
            g.artists = list(theirs)
        elif any(names.same_person(t, m) for m in g.artists for t in theirs):
            mine = [next((t for t in theirs if names.same_person(t, m)), m) for m in g.artists]
            g.artists = mine + [t for t in theirs if t not in mine]
    # Full names first, so bare surnames can attach to them if that is unambiguous.
    full = sorted({a for g in groups if g.artists_edited for a in g.artists})
    all_, spelling = {a for g in groups if not g.artists_edited for a in g.artists}, {}
    for name in sorted((n for n in all_ if len(names.words(n)) > 1), key=lambda n: (-len(n), n)):
        shown = known.artist(name) or next((f for f in full if names.same_person(f, name)), name)
        spelling[name] = shown
        if shown not in full:
            full.append(shown)
    for name in all_ - spelling.keys():
        near = {f for f in full if names.same_person(f, name)}
        spelling[name] = near.pop() if len(near) == 1 else known.artist(name) or name
    for g in groups:
        if not g.artists_edited:
            g.artists = list(dict.fromkeys(spelling.get(a, a) for a in g.artists))


class _Evidence:
    def __init__(self, groups):
        self.groups, self.facts, self.common = groups, [], Counter()
        for g in groups:
            parts = g.title.split(" - ") + [g.title]   # "GTO - Great Teacher Onizuka"
            keys = g.keys
            famous = {i for k in keys | {names.key(p) for p in parts} if (i := known.index(k)) is not None}
            long = {w for t in [g.title, *g.aliases] for w in names.words(t) if len(w) >= 5}
            self.facts.append((keys, famous, long, names.key(g.title), parts))
            self.common.update(long)

    def compare(self, a, b):
        """True for the same work, a reason when it might be, None when it isn't."""
        x, y, ga, gb = self.facts[a], self.facts[b], self.groups[a], self.groups[b]
        artists = any(names.same_person(p, q) for p in ga.artists for q in gb.artists) if ga.artists and gb.artists else None
        if artists is False:   # same name, different people: two different works
            return "Same title, different artists" if x[3] == y[3] else None
        if x[0] & y[0] or x[1] & y[1] or self._initials(x, y) or self._initials(y, x):
            return True
        if x[1] and y[1]:      # different well-known works never match, however alike they look
            return None
        t, u = x[3], y[3]
        if [c for c in t if c.isdigit()] == [c for c in u if c.isdigit()] and min(len(t), len(u)) >= 6:
            likeness = names.similarity(t, u)
            # "Dragon Ball Z" extends "Dragon Ball"; a misspelling doesn't extend anything.
            if likeness >= (0.8 if artists else 0.9) and not (t.startswith(u) or u.startswith(t)):
                return True
            if likeness >= 0.8:
                return "Very similar titles"
        # Within one language a different title means a different work ("L'Incal", "Avant l'Incal").
        if not ga.language or not gb.language or ga.language == gb.language:
            return None
        # A shared proper name survives translation: "Bonne nuit Punpun", "Oyasumi Punpun".
        shared = sorted(w for w in x[2] & y[2] if self.common[w] == 2)
        if shared:
            return True if artists else f"Both mention “{shared[0].capitalize()}”"
        return "Same artist, different language" if artists else None

    @staticmethod
    def _initials(short, long):
        return 3 <= len(short[3]) <= 6 and any(
            len(w := names.words(p)) >= 3 and "".join(x[0] for x in w) == short[3] for p in long[4])


def _match(groups, corrections, combine):
    parent = list(range(len(groups)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i
    index = {g.id: i for i, g in enumerate(groups)}
    pairs = lambda name: [(index[a], index[b]) for a, b in corrections.get(name, []) if a in index and b in index]  # noqa: E731
    apart = pairs("apart")

    def forbidden(a, b):
        return any({root(p), root(q)} == {root(a), root(b)} for p, q in apart)

    def join(a, b):
        x, y = root(a), root(b)
        if x != y and not forbidden(a, b):
            parent[max(x, y)] = min(x, y)
    for a, b in pairs("together"):
        join(a, b)
    evidence, maybe = _Evidence(groups), []
    for a in range(len(groups)):
        for b in range(a + 1, len(groups)):
            verdict = evidence.compare(a, b)
            if verdict is True and combine:
                join(a, b)
            elif verdict:
                maybe.append((a, b, "Matching titles" if verdict is True else verdict))
    found = defaultdict(list)
    for i in range(len(groups)):
        found[root(i)].append(i)
    return [found[k] for k in sorted(found)], [(a, b, why) for a, b, why in maybe if root(a) != root(b) and not forbidden(a, b)]


def _mostly_numbered(books, infos):
    return sum(infos[b.id].number is not None for b in books) * 5 >= len(books) * 4


def _sorted(books, infos):
    """By number when most books have one (specials go last), otherwise in file order."""
    if not _mostly_numbered(books, infos):
        return sorted(books, key=lambda b: names.natural(b.id))

    def order(b):
        i = infos[b.id]
        # Loose chapters come after the volumes that usually contain earlier ones.
        place = (i.volume, i.chapter or 0) if i.volume is not None else (1e6, i.chapter) if i.chapter is not None else (1e9, 0)
        return place, names.natural(b.id)
    return sorted(books, key=order)


def _work(groups, infos, preferred):
    ordered = sorted(groups, key=lambda g: (preferred.index(g.language) if g.language in preferred else len(preferred),
                                            known.index(names.key(g.title)) is None, -len(g.books), g.id))
    # Books that don't say their language belong with the only language there is.
    languages = {g.language for g in ordered if g.language}
    only = next(iter(languages)) if len(languages) == 1 else None
    title = next((g for g in ordered if g.title != g.name), ordered[0]).title   # an edited title applies to the whole work
    others = {}
    for t in (t for g in ordered for t in [g.title, g.name, *g.aliases]):
        if t and t.lower() != title.lower():
            others.setdefault(t.lower(), t)
    others = list(others.values())
    edited = next((g.artists for g in ordered if g.artists_edited), None)
    artists = list(dict.fromkeys(edited if edited is not None else (a for g in ordered for a in g.artists)))
    editions = {}
    for g in ordered:
        editions.setdefault((g.language or only, g.label), []).extend(g.books)
    famous = next((i for k in sorted({k for g in ordered for k in g.keys}) if (i := known.index(k)) is not None), None)
    return Work(min(g.id for g in groups), sorted(g.id for g in groups), title, others, artists,
                [Edition(f"{language or ''}|{label}", language, label, _sorted(books, infos),
                         metadata.missing([infos[b.id].volume for b in books if infos[b.id].volume is not None]), _mostly_numbered(books, infos))
                 for (language, label), books in editions.items()],
                [title, *others, *(known.WORKS[famous][0] if famous is not None else []), *artists, *(known.NATIVE[a] for a in artists if a in known.NATIVE)])


def organise(books, probes=None, corrections=None, combine=True, preferred=("en",)):
    corrections, preferred = corrections or {}, list(preferred)
    infos = metadata.read(books, probes)
    groups = list(_groups(books, infos))
    for g in groups:
        edit = corrections.get("edits", {}).get(g.id, {})
        if "title" in edit:
            g.title = edit["title"]
            g.aliases.append(g.name)
        if "artists" in edit:
            g.artists, g.artists_edited = list(edit["artists"]), True
        if "language" in edit:
            g.language = edit["language"] or None
    _unify_artists(groups)
    components, maybe = _match(groups, corrections, combine)
    works = sorted((_work([groups[i] for i in c], infos, preferred) for c in components), key=lambda w: names.natural(w.title))
    owner = {g: w.id for w in works for g in w.groups}
    suggestions = {}
    for a, b, why in maybe:
        x, y = sorted((owner[groups[a].id], owner[groups[b].id]))
        suggestions.setdefault((x, y), (x, y, why))
    return Catalog(works, infos, {b.id: w for w in works for b in w.books}, list(suggestions.values()))
