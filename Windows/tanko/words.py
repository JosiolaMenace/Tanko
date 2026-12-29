"""Optional: rest the pointer on a word of the page and its card appears.

Uyomi's own code (text recognition, dictionaries, Anki) runs in the background with the Python of its source folder, which the reader
connects in Settings. See Source/Resources/uyomi_helper.py. Nothing about it shows in the app until then."""
import base64
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QProcess, QProcessEnvironment, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QImage, QPainter, QPen, QTextDocument
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTextBrowser, QVBoxLayout, QWidget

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
        self.leaving = QTimer(reader, singleShot=True, interval=60)   # time for the card to say the pointer came onto it
        self.leaving.timeout.connect(self.close)
        self.turn = self.drawing = self.asked = self.wheeled = 0
        # the character looked up and the one the pointer is waiting on; where the pointer is; the card's side of its word
        self.current = self.pending = self.last = self.side = None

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
    def moved(self, point, place, down=None):
        """The pointer on the page, handled as Uyomi handles it on the screen.
        `place` is the same point as (page, x, y) in fractions of a page, if it is over one."""
        if not self.active or self.reader.covered:
            return
        self.last = point, place
        self.leaving.stop()
        if self.card and self.card.geometry().adjusted(-6, -6, 6, 6).contains(point.toPoint()):
            return self._still()
        key = self._key()
        keys = {"shift": Qt.KeyboardModifier.ShiftModifier, "ctrl": Qt.KeyboardModifier.ControlModifier, "alt": Qt.KeyboardModifier.AltModifier}
        if key in keys and down != key and not QGuiApplication.keyboardModifiers() & keys[key]:   # not held: nothing new
            self._still()
            if self.shown and not self.near(point, 1):
                self.close()
            return
        self.asked += 1
        asked = self.asked

        def found(answer):
            if asked != self.asked or not self.active:
                return
            spot = answer.get("key")
            if spot is None:
                self._still()
                self.current = self.current if self.shown else None
                if self.shown and not self.near(point, .3):
                    self.close()
            else:
                self._wait((place[0], *spot), place)

        if place is None:
            found({})
        elif place[0] not in self.read:
            self._wait((place[0], None), place)   # not read yet: looked up once it is
        else:
            self.uyomi.ask("at", found, page=str(place[0]), x=place[1], y=place[2])

    def _key(self):
        """The key to hold to look words up, if any."""
        chosen = self.library["lookup_key"] or (self.uyomi.hello if self.uyomi else {}).get("key")
        return chosen if chosen in ("shift", "ctrl", "alt") else None

    def _wait(self, spot, place):
        """The delay runs from the moment the pointer reaches a character, however it moves on it."""
        self.at = place
        if spot == self.current:
            self._still()
        elif spot != self.pending:
            self.pending = spot
            own = self.library["lookup_delay"]
            usual = 0 if self._key() else (self.uyomi.hello if self.uyomi else {}).get("delay", 200)
            self.rest.start(int(own or usual))

    def _still(self):
        self.rest.stop()
        self.pending = None

    def pressed(self, key):
        """The key that looks words up, pressed while the pointer rests."""
        if key == self._key() and self.last:
            self.moved(*self.last, down=key)

    def near(self, point, margin):
        """On the word of the card, or within `margin` characters of it."""
        for mark in self.marks():
            grown = min(mark.width(), mark.height()) * margin
            if mark.adjusted(-grown, -grown, grown, grown).contains(point):
                return True
        return False

    def left(self):
        self._still()
        self.asked += 1
        self.last = None
        if self.shown and not self.leaving.isActive():
            self.leaving.start()

    def wheel(self, event):
        """Over the word or its card, the wheel asks for a longer or a shorter word. True if it was taken."""
        if not self.shown or not self.uyomi or not self.uyomi.hello.get("wheel", True) or event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return False
        self.wheeled += event.angleDelta().y()
        while abs(self.wheeled) >= 120:
            step = 1 if self.wheeled > 0 else -1
            self.wheeled -= 120 * step
            self._adjust(step)
        return True

    def _adjust(self, step):
        shown = self.shown

        def answer(found):
            if self.shown is not shown:
                return
            if found.get("word"):
                self._show({**shown, "word": found["word"], "anki": {}})
            elif found.get("end"):
                self.reader.say("No longer word" if step > 0 else "No shorter word")
        self.uyomi.ask("adjust", answer, card=shown["word"]["card"], step=step, senses=self.library["lookup_senses"])

    def _look(self):
        page, x, y = self.at
        if page not in self.read:
            if self.active and page in self.wanted:
                self.want(self.wanted)
                self.rest.start(150)   # still being read: look again shortly, as long as the pointer stays
            return
        self.pending = None
        self.turn += 1
        turn = self.turn

        def answer(found):
            if turn != self.turn or not self.active:
                return
            if found.get("error"):
                self.reader.say(found["error"])
            spot = (page, *found["key"]) if found.get("key") else None
            if found.get("word") and found.get("here"):
                self.leaving.stop()
                self.current = spot
                self._show({"word": found["word"], "page": page, "vertical": found.get("vertical", True), "here": found["here"], "anki": {}})
            else:   # no word starts here
                self._drop()
                self.current = spot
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
        self._still()
        self.asked += 1
        self.turn += 1
        self.current = None
        self._drop()

    def _drop(self):
        """Takes the card and its highlight away."""
        self.leaving.stop()
        self.shown = self.side = None
        self.wheeled = 0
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
        """The card in the chosen style. Uyomi's own has to be asked for: the one shown stays until it arrives."""
        self.drawing += 1
        if self.library["card_style"] != "uyomi":
            return self._place(Card(self))
        shown, drawing, anki = self.shown, self.drawing, self.shown["anki"]

        def answer(found):
            if drawing == self.drawing and self.shown is shown and not self.reader.closed:
                self._place(UyomiCard(self, found) if found.get("html") else Card(self))   # an older Uyomi: Tankō's card
        self.uyomi.ask("style", answer, card=shown["word"]["card"], status=anki.get("status"), message=anki.get("message", ""),
                       forceable=bool(anki.get("forceable")), notes=bool(anki.get("notes")), deck=anki.get("deck", ""), kanji=self.library["show_kanji"],
                       senses=self.library["lookup_senses"], ratio=self.reader.devicePixelRatioF())

    def _place(self, card):
        if self.card:
            self.card.hide()
            self.card.deleteLater()
        self.card = card
        self.card.adjustSize()
        marks, reader = self.marks(), self.reader
        if not marks:
            return self.close()
        here = reader.canvas.rect_on(self.shown["page"], self.shown["here"])
        word = next((m for m in marks if here and m.contains(here.center())), marks[0])   # a word cut by a line's end
        w, h = self.card.width(), self.card.height()
        spot = self.shown["page"], tuple(self.shown["here"])
        kept = self.side[1] if self.side and self.side[0] == spot else None
        side = card_side(word, w, h, reader.width(), reader.height(), self.shown["vertical"], kept)
        self.side = spot, side
        x, y = {"below": (word.left(), word.bottom() + GAP), "above": (word.left(), word.top() - GAP - h),
                "left": (word.left() - GAP - w, word.top()), "right": (word.right() + GAP, word.top())}[side]
        x, y = max(min(x, reader.width() - GAP - w), GAP), max(min(y, reader.height() - GAP - h), GAP)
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

    def link(self, target):
        """A button of Uyomi's card."""
        if target == "anki:again" and self.shown and self.shown["anki"].get("status") in ("present", "added"):
            self.shown["anki"].update(status="duplicate", forceable=True)   # its ✓ adds the word once more
        action = {"anki:add": self.add, "anki:again": self.add, "anki:open": self.show_in_anki,
                  "kanji:toggle": self.toggle_kanji, "audio:play": self.play}.get(target)
        if action:
            action()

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


GAP = 10   # between the card, its word and the edges


def card_side(word, w, h, width, height, vertical, kept=None):
    """Uyomi's choice: left then right of a column, below then above a line; the side already taken while it fits."""
    free = {"below": height - GAP - word.bottom() - GAP, "above": word.top() - GAP - GAP,
            "left": word.left() - GAP - GAP, "right": width - GAP - word.right() - GAP}
    need = {"below": h, "above": h, "left": w, "right": w}
    if kept and need[kept] <= free[kept]:
        return kept
    sides, others = (("left", "right"), ("below", "above")) if vertical else (("below", "above"), ("right", "left"))
    for side in sides:
        if need[side] <= free[side]:
            return side
    roomier = max(sides, key=free.get)
    return next((side for side in others if need[side] <= free[side]), roomier)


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
        elif status in ("present", "added", "duplicate") and anki.get("deck"):
            self.box.addWidget(self.line_(f"In Anki · {escape(anki['deck'])}", 11.5, color=faint))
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

    def wheelEvent(self, event):
        self.words.wheel(event)
        event.accept()


class UyomiCard(QWidget):
    """Uyomi's own card: its HTML and pictures, with what its window paints itself (background and readings)."""

    def __init__(self, words, style):
        super().__init__(words.reader)
        self.words, self.style_ = words, style
        self.setMouseTracking(True)
        view = self.view = QTextBrowser(self)
        view.setFrameShape(QFrame.Shape.NoFrame)
        view.setOpenLinks(False)
        view.setOpenExternalLinks(False)
        view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setStyleSheet(f"QTextBrowser {{ background: transparent; border: none; color: {style['fore']}; }}")
        view.setMouseTracking(True)
        view.viewport().installEventFilter(self)
        view.anchorClicked.connect(lambda url: words.link(url.toString()))
        view.verticalScrollBar().valueChanged.connect(lambda _: self.update())
        doc = view.document()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(font(13))
        for name, data in style["icons"].items():
            doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), QImage.fromData(base64.b64decode(data), "PNG"))
        doc.setHtml(style["html"])
        pad, top, width = style["pad"], style["top"], min(style["width"], words.reader.width() - 20)
        view.setLineWrapMode(QTextBrowser.LineWrapMode.FixedPixelWidth)   # or Qt wraps to the view's width before it has one
        view.setLineWrapColumnOrWidth(width - 2 * pad)
        doc.setTextWidth(width - 2 * pad)
        height = min(int(doc.size().height()) + 2 + top + pad, words.reader.height() - 20)
        self.setFixedSize(width, height)
        view.setGeometry(pad, top, width - 2 * pad, height - top - pad)
        self.over = Readings(self)
        self.over.setGeometry(0, 0, width, height)
        self.over.raise_()

    def readings(self):
        """(place on the card, reading) for each reading Uyomi writes above its kanji. It leaves their names in the text."""
        doc, offset = self.view.document(), self.view.pos() - QPoint(0, self.view.verticalScrollBar().value())
        layout, block, plain, glyphs = doc.documentLayout(), doc.begin(), [], {}
        while block.isValid():
            corner = layout.blockBoundingRect(block).topLeft() + QPointF(offset)
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                it += 1
                fmt = fragment.charFormat()
                name = next((n for n in fmt.anchorNames() if n.startswith(("furi:", "glyph:"))), None)
                at = fragment.position() - block.position()
                line = block.layout().lineForTextPosition(at)
                if name is None or not line.isValid():
                    continue
                kind, *rest = name.split(":", 3 if name.startswith("glyph:") else 2)
                count = int(rest[-2])
                end = min(at + (count if kind == "furi" else fragment.length()), line.textStart() + line.textLength())
                left, right = (float(v[0] if isinstance(v, tuple) else v) for v in (line.cursorToX(at), line.cursorToX(end)))
                rect = QRectF(corner.x() + left, corner.y() + line.y(), right - left, line.ascent() + line.descent())
                if kind == "furi":
                    plain.append((rect, rest[-1]))
                else:
                    glyphs[int(rest[0])] = rect, count, rest[-1]
            block = block.next()
        for i, (rect, count, kana) in glyphs.items():
            for j in range(i + 1, i + count):
                rect = rect.united(glyphs[j][0]) if j in glyphs else rect
            plain.append((rect, kana))
        return [(rect, kana) for rect, kana in plain if kana]

    def paintEvent(self, _):
        p = Painter(self)
        p.setPen(QPen(QColor(self.style_["edge"]), 1))
        p.setBrush(QColor(self.style_["back"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 14, 14)

    def enterEvent(self, _):
        self.words.leaving.stop()
        self.words.rest.stop()

    def leaveEvent(self, _):
        self.words.left()

    def mousePressEvent(self, event):
        event.accept()

    def wheelEvent(self, event):
        self.words.wheel(event)
        event.accept()

    def eventFilter(self, watched, event):
        # a card too tall for the window scrolls instead
        return event.type() == QEvent.Type.Wheel and not self.view.verticalScrollBar().maximum() and self.words.wheel(event)


class Readings(QWidget):
    """The readings, drawn over the text of Uyomi's card and letting the mouse through."""

    def __init__(self, card):
        super().__init__(card)
        self.card = card
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        px = self.card.style_["furigana"]
        p.setFont(font(px, theme.SEMI))
        p.setPen(QColor(self.card.style_["accent"]))
        for rect, kana in self.card.readings():
            p.drawText(QRectF(rect.x(), rect.y() - px, rect.width(), px + 3), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip, kana)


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
