"""Which books exist, and where the reader is in each. Saved as JSON; nothing is ever written next to the books."""
import datetime
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QFile, QLocale, QObject, QRunnable, Qt, QThreadPool, QTimer, Signal

from . import books, metadata, names, works

MODES = ("single", "double", "strip")
DEFAULTS = {"mode": "double", "backdrop": "Black", "turn": "slide", "full_screen": False, "titles": "mine", "combine": True, "grouping": "Series",
            "sorting": "Title", "filter": "Everything", "uyomi": "", "lookup": True, "rarity": "scale", "show_kanji": False, "geometry": "",
            "wheel": "zoom", "lookup_key": "", "lookup_delay": 0, "lookup_senses": 0,
            "card_style": "tanko"}   # empty or 0: as Uyomi is set


def home(kind="APPDATA"):
    """%APPDATA%\\Tanko for the library, %LOCALAPPDATA%\\Tanko for what can be made again."""
    if test := os.environ.get("TANKO_HOME"):
        base = Path(test) / kind
    elif sys.platform == "win32":
        base = Path(os.environ[kind]) / "Tanko"
    else:
        base = Path.home() / ".tanko-windows-version" / kind
    base.mkdir(parents=True, exist_ok=True)
    return base


class _Relay(QObject):
    done = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.done.connect(self.finish, Qt.ConnectionType.QueuedConnection)

    def finish(self, then, result):
        then(result)


_relay = None


def run(work, done=None, pool=None):
    """Runs `work` on another thread, then `done(result)` on this one. An error gives None."""
    global _relay
    if _relay is None:
        _relay = _Relay()

    class Task(QRunnable):
        def run(self):
            try:
                result = work()
            except Exception:  # noqa: BLE001 — one bad file must not stop the others
                traceback.print_exc()
                result = None
            if done:
                try:
                    _relay.done.emit(done, result)
                except RuntimeError:   # the app is closing
                    pass
    (pool or QThreadPool.globalInstance()).start(Task())


def write(path, text):
    """Whole or not at all: a crash never leaves half a file."""
    part = path.with_suffix(".part")
    part.write_text(text, encoding="utf-8")
    os.replace(part, path)


def now():
    return time.time()


class Library(QObject):
    changed = Signal()
    scan_state = Signal()

    def __init__(self):
        super().__init__()
        self.file = home() / "library.json"
        self.saved = {"folders": [], "files": [], "states": {}, "prefs": {}, "corrections": {}, "favourites": [], "added": {}, "log": {}, "settings": {}}
        if self.file.exists():
            try:
                self.saved.update(json.loads(self.file.read_text(encoding="utf-8")))
                self._back_up()
            except (ValueError, OSError):
                shutil.copy2(self.file, self.file.with_suffix(".unreadable.json"))   # never overwrite a library we failed to read
        self.probe_file = home("LOCALAPPDATA") / "probes.json"
        try:
            self.probes = json.loads(self.probe_file.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            self.probes = {}
        self.catalog, self.books, self.scanning, self.scanned, self.problems = works.Catalog(), [], False, False, []
        self.scan_number, self.sort_number, self.scanned_at = 0, 0, 0   # only the latest scan and the latest sort count
        self.saver = QTimer(self, singleShot=True, interval=500)
        self.saver.timeout.connect(self.save)
        self.rescan()

    def _back_up(self):
        """Keeps one copy per day for a week."""
        folder = self.file.parent / "Backups"
        folder.mkdir(exist_ok=True)
        today = folder / f"library-{datetime.date.today().isoformat()}.json"
        if not today.exists():
            shutil.copy2(self.file, today)
        for old in sorted(folder.glob("library-*.json"))[:-7]:
            old.unlink(missing_ok=True)

    def save(self):
        self.saver.stop()
        write(self.file, json.dumps(self.saved, ensure_ascii=False, indent=1))

    def touch(self, quiet=False):
        self.saver.start()
        if not quiet:
            self.changed.emit()

    def __getitem__(self, setting):
        return self.saved["settings"].get(setting, DEFAULTS[setting])

    def set(self, setting, value, quiet=False):
        self.saved["settings"][setting] = value
        self.touch(quiet)
        if setting in ("titles", "combine"):
            self.reorganise()

    # ------------------------------------------------------------ books
    def state(self, book):
        return self.saved["states"].get(book.id, {})

    def update(self, book, quiet=True, **values):
        """None removes a value. Quiet: progress saved on every page turn must not redraw the library behind the reader."""
        state = self.saved["states"].setdefault(book.id, {})
        state.update(values)
        for name in [n for n, v in state.items() if v is None]:
            del state[name]
        self.touch(quiet)

    def progress(self, book):
        s = self.state(book)
        return 1 if s.get("finished") else s.get("page", 0) / max(s.get("count", 0) - 1, 1)

    def started(self, book):
        s = self.state(book)
        return bool(s.get("opened")) and not s.get("finished")

    def info(self, book):
        return self.catalog.infos.get(book.id) or metadata.read([book])[book.id]

    def work(self, book):
        return self.catalog.of_book.get(book.id) or works.organise([book]).works[0]

    def work_with(self, group):
        return next((w for w in self.catalog.works if group in w.groups), None)

    def edition(self, book):
        return next(e for e in self.work(book).editions if book in e.books)

    def label(self, book):
        """"Volume 3", "Chapter 12", or the book's own name when numbers don't apply."""
        info = self.info(book)
        if self.edition(book).numbered:
            chapter = f"hapter {metadata.number_text(info.chapter)}" if info.chapter is not None else ""
            if info.volume is not None:
                return f"Volume {metadata.number_text(info.volume)}" + (f", c{chapter}" if chapter else "")
            if chapter:
                return "C" + chapter
        name = info.subtitle
        if name and info.year and str(info.year) not in name:
            name += f" ({info.year})"
        if name and info.volume is not None:
            name += f" {metadata.number_text(info.volume)}"
        return name or book.display_title

    def title(self, book):
        """Full name for the reader and the Continue panel."""
        work, label = self.work(book), self.label(book)
        if len(work.books) == 1 and self.info(book).number is None:
            return work.title
        return f"{work.title}, {inside(label)}"

    def neighbour(self, book, offset):
        found, i = self.edition(book).books, self.edition(book).books.index(book)
        here = self.info(book)
        step = 1 if offset > 0 else -1
        i += step
        while 0 <= i < len(found):
            other = self.info(found[i])
            if here.number is None or (other.number, other.chapter) != (here.number, here.chapter):   # another copy isn't the next one
                return found[i]
            i += step
        return None

    def continue_reading(self):
        """Books in progress, and the next volume after one just finished; most recent first."""
        found = []
        for edition in (e for w in self.catalog.works for e in w.editions):
            opened = [b for b in edition.books if self.state(b).get("opened")]
            if not opened:
                continue
            last = max(opened, key=lambda b: self.state(b)["opened"])
            if self.state(last).get("finished"):
                after = self.neighbour(last, 1)
                if after and not self.state(after).get("finished") and not self.state(after).get("opened"):
                    found.append((self.state(last)["opened"], after))
            found += [(self.state(b)["opened"], b) for b in opened if self.started(b)]
        return [b for _, b in sorted(found, key=lambda f: -f[0]) if not self.state(b).get("hidden")]

    def mark_read(self, chosen, read):
        for book in chosen:
            state = self.saved["states"].setdefault(book.id, {})
            state["finished"] = read
            if not read:
                state.pop("page", None)
                state.pop("opened", None)
        self.touch()

    # ------------------------------------------------------------ reading log: pages and seconds for each day
    def log(self, pages, seconds):
        day = self.saved["log"].setdefault(datetime.date.today().isoformat(), [0, 0])
        day[0] += pages
        day[1] = round(day[1] + seconds, 1)
        self.touch(quiet=True)

    def pages_on(self, days_ago):
        return self.saved["log"].get((datetime.date.today() - datetime.timedelta(days=days_ago)).isoformat(), [0, 0])[0]

    @property
    def streak(self):
        """Days in a row. Today counts once something was read; until then yesterday keeps it alive."""
        day, count = 0 if self.pages_on(0) else 1, 0
        while self.pages_on(day):
            day, count = day + 1, count + 1
        return count

    # ------------------------------------------------------------ works
    def _volumes(self, edition):
        """Copies of one volume count once; specials without a number don't count when the rest have one."""
        if not edition.numbered:
            return [[b] for b in edition.books]
        found = {}
        for b in edition.books:
            if self.info(b).number is not None:
                found.setdefault((self.info(b).volume, self.info(b).chapter), []).append(b)
        return list(found.values())

    def volume_count(self, edition):
        return len(self._volumes(edition))

    def read_count(self, edition):
        return sum(any(self.state(b).get("finished") for b in copies) for copies in self._volumes(edition))

    def status(self, work):
        """Finishing any one edition finishes the work."""
        if any(self.read_count(e) == self.volume_count(e) for e in work.editions):
            return "Finished"
        return "Reading" if any(self.state(b).get("finished") or self.state(b).get("opened") for b in work.books) else "Unread"

    def last_read(self, work):
        return max((self.state(b).get("opened", 0) for b in work.books), default=0)

    def current_edition(self, work):
        """The edition being read, else the first (they are already in the reader's order of languages)."""
        return max(work.editions, key=lambda e: max((self.state(b).get("opened", 0) for b in e.books), default=0))

    def next_to_read(self, edition):
        started = [b for b in edition.books if self.started(b)]
        if started:
            return max(started, key=lambda b: self.state(b)["opened"])
        read = [i for i, b in enumerate(edition.books) if self.state(b).get("finished")]
        left = [b for b in edition.books[read[-1] if read else 0:] + edition.books if not self.state(b).get("finished")]
        return left[0] if left else edition.books[0]

    def is_favourite(self, work):
        return any(g in self.saved["favourites"] for g in work.groups)

    def toggle_favourite(self, work):
        on = not self.is_favourite(work)
        self.saved["favourites"] = [g for g in self.saved["favourites"] if g not in work.groups] + ([work.id] if on else [])
        self.touch()

    def prefs(self, book):
        for group in self.work(book).groups:
            if group in self.saved["prefs"]:
                return dict(self.saved["prefs"][group])
        info = self.info(book)
        return {"mode": "strip" if info.strip else self["mode"], "rtl": not info.left_to_right, "fit_width": False, "crop": False}

    def has_prefs(self, book):
        return any(g in self.saved["prefs"] for g in self.work(book).groups)

    def set_prefs(self, book, prefs):
        for group in self.work(book).groups:
            self.saved["prefs"][group] = dict(prefs)
        self.touch(quiet=True)

    # ------------------------------------------------------------ corrections: they always win over detection
    @property
    def corrections(self):
        return self.saved["corrections"]

    def edit(self, work, title, artists, language=None):
        """`language` applies when the work exists in one language only."""
        edits = self.corrections.setdefault("edits", {})
        for group in work.groups:
            edit = edits.get(group, {})
            if title != work.title:
                edit["title"] = title
            if artists != work.artists:
                edit["artists"] = artists
            if language is not None:
                edit["language"] = language
            if edit:
                edits[group] = edit
        self.touch()
        self.reorganise()

    def is_corrected(self, work):
        return any(g in self.corrections.get("edits", {}) for g in work.groups)

    def reset(self, work):
        for group in work.groups:
            self.corrections.get("edits", {}).pop(group, None)
        self.touch()
        self.reorganise()

    def combine(self, a, b):
        self.corrections["apart"] = [p for p in self.corrections.get("apart", []) if not (set(p) & set(a.groups) and set(p) & set(b.groups))]
        self.corrections.setdefault("together", []).append([a.id, b.id])
        self.touch()
        self.reorganise()

    def keep_apart(self, a, b):
        self.corrections.setdefault("apart", []).extend([x, y] for x in a.groups for y in b.groups)
        self.touch()
        self.reorganise()

    def separate(self, group, work):
        self.corrections["together"] = [p for p in self.corrections.get("together", []) if group not in p]
        self.corrections.setdefault("apart", []).extend([group, other] for other in work.groups if other != group)
        self.touch()
        self.reorganise()

    @staticmethod
    def group_name(group, work, infos):
        key, language, label = group.split("|", 2)
        name = next((infos[b.id].series for b in work.books if names.key(infos[b.id].series) == key), key)
        return " · ".join(s for s in (name, metadata.language_name(language) if language else "", label) if s)

    # ------------------------------------------------------------ files
    def add(self, paths):
        """Adds files or folders; returns the book to open if exactly one file was given."""
        single = None
        for path in (os.path.abspath(p) for p in paths):
            if os.path.isdir(path):
                inside_ = path.rstrip("\\/") + os.sep
                if not any(path == f or path.startswith(f.rstrip("\\/") + os.sep) for f in self.saved["folders"]):
                    self.saved["folders"] = [f for f in self.saved["folders"] if not f.startswith(inside_)] + [path]   # now covered by the parent
            elif os.path.exists(path) and books.is_book_file(path):
                known = next((b for b in self.books if b.id == path), None)
                if not known and path not in self.saved["files"]:
                    self.saved["files"].append(path)
                single = known or books.Book.at(path)
        self.touch()
        self.rescan()
        return single if len(paths) == 1 else None

    def remove_folder(self, path):
        self.saved["folders"] = [f for f in self.saved["folders"] if f != path]
        self.touch()
        self.rescan()

    def remove_file(self, book):
        self.saved["files"] = [f for f in self.saved["files"] if f != book.id]
        self.touch()
        self.rescan()

    def relocate(self, old, new):
        """The folder was moved: everything known about its books moves along."""
        def moved(path):
            return new + path[len(old):] if path.startswith(old) else path
        self.saved["folders"] = list(dict.fromkeys(moved(f) for f in self.saved["folders"]))
        for part in ("states", "added"):
            self.saved[part] = {moved(p): v for p, v in self.saved[part].items()}
        self.touch()
        self.rescan()

    # ------------------------------------------------------------ duplicates
    @property
    def duplicates(self):
        """Same volume, same edition, more than one file: (work, label, books)."""
        found = [(work, self.label(copies[0]) + (f" · {edition.name}" if edition.name else ""), copies)
                 for work in self.catalog.works for edition in work.editions for copies in self._volumes(edition) if len(copies) > 1]
        return sorted(found, key=lambda f: names.natural(f"{f[0].title} {f[1]}"))

    def move_to_bin(self, book):
        """Only ever removes a spare: another copy must be on the disk at this very moment. Returns what went wrong."""
        copies = next((c for _, _, c in self.duplicates if book in c), [])
        if not any(os.path.exists(b.id) for b in copies if b != book):
            return "The other copy is gone, so this is now the only one. It was left in place."
        moved = QFile.moveToTrash(book.id)
        if not (moved[0] if isinstance(moved, tuple) else moved):
            return "It may be open in another app, or on a drive without a Recycle Bin. It was left in place."
        self.saved["files"] = [f for f in self.saved["files"] if f != book.id]
        self.touch()
        self.rescan()
        return ""

    # ------------------------------------------------------------ scanning
    def _options(self):
        mine = [name.replace("_", "-").split("-")[0] for name in QLocale.system().uiLanguages()]
        preferred = ["ja", "ko", "zh", *mine] if self["titles"] == "original" else [*mine, "en"]
        return {"corrections": json.loads(json.dumps(self.corrections)), "combine": self["combine"], "preferred": list(dict.fromkeys(preferred))}

    def _key(self, book):
        try:
            return f"{book.id}|{int(os.path.getmtime(book.id))}"
        except OSError:
            return book.id

    def rescan(self):
        self.scan_number += 1
        sort = self.sort_number
        number, folders, files, options, probes = self.scan_number, list(self.saved["folders"]), list(self.saved["files"]), self._options(), dict(self.probes)
        self.scanning, self.scanned_at = True, now()
        self.scan_state.emit()

        def work():
            found, problems = {}, []
            for folder in folders:
                if not os.path.isdir(folder):
                    problems.append(folder)
                    continue
                for book in books.scan(folder):
                    found.setdefault(book.id, book)
            for path in files:
                if os.path.exists(path):
                    found.setdefault(path, books.Book.at(path))
            found = list(found.values())
            keys = {b.id: self._key(b) for b in found}
            known = {b.id: probes[keys[b.id]] for b in found if probes.get(keys[b.id])}
            return found, problems, keys, works.organise(found, known, **options)

        def done(result):
            if result and number == self.scan_number:
                found, self.problems, keys, catalog = result
                if sort == self.sort_number:
                    self._show(found, catalog)
                else:   # corrected meanwhile
                    self.books = found
                    self.reorganise()
                unread = [b for b in found if keys[b.id] not in probes]
                if unread:   # looked at afterwards, so the library shows up immediately
                    run(lambda: {keys[b.id]: books.probe(b.id) for b in unread}, lambda more: self._probed(more, number, set(keys.values())))
        run(work, done)

    def _probed(self, more, number, current):
        if not more or number != self.scan_number:
            return
        self.probes = {k: v for k, v in {**self.probes, **more}.items() if k in current}
        write(self.probe_file, json.dumps(self.probes, ensure_ascii=False))
        self.reorganise()

    def reorganise(self):
        self.sort_number += 1
        found, options, number, probes = self.books, self._options(), self.sort_number, dict(self.probes)

        def done(catalog):
            if catalog and number == self.sort_number:
                self._show(found, catalog)
        run(lambda: works.organise(found, {b.id: p for b in found if (p := probes.get(self._key(b)))}, **options), done)

    def _show(self, found, catalog):
        self.books, self.catalog, self.scanning, self.scanned = found, catalog, False, True
        for book in found:
            self.saved["added"].setdefault(book.id, now())
        self._recover()
        self.scan_state.emit()
        self.touch()

    def _recover(self):
        """Files that were moved or renamed folders around them keep their progress, when only one new file has their name."""
        here = {b.id for b in self.books}
        fresh = {}
        for b in self.books:
            if b.id not in self.saved["states"]:
                fresh.setdefault(os.path.basename(b.id), []).append(b.id)
        for path, state in list(self.saved["states"].items()):
            if path in here or not (state.get("opened") or state.get("finished")) or any(path.startswith(p) for p in self.problems) or os.path.exists(path):
                continue
            target = fresh.get(os.path.basename(path), [])
            if len(target) == 1:
                self.saved["states"][target[0]] = self.saved["states"].pop(path)

    def cover_file(self, book):
        page = self.state(book).get("cover", 0)
        return home("LOCALAPPDATA") / "Covers" / (hashlib.sha1(f"{self._key(book)}|{page}".encode()).hexdigest() + ".jpg"), page


def inside(label):
    """"Volume 3" -> "volume 3", for use inside a sentence; other names are left alone."""
    return label[0].lower() + label[1:] if label.startswith(("Volume ", "Chapter ")) else label
