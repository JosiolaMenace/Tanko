"""Selecting and copying the text of the pages, once recognition has read them."""
import sys

from PySide6.QtCore import QPointF, QThreadPool
from PySide6.QtGui import QGuiApplication, QImage

from .library import home, run
from .recognition import Recogniser


class PageText:
    supported = sys.platform == "win32"

    def __init__(self, reader):
        self.reader, self.on, self.found, self.wanted, self.asked = reader, False, {}, [], None
        self.reading, self.recogniser, self.chosen, self.anchor, self.fresh = None, None, None, None, False
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)

    # ------------------------------------------------------------ reading
    def toggle(self):
        r = self.reader
        if not self.supported:
            return r.say("Text recognition isn’t available on this computer")
        self.on, self.chosen, self.anchor = not self.on, None, None
        if self.on:
            self.fresh = any(p not in self.found for p in r.canvas.shown)
            r.say("Reading the text…" if self.fresh else "Select text on the page")
            r.canvas.show_pages()
        else:
            r.canvas.unsetCursor()
            r.canvas.update()
            r.say("Text selection off")
        return None

    def want(self, pages):
        """Pages on screen first, then the next ones."""
        self.wanted = pages
        self._next()

    def _next(self):
        r = self.reader
        if self.reading is not None or r.closed or not r.loader:
            return
        pages = (self.asked or []) + (self.wanted if self.on else [])
        page = next((p for p in pages if p not in self.found and p in r.loader.images), None)
        if page is None:
            return
        self.reading, image = page, r.loader.images[page]
        self.recogniser = self.recogniser or Recogniser(home("LOCALAPPDATA") / "TextRecognition")
        language, recogniser, right_to_left = r.library.info(r.book).language or "ja", self.recogniser, r.prefs["rtl"]

        def work():
            rgb = image.convertToFormat(QImage.Format.Format_RGB888)
            return recogniser.read(bytes(rgb.constBits()), rgb.width(), rgb.height(), rgb.bytesPerLine(), language, right_to_left)
        run(work, lambda result: self._read(page, result), self.pool)

    def _read(self, page, result):
        r, self.reading = self.reader, None
        if r.closed:
            return
        characters, problem = result or (None, "The text of this page couldn’t be read.")
        if characters is None:   # nothing to read with: said once, and off again
            self.on, self.asked, self.fresh = False, None, False
            r.refresh()
            r.say(problem, 6000)
            return
        self.found[page] = characters
        if self.asked and all(p in self.found for p in self.asked):
            self._copy_asked()
        elif self.on and self.fresh and all(p in self.found for p in r.canvas.shown):
            self.fresh = False
            r.say("Select text on the page" if any(self.found[p] for p in r.canvas.shown) else "No text found on this page")
        self._next()

    def end(self):
        if self.recogniser:
            self.recogniser.stop()
        self.pool.clear()

    # ------------------------------------------------------------ choosing
    def at(self, point):
        """(page, character) under a point of the canvas."""
        place = self.reader.canvas.place(point) if self.on else None
        if not place or not self.found.get(place[0]):
            return None
        page, index = place[0], self._nearest(place[0], point)
        mark = self._rect(page, index)
        margin = min(mark.width(), mark.height()) * .25
        return (page, index) if mark.adjusted(-margin, -margin, margin, margin).contains(QPointF(point)) else None

    def _rect(self, page, index):
        return self.reader.canvas.rect_on(page, self.found[page][index][1:5])

    def _nearest(self, page, point):
        def distance(i):
            m = self._rect(page, i)
            dx, dy = max(m.left() - point.x(), 0, point.x() - m.right()), max(m.top() - point.y(), 0, point.y() - m.bottom())
            return dx * dx + dy * dy
        return min(range(len(self.found[page])), key=distance)

    def press(self, point):
        """True when the press was for the text: on it, or clearing what was selected."""
        hit = self.at(point)
        had, self.chosen, self.anchor = self.chosen, None, hit
        if hit:
            self.reader.words.close()
        if had:
            self.reader.canvas.update()
        return bool(hit or had)

    def drag(self, point):
        if self.anchor:
            page, start = self.anchor
            self.chosen = page, *sorted((start, self._nearest(page, point)))
            self.reader.canvas.update()

    def choose_block(self, point):
        """A double click takes the whole bubble."""
        hit = self.at(point)
        if hit:
            page, block = hit[0], self.found[hit[0]][hit[1]][5]
            own = [i for i, c in enumerate(self.found[page]) if c[5] == block]
            self.chosen, self.anchor = (page, own[0], own[-1]), None
            self.reader.canvas.update()
        return bool(hit)

    def clear(self):
        """True when something was selected."""
        had, self.chosen, self.anchor = self.chosen, None, None
        if had:
            self.reader.canvas.update()
        return bool(had)

    def marks(self):
        if not self.chosen or self.chosen[0] not in self.reader.canvas.frames:
            return []
        page, first, last = self.chosen
        return [self._rect(page, i) for i in range(first, last + 1)]

    # ------------------------------------------------------------ copying
    @property
    def selected(self):
        if not self.chosen:
            return ""
        page, first, last = self.chosen
        return "".join(c[0] for c in self.found[page][first:last + 1]).strip()

    def copy_selected(self):
        QGuiApplication.clipboard().setText(self.selected)
        self.reader.say("Text copied")

    def copy_pages(self, pages):
        if not self.supported:
            return self.reader.say("Text recognition isn’t available on this computer")
        self.asked = list(pages)
        if all(p in self.found for p in pages):
            return self._copy_asked()
        self.reader.say("Reading the text…", 20000)
        return self._next()

    def _copy_asked(self):
        pages, self.asked = self.asked, None
        text = "\n\n".join(filter(None, ("".join(c[0] for c in self.found[p]).strip() for p in pages)))
        if text:
            QGuiApplication.clipboard().setText(text)
        self.reader.say("Text copied" if text else "No text found on this page")
