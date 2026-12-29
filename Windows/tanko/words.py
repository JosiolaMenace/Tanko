"""Optional: rest the pointer on a word of the page and its card appears.

Uyomi's own code (text recognition, dictionaries, Anki) runs in the background with the Python of its source folder, which the reader
connects in Settings. See Source/Resources/uyomi_helper.py. Nothing about it shows in the app until then."""
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QProcess, QProcessEnvironment, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QImage
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .theme import INK, PAPER, RED, LinkButton, Painter, faded, font


def python_of(folder):
    return Path(folder) / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def is_uyomi(folder):
    return bool(folder) and python_of(folder).exists() and (Path(folder) / "uyomi" / "pipeline.py").exists()


def helper():
    inside = Path(getattr(sys, "_MEIPASS", "")) / "uyomi_helper.py"
    return inside if hasattr(sys, "_MEIPASS") else Path(__file__).parents[2] / "Source" / "Resources" / "uyomi_helper.py"


class Uyomi:
    """The helper process: requests out as JSON lines, answers in as JSON lines."""

    def __init__(self, folder):
        self.waiting, self.number, self.rest, self.stopped = {}, 0, b"", False
        self.process = QProcess()
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONDONTWRITEBYTECODE", "1")
        env.insert("PYTHONUTF8", "1")
        self.process.setProcessEnvironment(env)
        self.process.setStandardErrorFile(QProcess.nullDevice())
        self.process.readyReadStandardOutput.connect(self._read)
        self.process.finished.connect(self._ended)
        self.process.errorOccurred.connect(self._ended)
        if sys.platform == "win32" and hasattr(sys, "_MEIPASS"):
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)   # the other Python must load its own libraries, not this app's
        self.process.start(str(python_of(folder)), [str(helper()), str(folder)])
        self.hello = {}
        self.ask("hello", self.hello.update)

    def ask(self, op, then, data=None, **values):
        if self.stopped:
            then({})
            return
        self.number += 1
        self.waiting[self.number] = then
        request = {"op": op, "id": self.number, **values, **({"bytes": len(data)} if data is not None else {})}
        self.process.write(json.dumps(request, ensure_ascii=False).encode() + b"\n")
        if data is not None:
            self.process.write(data)

    def _read(self):
        self.rest += bytes(self.process.readAllStandardOutput())
        *lines, self.rest = self.rest.split(b"\n")
        for found in lines:
            answer = json.loads(found)
            then = self.waiting.pop(answer.pop("id"), None)
            if then:
                then(answer)

    def _ended(self, *_):
        if not self.stopped:
            self.stopped = True
            waiting, self.waiting = self.waiting, {}
            for then in waiting.values():
                then({})

    def stop(self):
        self.waiting, self.stopped = {}, True
        self.process.closeWriteChannel()   # closing its input ends the helper
        if not self.process.waitForFinished(1500):
            self.process.kill()
            self.process.waitForFinished(1000)


class WordLookup:
    def __init__(self, reader):
        self.reader, self.library = reader, reader.library
        self.folder = self.library["uyomi"]
        self.connected = is_uyomi(self.folder)
        self.offered = self.connected and (self.library.info(reader.book).language or "ja") == "ja"
        self.uyomi, self.starts, self.read, self.reading, self.wanted = None, 0, [], None, []
        self.shown = self.card = self.at = None
        self.rest = QTimer(reader, singleShot=True)
        self.rest.timeout.connect(self._look)
        self.leaving = QTimer(reader, singleShot=True, interval=450)   # time enough to cross to the card, or to rest on another word
        self.leaving.timeout.connect(self.close)
        self.turn = 0

    @property
    def active(self):
        return self.offered and self.library["lookup"]

    def toggle(self):
        self.library.set("lookup", not self.library["lookup"], quiet=True)
        if self.active:
            self.reader.canvas.show_pages()
        else:
            self.close()

    def end(self):
        self.close()
        self.offered = False
        if self.uyomi:
            self.uyomi.stop()
            self.uyomi = None

    # ------------------------------------------------------------ reading pages ahead
    def want(self, pages):
        """Pages on screen first, then the next ones, so their words are ready before they are turned to."""
        self.wanted = pages
        images = self.reader.loader.images if self.reader.loader else {}
        if not self.active or self.reading is not None:
            return
        if self.uyomi is None or self.uyomi.stopped:
            if self.starts >= 3:
                return
            self.uyomi, self.starts, self.read = Uyomi(self.folder), self.starts + 1, []
        page = next((p for p in pages if p not in self.read and p in images), None)
        if page is None:
            return
        self.reading, image = page, images[page]
        if image.width() * image.height() > 6_000_000:
            scale = (6_000_000 / (image.width() * image.height())) ** .5
            image = image.scaled(round(image.width() * scale), round(image.height() * scale), mode=Qt.TransformationMode.SmoothTransformation)
        image = image.convertToFormat(QImage.Format.Format_RGBX8888)
        self.uyomi.ask("page", lambda _: self._page_read(page), bytes(image.constBits()), page=str(page), width=image.width(), height=image.height())

    def _page_read(self, page):
        self.reading = None
        self.read = (self.read + [page])[-30:]   # an unreadable page is not tried again until it is turned to later
        if not self.reader.closed:
            self.want(self.wanted)

    # ------------------------------------------------------------ the pointer
    def moved(self, point, place):
        """`place` is the same point as (page, x, y) in fractions of a page, if it is over one."""
        if not self.active or self.reader.covered:
            return
        self.rest.stop()
        if self.shown:
            near = self.card.geometry().adjusted(-8, -8, 8, 8).contains(point.toPoint())
            here = place and place[0] == self.shown["page"] and QRectF(*self.shown["here"]).contains(place[1], place[2])
            if near or here:
                self.leaving.stop()
                return
            if not self.leaving.isActive():
                self.leaving.start()
        hello = self.uyomi.hello if self.uyomi else {}
        chosen = self.library["lookup_key"] or hello.get("key")
        keys = {"shift": Qt.KeyboardModifier.ShiftModifier, "ctrl": Qt.KeyboardModifier.ControlModifier, "alt": Qt.KeyboardModifier.AltModifier}
        held = keys.get(chosen)   # words can be looked up only while a key is held
        if place and (held is None or QGuiApplication.keyboardModifiers() & held):
            self.at = place
            self.rest.start(int(self.library["lookup_delay"] or hello.get("delay") or 200))

    def left(self):
        self.rest.stop()
        if self.shown and not self.leaving.isActive():
            self.leaving.start()

    def _look(self):
        page, x, y = self.at
        if page not in self.read:
            if self.active and page in self.wanted:
                self.want(self.wanted)
                self.rest.start(150)   # still being read: look again shortly, as long as the pointer stays
            return
        self.turn += 1
        turn = self.turn

        def answer(found):
            if turn != self.turn or not self.active:
                return
            if found.get("error"):
                self.reader.say(found["error"])
            if found.get("word") and found.get("here"):
                self.leaving.stop()
                self._show({"word": found["word"], "page": page, "vertical": found.get("vertical", True), "here": found["here"], "anki": {}})
        self.uyomi.ask("hover", answer, page=str(page), x=x, y=y, senses=self.library["lookup_senses"])

    def _show(self, shown):
        self.shown = shown
        self._draw()

        def state(found):
            if self.shown is shown and not shown["anki"]:
                shown["anki"] = {"status": "closed"} if found.get("error") or found.get("status") == "error" else found
                self._draw()
        self.uyomi.ask("anki", state, card=shown["word"]["card"])

    def close(self):
        self.rest.stop()
        self.leaving.stop()
        self.turn += 1
        self.shown = None
        if self.card:
            self.card.hide()
            self.card.deleteLater()
            self.card = None
            self.reader.canvas.update()

    # ------------------------------------------------------------ the highlight and the card
    def marks(self):
        """One mark for each line of the word instead of one for each character, so no seams show."""
        found = []
        if self.shown:
            for box in self.shown["word"]["boxes"]:
                r = self.reader.canvas.rect_on(self.shown["page"], box)
                if r is None:
                    continue
                last = found[-1] if found else None
                if last and ((abs(last.center().x() - r.center().x()) < r.width() / 2 and abs(last.bottom() - r.top()) < r.height()) or
                             (abs(last.center().y() - r.center().y()) < r.height() / 2 and abs(last.right() - r.left()) < r.width())):
                    found[-1] = last.united(r)
                else:
                    found.append(r)
        return found

    def _draw(self):
        if self.card:
            self.card.hide()
            self.card.deleteLater()
        self.card = Card(self)
        self.card.adjustSize()
        marks, reader = self.marks(), self.reader
        if not marks:
            return self.close()
        word = marks[0]
        for m in marks[1:]:
            word = word.united(m)
        w, h, gap = self.card.width(), self.card.height(), 10
        sides = [(word.right() + gap, word.top()), (word.left() - gap - w, word.top())]
        rows = [(word.left(), word.bottom() + gap), (word.left(), word.top() - gap - h)]
        places = [(max(min(x, reader.width() - 10 - w), 10), max(min(y, reader.height() - 10 - h), 10))
                  for x, y in (sides + rows if self.shown["vertical"] else rows + sides)]
        x, y = next((p for p in places if not QRectF(*p, w, h).intersects(word)), places[0])   # beside the word, never over it
        self.card.move(QPoint(round(x), round(y)))
        self.card.show()
        self.card.raise_()
        reader.canvas.update()

    # ------------------------------------------------------------ the card's buttons
    def choose(self, index):
        shown = self.shown

        def answer(found):
            if found.get("word") and self.shown is shown:
                self._show({**shown, "word": found["word"], "anki": {}})
        self.uyomi.ask("other", answer, card=shown["word"]["card"], index=index, senses=self.library["lookup_senses"])

    def add(self):
        """Adds the word to Anki, with its sentence. A word already there is added again only when asked twice."""
        shown = self.shown
        if not shown or shown["anki"].get("status") in ("adding", "added"):
            return
        if shown["anki"].get("status") == "present":
            shown["anki"].update(status="duplicate", forceable=True)
            self._draw()
            return
        force = shown["anki"].get("status") == "duplicate" and bool(shown["anki"].get("forceable"))
        shown["anki"] = {"status": "adding"}
        self._draw()

        def answer(found):
            result = {"status": "error", "message": found.get("error") or "Uyomi didn’t answer."} if found.get("error") or not found else found
            shown["anki"] = result
            if self.shown is shown:
                self._draw()
            elif result.get("status") == "error" and not self.reader.closed:
                self.reader.say(f"{shown['word']['term']} wasn’t added to Anki")
        self.uyomi.ask("add", answer, card=shown["word"]["card"], force=force)

    def show_in_anki(self):
        if self.shown and self.shown["anki"].get("notes"):
            self.uyomi.ask("show", lambda _: None, notes=self.shown["anki"]["notes"])

    def play(self):
        def answer(found):
            if found.get("path"):
                if sys.platform == "win32":
                    import ctypes
                    player = ctypes.windll.winmm.mciSendStringW
                    player("close tanko", None, 0, None)
                    player(f'open "{found["path"]}" type mpegvideo alias tanko', None, 0, None)
                    player("play tanko", None, 0, None)
                else:
                    QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(found["path"])))
            else:
                self.reader.say("No recording of this word")
        self.uyomi.ask("audio", answer, card=self.shown["word"]["card"])

    def toggle_kanji(self):
        self.library.set("show_kanji", not self.library["show_kanji"], quiet=True)
        self._draw()


def escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Card(QFrame):
    """Ink with a paper edge, like the reader's other panels."""

    def __init__(self, words):
        super().__init__(words.reader)
        self.words, word, anki = words, words.shown["word"], words.shown["anki"]
        self.setFixedWidth(340)
        self.setMouseTracking(True)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(18, 14, 18, 14)
        self.box.setSpacing(8)
        faint = theme.css(faded(PAPER, .62))
        head = QHBoxLayout()
        head.setSpacing(10)
        reading = f" <span style='font-size:15px; font-weight:400; color:{faint}'>&nbsp;{escape(word['reading'])}</span>" if word["reading"] else ""
        head.addWidget(self.line_(escape(word["term"]) + reading, 25, theme.HEAVY), 1)
        if mark := frequency_mark(word, words.library["rarity"]):
            head.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        self.box.addLayout(head)
        notes = [" · ".join(s for s in (word["original"], word["inflection"] if word["original"] else "") if s), word["note"]]
        if any(notes):
            self.box.addWidget(self.line_(escape(" · ".join(filter(None, notes))), 12, color=faint))
        many = len(word["senses"]) > 1
        for i, sense in enumerate(word["senses"], 1):
            self.box.addWidget(self.line_((f"<b style='color:#E5372B; font-size:11px'>{i}</b>&nbsp; " if many else "") + escape(sense), 14))
        if word["more"]:
            self.box.addWidget(self.line_(f"+ {word['more']}", 11, color=faint))
        if word["second"]:
            self.box.addWidget(self.line_(escape(word["second"]), 12.5, color=faint))
        if word.get("example"):
            said = "".join(f"<b style='color:#E5372B'>{escape(t)}</b>" if marked else escape(t) for t, marked in word["example"]["text"])
            label = self.line_(said + f"<br><span style='font-size:11px; color:{faint}'>{escape(word['example']['translation'])}</span>", 14)
            label.setStyleSheet(label.styleSheet() + "border-left: 3px solid #E5372B; padding-left: 8px;")
            self.box.addWidget(label)
        kanji = words.library["show_kanji"]
        if kanji:
            for k in word["kanji"]:
                readings = " · ".join(f"<b style='color:#E5372B'>{escape(t)}</b>" if marked else escape(t) for t, marked in k["readings"])
                self.box.addWidget(self.line_(f"<b style='font-size:20px'>{escape(k['kanji'])}</b>&nbsp; {readings}<br><span style='font-size:11px; color:{faint}'>{escape(k['meaning'])}</span>", 12.5))
        if word["others"]:
            self.row([LinkButton(o["label"], lambda i=o["index"]: words.choose(i), "Show this word instead", 12, on_ink=True, underline=False) for o in word["others"]])
        status = anki.get("status")
        if status == "error":
            self.box.addWidget(self.line_(escape(anki.get("message") or "It couldn’t be added."), 11.5, color=faint))
        elif status == "duplicate":
            self.box.addWidget(self.line_("Already in Anki" + (f" ({escape(anki['source'])})." if anki.get("source") else "."), 11.5, color=faint))

        def link(name, action, tip="", icon=None):
            return LinkButton(name, action, tip, 12, on_ink=True, underline=False, icon=icon)
        if status == "adding":
            foot = [self.line_("Adding…", 12, color=faint)]
        elif status in ("added", "present"):
            foot = [link("In Anki", words.show_in_anki, "Show it in Anki", "check")]
        elif status == "duplicate":
            foot = [link("Add Again", words.add, icon="plus")] if anki.get("forceable") else [self.line_("In Anki", 12, color=faint)]
        else:
            foot = [link("Add to Anki", words.add, "Add to Anki with this sentence (A)", "plus")]
        if word["audio"]:
            foot.append(link("Listen", words.play, icon="play"))
        self.row(foot, link("Kanji", words.toggle_kanji, icon="up" if kanji else "down") if word["kanji"] else None)

    def line_(self, html, size, weight=theme.QFont.Weight.Normal, color=None):
        label = QLabel(html, textFormat=Qt.TextFormat.RichText, wordWrap=True)
        label.setFont(font(size, weight))
        label.setStyleSheet(f"color: {color or theme.css(PAPER)};")
        label.setMouseTracking(True)
        return label

    def row(self, widgets, last=None):
        holder = QWidget()
        holder.setMouseTracking(True)
        box = QHBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        for widget in widgets:
            box.addWidget(widget)
        box.addStretch()
        if last:
            box.addWidget(last)
        self.box.addWidget(holder)

    def paintEvent(self, _):
        p = Painter(self)
        p.fillRect(self.rect(), INK)
        p.setPen(theme.QPen(PAPER, 2))
        p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))

    def enterEvent(self, _):
        self.words.leaving.stop()
        self.words.rest.stop()

    def leaveEvent(self, _):
        self.words.left()

    def mousePressEvent(self, event):
        event.accept()


def frequency_mark(word, style):
    """How common the word is, the way chosen in the settings, or the nearest one that is known."""
    common, level, rank = word.get("common"), word.get("frequency"), word.get("rank")
    if style == "rank" and rank is not None:
        mark = Badge(f"#{rank:,}", common is not None and common < 2)
    elif style != "word" and level is not None:
        mark = FrequencyBar(level, word.get("commonLabel") or "")
    elif common is not None:
        mark = Badge(word["commonLabel"], common < 2)
    else:
        return None
    known = [word.get("commonLabel"), level and f"frequency {level} out of 10", rank and f"number {rank:,} among the most used words"]
    mark.setToolTip(" · ".join(k for k in known if k))
    mark.setAccessibleName(mark.toolTip())
    return mark


class FrequencyBar(QWidget):
    """Ten small leaning panels, all filled for the most common words, a single one for the rarest, with its word beside.
    The last one is red."""

    def __init__(self, level, label):
        super().__init__()
        self.level, self.label = level, label
        self.start = theme.QFontMetrics(font(11.5)).horizontalAdvance(label) + 9 if label else 0
        self.setFixedSize(self.start + 61, 22)
        self.setMouseTracking(True)

    def paintEvent(self, _):
        p = Painter(self)
        for i in range(1, 11):
            p.shape(theme.slanted(QRectF(self.start + (i - 1) * 6, 5, 6, 12)), RED if i == self.level else PAPER if i < self.level else faded(PAPER, .24))
        p.setFont(font(11.5))
        p.setPen(faded(PAPER, .62))
        p.drawText(0, 16, self.label)


class Badge(QWidget):
    def __init__(self, text, solid):
        super().__init__()
        self.text, self.solid = text, solid
        self.setFixedSize(theme.QFontMetrics(font(10.5, theme.BOLD)).horizontalAdvance(text) + 22, 20)

    def paintEvent(self, _):
        p, r = Painter(self), QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.shape(theme.slanted(r), PAPER if self.solid else None, None if self.solid else faded(PAPER, .62), 1)
        p.write(self.text, r, font(10.5, theme.BOLD), INK if self.solid else PAPER, Qt.AlignmentFlag.AlignCenter, elide=False)


__all__ = ["WordLookup", "is_uyomi", "RED"]
