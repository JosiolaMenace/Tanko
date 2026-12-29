"""One open book: its pages, how they are laid out, and everything the mouse, touchpad and keyboard do there."""
import math
import sys
import time

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMenu, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from . import books, theme
from .library import now, run
from .selection import PageText
from .shelf import Flow, column, reveal, text, to_qimage
from .theme import INK, PAPER, RED, Clickable, IconButton, InkButton, Painter, faded, font
from .touchpad import touchpad
from .words import WordLookup

BACKDROPS = {"Black": "#000000", "Ink": "#17161A", "Grey": "#6E6C68", "Paper": "#FBF6EA"}
SWIPE = 360        # how far two fingers travel before the page turns: a clear swipe, not a nudge (a wheel notch is 120)
CLICK_EDGE = 0.15  # the share of the width, on each side, where a click turns the page
LARGEST = 40_000_000  # pixels: the biggest scaled copy of a page that is kept
KEY = Qt.Key


class Loader:
    """Decodes pages in the background and keeps only the ones near the reader in memory."""

    def __init__(self, pages, ready):
        self.pages, self.ready, self.images, self.content, self.loading, self.wanted, self.failed = pages, ready, {}, {}, set(), [], set()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(3)
        self.closed = False

    def want(self, pages):
        """`pages` is in priority order; anything else is dropped."""
        self.wanted = pages
        for page in [p for p in self.images if p not in pages]:
            del self.images[page]
        for page in pages:
            if len(self.loading) >= 3:
                return
            if page not in self.images and page not in self.loading and page not in self.failed:
                self.loading.add(page)
                run(lambda page=page: self._load(page), lambda result, page=page: self._loaded(page, result), self.pool)

    def _load(self, page):
        if self.closed:
            return None
        image = self.pages.image(page)
        return to_qimage(image), self.content.get(page) or books.content(image)

    def _loaded(self, page, result):
        self.loading.discard(page)
        if self.closed:
            return
        if result is None:
            self.failed.add(page)   # unreadable: not tried forever
        elif page in self.wanted:
            self.images[page], self.content[page] = result
            self.ready(page)
        self.want(self.wanted)

    def close(self):
        self.closed = True
        self.pool.clear()
        pages, pool = self.pages, self.pool

        def end():
            pool.waitForDone()
            pages.close()
        run(end)


def calm():
    """Windows' "Animation effects" are off: nothing slides."""
    if sys.platform != "win32":
        return False
    import ctypes
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)   # SPI_GETCLIENTAREAANIMATION
    return not on.value


class Glide(QObject):
    """A number eased from one value to another, a step for every refresh of the screen. Qt's own animations step every
    16 ms, which stutters on 120 and 144 Hz screens."""
    valueChanged, finished = Signal(float), Signal()

    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self.timer = QTimer(self, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._step)

    def start(self, begin, end, duration, curve=QEasingCurve.Type.Linear):
        self.begin, self.end, self.duration, self.curve, self.since = begin, end, duration / 1000, QEasingCurve(curve), None
        rate = self.widget.screen().refreshRate()
        self.timer.start(max(int(1000 / max(rate, 60)), 4))

    def stop(self):
        self.timer.stop()

    def running(self):
        return self.timer.isActive()

    def _step(self):
        t = time.perf_counter()   # time.monotonic() only moves every 16 ms on Windows
        if self.since is None:   # counted from the first step, so that slow work before it doesn't swallow the start
            self.since = t - self.timer.interval() / 1000
        done = min((t - self.since) / self.duration, 1)
        self.valueChanged.emit(self.begin + (self.end - self.begin) * self.curve.valueForProgress(done))
        if done == 1:
            self.timer.stop()
            self.finished.emit()


class TurnHint:
    """A tab that comes out of the edge the next page will come from, and fills with red. Once it is full, letting go
    turns the page."""
    DEPTH, LENGTH = 46, 128

    def __init__(self, canvas):
        self.canvas, self.progress, self.side, self.opacity = canvas, 0.0, "right", 1.0
        self.leaving = Glide(canvas)
        self.leaving.valueChanged.connect(self._fade)
        self.leaving.finished.connect(self._gone)

    def show(self, progress, side):
        self.leaving.stop()
        self.progress, self.side, self.opacity = min(progress, 1), side, 1.0
        self.canvas.update()

    def hide(self):
        if self.progress and not self.leaving.running():
            self.leaving.start(1.0, 0.0, 180)

    def _fade(self, value):
        self.opacity = value
        self.canvas.update()

    def _gone(self):
        self.progress = 0.0
        self.canvas.update()

    def paint(self, p):
        out = self.DEPTH * (1 - (1 - min(max((self.progress - .08) / .6, 0), 1)) ** 2)   # the first few points say nothing yet
        if out <= 0:
            return
        d, n, w, h = self.DEPTH, self.LENGTH, self.canvas.width(), self.canvas.height()
        lean = n * theme.LEAN / 2

        def at(x, y):   # drawn as for the right edge, then turned to the others
            return {"right": QPointF(w - out + x, h / 2 - n / 2 + y), "left": QPointF(out - x, h / 2 - n / 2 + y),
                    "bottom": QPointF(w / 2 - n / 2 + y, h - out + x), "top": QPointF(w / 2 - n / 2 + y, out - x)}[self.side]
        shape = theme.QPolygonF([at(lean, 0), at(d + 2, 0), at(d + 2, n), at(0, n)])
        x = d * (1 - self.progress)
        red = theme.QPolygonF([at(x + lean, 0), at(d + 2, 0), at(d + 2, n), at(x, n)])
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self.opacity)
        p.setPen(Qt.PenStyle.NoPen)
        for polygon, color in ((shape, INK), (red, RED)):
            p.setBrush(color)
            p.drawPolygon(polygon)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(theme.QPen(PAPER, 2))
        p.drawPolygon(shape)
        p.setPen(theme.QPen(PAPER, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(theme.QPolygonF([at(d / 2 + 1, n / 2 - 8), at(d / 2 + 9, n / 2), at(d / 2 + 1, n / 2 + 8)]))
        p.restore()


class Canvas(QWidget):
    """Lays out, scrolls and draws the pages."""

    def __init__(self, reader):
        super().__init__(reader)
        self.reader, self.frames, self.parts, self.size_, self.at = reader, {}, {}, (1, 1), QPointF()
        self.scaled, self.pressed, self.dragged = {}, None, False
        self.swipe, self.swipe_time, self.swipe_turned, self.swipe_scrolled, self.pan_time = QPointF(), 0.0, False, False, 0.0
        self.wheel_time = 0.0
        self.hint, self.before, self.moved, self.turn_time, self.vertical = TurnHint(self), None, 1.0, 0.0, False
        self.turning = Glide(self)
        self.turning.valueChanged.connect(self._turning)
        self.turning.finished.connect(self._turned)
        self.ahead = QTimer(self, singleShot=True, interval=60)   # once things are quiet, the pages one turn away are scaled
        self.ahead.timeout.connect(self._scale_ahead)
        self.touchpad = touchpad()
        self.touchpad.landed.connect(self._landed)
        self.touchpad.lifted.connect(self.release)
        self.still = QTimer(self, singleShot=True)   # when nothing says that the fingers lift: the movement has stopped
        self.still.timeout.connect(lambda: self.still.start(500) if self.touchpad.holding else self.release())
        self.left_at = {}   # page -> where it was when the reader turned to the next one
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Pages")

    # ------------------------------------------------------------ layout
    def arrange(self):
        r, w, h = self.reader, self.width(), self.height()
        self.frames, self.parts = {}, {}
        if not r.sizes:
            return
        if r.strip:
            width, y = round(min(w, 860) * r.zoom), 0
            x = max((w - width) // 2, 0)
            for i, (pw, ph) in enumerate(r.sizes):
                tall = round(width * ph / pw)
                self.frames[i] = QRectF(x, y, width, tall)
                y += tall
            self.size_ = max(w, width), max(h, y)
            return
        self.frames, self.parts, self.size_ = self._lay_out(r.current)

    def _lay_out(self, spread):
        """Where the pages of a spread go: their frames, the part of each that is shown, and the size of it all."""
        r, w, h, frames, parts = self.reader, self.width(), self.height(), {}, {}
        pages = spread[::-1] if r.prefs["rtl"] else spread
        if r.prefs["crop"] and all(p in r.loader.content for p in pages):   # facing pages keep the same height, so their art lines up
            found = [r.loader.content[p] for p in pages]
            top, bottom = min(c[1] for c in found), max(c[3] for c in found)
            parts = {p: (c[0], top, c[2], bottom) for p, c in zip(pages, found)}

        def aspect(p):
            left, top, right, bottom = parts.get(p, (0, 0, 1, 1))
            return r.sizes[p][0] * (right - left) / (r.sizes[p][1] * (bottom - top))
        aspects = [aspect(p) for p in pages]
        total = sum(aspects)
        tall = (w / total if r.prefs["fit_width"] else min(h, w / total)) * r.zoom
        size = max(w, tall * total), max(h, tall)
        x, y = (size[0] - tall * total) / 2, round((size[1] - tall) / 2)
        for page, a in zip(pages, aspects):
            frames[page] = QRectF(round(x), y, round(x + tall * a) - round(x), round(tall))   # whole pixels: no seam in a spread
            x += tall * a
        return frames, parts, size

    def move_to(self, x, y):
        before = QPointF(self.at)
        self.at = QPointF(min(max(x, 0), max(self.size_[0] - self.width(), 0)), min(max(y, 0), max(self.size_[1] - self.height(), 0)))
        if self.at != before:
            self.reader.words.close()
            if self.reader.strip:
                line_ = self.at.y() + self.height() / 3   # the page a third of the way down is the one being read
                page = next((p for p, f in self.frames.items() if f.top() <= line_ < f.bottom()), None)
                if page is not None:
                    self.reader.scrolled(page, self.at.y() + self.height() >= self.size_[1] - 2)
        self.show_pages()

    def start(self, returning=False):
        """Shows the current page from where the eye starts: top right for right-to-left books.
        Turning back instead lands where the page was left, at today's zoom."""
        self.arrange()
        r = self.reader
        if r.strip:
            self.move_to((self.size_[0] - self.width()) / 2, self.frames[r.page].top() if r.page in self.frames else 0)
        elif returning and (spot := next((self.left_at[p] for p in r.current if p in self.left_at), None)) and spot[0] in self.frames:
            self.show_spot(spot, self.centre)
        else:
            self.move_to(self.size_[0] if r.prefs["rtl"] else 0, 0)

    @property
    def centre(self):
        return QPointF(self.width() / 2, self.height() / 2)

    def remember(self):
        """Called before turning to the next page."""
        spot = self.spot(self.centre)
        if spot:
            self.left_at.update(dict.fromkeys(self.reader.current, spot))

    def spot(self, point):
        """The page nearest to a point, and where on it that is, as fractions of what is shown."""
        q = self.at + point

        def distance(f):
            return max(f.left() - q.x(), 0, q.x() - f.right()) + max(f.top() - q.y(), 0, q.y() - f.bottom())
        page = min(self.frames, default=None, key=lambda p: distance(self.frames[p]))
        if page is None:
            return None
        f = self.frames[page]
        return page, (q.x() - f.left()) / f.width(), (q.y() - f.top()) / f.height()

    def show_spot(self, spot, point):
        f = self.frames[spot[0]]
        self.move_to(f.left() + spot[1] * f.width() - point.x(), f.top() + spot[2] * f.height() - point.y())

    def keep(self, point=None):
        """Lays out again while keeping what is under `point` in place."""
        point = point or self.centre
        spot = self.spot(point)
        self.reader.words.close()
        self.arrange()
        if spot and spot[0] in self.frames:
            self.show_spot(spot, point)
        else:
            self.move_to(self.at.x(), self.at.y())

    def resizeEvent(self, _):
        if self.reader.sizes:
            self.keep()

    @property
    def shown(self):
        r = self.reader
        if not r.strip:
            return list(r.current)
        area = QRectF(0, self.at.y() - self.height(), 1e6, self.height() * 3)
        return [p for p, f in self.frames.items() if f.intersects(area)]

    def show_pages(self):
        r = self.reader
        if r.loader:
            shown = self.shown
            if r.strip:
                last = max(shown, default=0)
                want = shown + [p for p in (last + 1, last + 2) if p < len(r.sizes)]
            else:
                i = r.spread
                want = [p for j in (i, i + 1, i - 1, i + 2) if 0 <= j < len(r.spreads) for p in r.spreads[j]]
            r.loader.want(want)
            keep = set(shown).union(want if not r.strip else ())
            self.scaled = {k: v for k, v in self.scaled.items() if k in keep}
            self.ahead.start()
            r.words.want(shown + [p for p in range(max(shown, default=0) + 1, max(shown, default=0) + 5) if p < len(r.sizes)])
            r.text.want(shown + [p for p in range(max(shown, default=0) + 1, max(shown, default=0) + 3) if p < len(r.sizes)])
        self.update()

    # ------------------------------------------------------------ drawing
    def _scale_ahead(self):
        """So that the first frame of a turn has nothing left to resample."""
        r = self.reader
        if r.closed or r.strip or not r.loader:
            return
        if self.turning.running():
            return self.ahead.start()
        for i in (r.spread + 1, r.spread - 1):
            if not 0 <= i < len(r.spreads):
                continue
            frames, parts, _ = self._lay_out(r.spreads[i])
            for page, frame in frames.items():
                key = self._key(frame, parts.get(page, (0, 0, 1, 1)))
                if page in r.loader.images and (page not in self.scaled or self.scaled[page][0] != key) and key[0].width() * key[0].height() <= LARGEST:
                    self._picture(page, frame, parts)
                    return self.ahead.start()   # one page at a time, input in between

    def _key(self, frame, part):
        width = self._pixel(frame.x() + frame.width()) - self._pixel(frame.x())   # from edge to edge, so neighbours meet
        height = self._pixel(frame.y() + frame.height()) - self._pixel(frame.y())
        return QSize(max(width, 1), max(height, 1)), part

    def _pixel(self, value):
        """The screen pixel nearest to a point: they differ at 125 or 150 % scaling."""
        return math.floor(value * self.devicePixelRatioF() + .5)

    def _snap(self, value):
        return self._pixel(value) / self.devicePixelRatioF()

    def _corner(self, frame):
        """Where a page's picture goes. Page and scroll position are rounded apart, so facing pages move as one."""
        ratio = self.devicePixelRatioF()
        return QPointF((self._pixel(frame.x()) - self._pixel(self.at.x())) / ratio, (self._pixel(frame.y()) - self._pixel(self.at.y())) / ratio)

    def _picture(self, page, frame, parts=None):
        """The page at exactly the size it is shown, so text stays crisp for reading and text recognition."""
        image = self.reader.loader.images.get(page)
        if image is None:
            return None
        key = self._key(frame, (self.parts if parts is None else parts).get(page, (0, 0, 1, 1)))
        size, (left, top, right, bottom) = key
        if page not in self.scaled or self.scaled[page][0] != key:
            source = image
            if (left, top, right, bottom) != (0, 0, 1, 1):
                source = image.copy(QRect(round(left * image.width()), round(top * image.height()), round((right - left) * image.width()), round((bottom - top) * image.height())))
            if size.width() * size.height() > LARGEST:   # zoomed far in: drawn straight from the page
                return None
            pixmap = QPixmap.fromImage(source.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
            pixmap.setDevicePixelRatio(self.devicePixelRatioF())   # copied to the screen as it is, not resampled at every frame
            self.scaled[page] = key, pixmap
        return self.scaled[page][1]

    def side(self, delta, vertical):
        """The edge the page comes from."""
        if vertical:
            return "bottom" if delta > 0 else "top"
        return "right" if (delta > 0) != self.reader.prefs["rtl"] else "left"

    def animate(self, delta):
        """Called just before another page is shown: the one on screen gives way to it."""
        t, self.turn_time, before = time.monotonic(), time.monotonic(), self.turn_time
        self.turning.stop()
        self.swipe = QPointF()
        self.before, style = None, self.reader.library["turn"]
        if style == "none" or t - before < .2 or not self.isVisible():   # leafing fast: straight to the page
            return
        self.hint.leaving.stop()
        self.hint.progress = 0.0
        self.before = self.grab()
        self.from_ = None if style == "fade" or calm() else self.side(delta, self.vertical)
        self.moved = 0.0
        self.turning.start(0.0, 1.0, 280 if self.from_ else 220, QEasingCurve.Type.OutCubic)

    def _turning(self, value):
        self.moved = value
        self.update()

    def _turned(self):
        self.before = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.before is None:
            self._paint(p)
        elif self.from_ is None:
            self._paint(p)
            p.setOpacity(1 - self.moved)
            p.drawPixmap(0, 0, self.before)
            p.setOpacity(1)
        else:
            x, y = {"right": (1, 0), "left": (-1, 0), "bottom": (0, 1), "top": (0, -1)}[self.from_]
            left, top = self._snap(x * self.width() * (1 - self.moved)), self._snap(y * self.height() * (1 - self.moved))
            p.drawPixmap(QPointF(left - x * self.width(), top - y * self.height()), self.before)
            p.translate(left, top)
            self._paint(p)
            p.resetTransform()
        self.hint.paint(p)

    def _paint(self, p):
        r = self.reader
        p.fillRect(self.rect(), QColor(BACKDROPS.get(r.library["backdrop"], "#000000")))
        if not r.loader:
            return
        area = QRectF(self.rect())
        for page in self.shown:
            frame = self.frames.get(page)
            if not frame or not frame.translated(-self.at).intersects(area):
                continue
            place = frame.translated(-self.at)
            picture = self._picture(page, frame)
            if picture:
                p.drawPixmap(self._corner(frame), picture)
            elif image := r.loader.images.get(page):
                left, top, right, bottom = self.parts.get(page, (0, 0, 1, 1))
                p.drawImage(place, image, QRectF(left * image.width(), top * image.height(), (right - left) * image.width(), (bottom - top) * image.height()))
            else:
                p.fillRect(place, QColor(128, 128, 128, 40))
                if page in r.loader.failed:
                    p.setPen(QColor(150, 150, 150))
                    p.drawText(place, Qt.AlignmentFlag.AlignCenter, f"Page {page + 1} couldn’t be read")
        for mark in r.words.marks() + r.text.marks():
            p.fillRect(mark, faded(RED, .28))

    def place(self, point):
        """The page under a point, and where on the page that is (fractions, from the top left)."""
        q = QPointF(point) + self.at
        for page, f in self.frames.items():
            if f.contains(q):
                left, top, right, bottom = self.parts.get(page, (0, 0, 1, 1))
                return page, left + (q.x() - f.left()) / f.width() * (right - left), top + (q.y() - f.top()) / f.height() * (bottom - top)
        return None

    def rect_on(self, page, box):
        """Where a part of a page, given as fractions (x, y, width, height), lies on the canvas."""
        f = self.frames.get(page)
        if not f:
            return None
        left, top, right, bottom = self.parts.get(page, (0, 0, 1, 1))
        sx, sy = f.width() / (right - left), f.height() / (bottom - top)
        return QRectF(f.left() + (box[0] - left) * sx - self.at.x(), f.top() + (box[1] - top) * sy - self.at.y(), box[2] * sx, box[3] * sy)

    # ------------------------------------------------------------ mouse and touchpad
    def can_move(self, dx, dy):
        if abs(dy) >= abs(dx):
            return self.at.y() + self.height() < self.size_[1] - 1 if dy < 0 else dy > 0 and self.at.y() > 1
        return self.at.x() + self.width() < self.size_[0] - 1 if dx < 0 else self.at.x() > 1

    def step(self, direction, amount):
        """Scrolls within the page if there is more to see, otherwise turns it."""
        if self.reader.end.isVisible() or not self.can_move(0, -direction):
            self.reader.turn(direction)
        else:
            self.move_to(self.at.x(), self.at.y() + direction * self.height() * amount)

    def wheelEvent(self, event):
        angle, pixel, r, t = event.angleDelta(), event.pixelDelta(), self.reader, time.monotonic()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            r.set_zoom(r.zoom * 1.0015 ** angle.y(), event.position())
            return
        if r.words.shown and r.words.near(event.position(), .15) and r.words.wheel(event):
            return
        dx, dy = angle.x(), angle.y()
        if event.phase() == Qt.ScrollPhase.ScrollEnd:
            return self.release()
        if not dx and not dy:
            return
        # A mouse wheel moves by whole notches; a touchpad by many small amounts.
        notch = event.phase() == Qt.ScrollPhase.NoScrollPhase and not (dx % 120 or dy % 120) and t - self.swipe_time > .18 \
            and not self.touchpad.holding
        if notch:
            if r.library["wheel"] == "zoom" and not r.strip:   # a long strip is read by scrolling it
                if dy and not r.end.isVisible():
                    r.set_zoom(r.zoom * 1.0015 ** dy, event.position())
                return
            if self.can_move(dx, dy):
                self.move_to(self.at.x() - dx * .8, self.at.y() - dy * .8)
                self.wheel_time = t   # a short pause at the edge before the wheel starts turning pages
            elif t - self.wheel_time > .22:
                self.wheel_time = t
                self._turn(dx, dy)
            return
        if (t - self.swipe_time > .18 and not self.swipe) or event.phase() == Qt.ScrollPhase.ScrollBegin:   # a new gesture
            # A swipe right after moving around the page still belongs to that movement.
            self.swipe, self.swipe_turned, self.swipe_scrolled = QPointF(), False, t - self.pan_time < .35
        self.swipe_time = t
        if self.swipe_turned:
            return
        if self.swipe_scrolled or (self.can_move(dx, dy) and not self._takes_back(dx, dy)):
            self.swipe_scrolled, self.swipe = True, QPointF()
            self.still.stop()
            self.hint.hide()
            if self.can_move(dx, dy):
                self.pan_time = t
            move = pixel if not pixel.isNull() else angle
            self.move_to(self.at.x() - move.x(), self.at.y() - move.y())
            return
        self.swipe += QPointF(dx, dy)
        far = max(abs(self.swipe.x()), abs(self.swipe.y()))
        if far > SWIPE * 1.15:   # however long the swipe, moving back a little is enough to change one's mind
            self.swipe *= SWIPE * 1.15 / far
        if not r.strip:
            delta, vertical = self._direction(self.swipe.x(), self.swipe.y())
            self.hint.show(far / SWIPE if r.can_turn(delta) else 0, self.side(delta, vertical))
        if event.phase() == Qt.ScrollPhase.NoScrollPhase:
            self.still.start(500 if self.touchpad.holding else 120)

    def _landed(self):
        self.swipe, self.swipe_time = QPointF(), 0.0   # a new gesture, even while the last one still runs on

    def release(self):
        """The fingers lift: only now does the page turn, once, and what the swipe still carries is ignored."""
        self.still.stop()
        if self.swipe_turned or self.swipe_scrolled or not self.swipe:
            return
        swipe, self.swipe, self.swipe_turned = self.swipe, QPointF(), True
        self.swipe_time = time.monotonic()
        self.hint.hide()
        if max(abs(swipe.x()), abs(swipe.y())) >= SWIPE:
            self._turn(swipe.x(), swipe.y())

    def _takes_back(self, dx, dy):
        """Whether the fingers go back on the swipe under way."""
        if not self.swipe:
            return False
        x, y = self.swipe.x(), self.swipe.y()
        return abs(dy) >= abs(dx) and dy * y < 0 if abs(y) >= abs(x) else abs(dx) > abs(dy) and dx * x < 0

    def _turn(self, dx, dy):
        r = self.reader
        if r.strip:
            if abs(dy) >= abs(dx):
                r.turn(1) if r.end.isVisible() and dy < 0 else r.past_end() if dy < 0 else r.end.hide()
        else:
            delta, self.vertical = self._direction(dx, dy)
            r.turn(delta)
            self.vertical = False

    def _direction(self, dx, dy):
        """(1 or -1, whether it moves up or down)."""
        if abs(dy) >= abs(dx):
            return 1 if dy < 0 else -1, True
        return 1 if (dx < 0) != self.reader.prefs["rtl"] else -1, False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.reader.text.press(event.position()):
                return
            self.pressed, self.dragged, self.grabbed = event.position(), False, QPointF(self.at)
        elif event.button() == Qt.MouseButton.BackButton:
            self.reader.window_.close_book()

    def mouseMoveEvent(self, event):
        if self.pressed is not None and event.buttons() & Qt.MouseButton.LeftButton:
            move = event.position() - self.pressed
            if self.dragged or move.manhattanLength() > 6:
                self.dragged = True
                self.move_to(self.grabbed.x() - move.x(), self.grabbed.y() - move.y())
            return
        text_ = self.reader.text
        if event.buttons() & Qt.MouseButton.LeftButton and text_.anchor:
            text_.drag(event.position())
            return
        if text_.on:
            self.setCursor(Qt.CursorShape.IBeamCursor if text_.at(event.position()) else Qt.CursorShape.ArrowCursor)
        self.pointer(event.position())

    def pointer(self, point):
        r = self.reader
        # While words can be looked up, the bars come only at the very edge: text near it stays readable.
        tight = 30 if r.words.active and not r.controls else 0
        near = point.y() < (tight or 70) or point.y() > self.height() - (tight or 80)
        r.pointer_near_edge(near)
        if near and r.controls and not r.words.shown:
            r.words.left()
        else:
            r.words.moved(point, self.place(point))

    def leaveEvent(self, _):
        self.reader.pointer_near_edge(False)
        self.reader.words.left()

    def mouseReleaseEvent(self, event):
        pressed, self.pressed = self.pressed, None
        if pressed is None or self.dragged or event.button() != Qt.MouseButton.LeftButton:
            return
        r = self.reader
        if r.words.shown:   # on the word a click does nothing, elsewhere it closes the card: never a page turn
            if not any(m.contains(event.position()) for m in r.words.marks()):
                r.words.close()
            return
        x = event.position().x() / self.width()
        if r.strip or CLICK_EDGE <= x <= 1 - CLICK_EDGE:
            r.toggle_controls()
        else:
            r.turn(1 if (x > .5) != r.prefs["rtl"] else -1)

    def mouseDoubleClickEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self.reader.text.choose_block(event.position()):
            self.mousePressEvent(event)   # two quick clicks are two page turns

    def contextMenuEvent(self, event):
        r, menu = self.reader, QMenu(self)
        found = self.place(event.pos())
        if r.text.chosen:
            menu.addAction("Copy Selected Text", r.text.copy_selected)
        if found:
            menu.addAction(f"Copy Page {found[0] + 1}", lambda: r.copy([found[0]]))
            if r.text.supported:
                menu.addAction(f"Copy Text on Page {found[0] + 1}", lambda: r.text.copy_pages([found[0]]))
        if not r.strip and len(r.current) == 2:
            menu.addAction("Copy Both Pages", r.copy)
        menu.addSeparator()
        menu.addAction("Remove Bookmark" if r.bookmarked else "Bookmark This Page", r.toggle_bookmark)
        if found:
            menu.addAction(f"Use Page {found[0] + 1} as Cover", lambda: r.use_as_cover(found[0]))
        menu.addSeparator()
        menu.addAction("Show in Folder", lambda: reveal(r.book.id))
        menu.exec(event.globalPos())


class Bar(QWidget):
    """A full-width bar whose inner edge climbs gently to the right, like the icon's horizontal gutter."""

    def __init__(self, parent, top):
        super().__init__(parent)
        self.top = top
        self.box = QHBoxLayout(self)
        self.box.setContentsMargins(14, 6 if top else 16, 14, 16 if top else 6)
        self.box.setSpacing(6)

    def paintEvent(self, _):
        p, w, h = Painter(self), self.width(), self.height()
        points = [(0, 0), (w, 0), (w, h - 14), (0, h)] if self.top else [(0, 14), (w, 0), (w, h), (0, h)]
        p.shape(theme.QPolygonF([QPointF(*q) for q in points]), INK)

    def mousePressEvent(self, event):
        event.accept()   # clicks between buttons don't turn the page


class Slider(QWidget):
    """Where in the book: runs from right to left when the book does."""

    def __init__(self, reader):
        super().__init__()
        self.reader, self.hover = reader, None
        self.setFixedHeight(30)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Position in the book")

    def _page(self, x):
        part = min(max(x / max(self.width(), 1), 0), 1)
        return round((1 - part if self.reader.prefs["rtl"] else part) * (len(self.reader.sizes) - 1))

    def paintEvent(self, _):
        p, r, w = Painter(self), self.reader, self.width()
        if not r.sizes:
            return
        last = max(len(r.sizes) - 1, 1)

        def x(page):
            return w * (1 - page / last if r.prefs["rtl"] else page / last)
        at = x(r.page)
        p.fillRect(QRectF(0, 13, w, 4), faded(PAPER, .25))
        p.fillRect(QRectF(at, 13, w - at, 4) if r.prefs["rtl"] else QRectF(0, 13, at, 4), RED)
        for mark in r.bookmarks:
            p.fillRect(QRectF(x(mark) - 1.5, 4, 3, 7), RED)
        p.shape(theme.slanted(QRectF(min(max(at - 5, 0), w - 10), 5, 10, 20)), PAPER)
        if self.hover is not None:
            p.write(str(self._page(self.hover) + 1), QRectF(min(max(self.hover - 25, 0), w - 50), -3, 50, 14), font(11, theme.BOLD), PAPER, Qt.AlignmentFlag.AlignCenter)

    def mousePressEvent(self, event):
        self.reader.go(self._page(event.position().x()))

    def mouseMoveEvent(self, event):
        self.hover = event.position().x()
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.reader.go(self._page(self.hover))
        self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()


class Panel(QWidget):
    """Solid ink with a paper edge: legible over white pages or black margins."""

    def paintEvent(self, _):
        p = Painter(self)
        p.fillRect(self.rect(), INK)
        p.setPen(theme.QPen(PAPER, 2))
        p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))

    def mousePressEvent(self, event):
        event.accept()


def paper(content, size=13, weight=theme.QFont.Weight.Normal, opacity=1.0):
    label = QLabel(content, textFormat=Qt.TextFormat.PlainText)
    label.setFont(font(size, weight))
    label.setStyleSheet(f"color: {theme.css(faded(PAPER, opacity))}")
    return label


class Thumb(Clickable):
    def __init__(self, reader, page):
        super().__init__(f"Page {page + 1}", lambda: (reader.close_panel(), reader.go(page)))
        self.reader, self.page, self.image = reader, page, None
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def heightForWidth(self, w):
        return round(w * 1.45) + 22

    def sizeHint(self):
        return QSize(110, self.heightForWidth(110))

    def paintEvent(self, _):
        p, w = Painter(self), self.width()
        if self.image is None:
            self.image = False
            run(lambda: to_qimage(self.reader.pages.thumbnail(self.page, 320)), self._ready, self.reader.thumbs)
        box = QRectF(2, 2, w - 4, round(w * 1.45) - 4)
        if self.image:
            size = QSizeFit(self.image, box)
            p.drawImage(size, self.image)
            box = size
        current = self.page in self.reader.current
        p.setPen(theme.QPen(RED if current or self.underMouse() else faded(PAPER, .3), 3 if current else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(box)
        marked = self.page in self.reader.bookmarks
        p.write(("▪ " if marked else "") + str(self.page + 1), QRectF(0, w * 1.45, w, 18), font(11.5, theme.SEMI), RED if marked or current else PAPER, Qt.AlignmentFlag.AlignCenter)

    def _ready(self, image):
        try:
            self.image = image or False
            self.update()
        except RuntimeError:   # the grid was closed
            pass


def QSizeFit(image, box):  # noqa: N802
    scale = min(box.width() / image.width(), box.height() / image.height())
    w, h = image.width() * scale, image.height() * scale
    return QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h)


SHORTCUTS = [[("← →", "Turn page, as the book reads"), ("Space / Shift+Space", "Scroll then turn / go back"), ("Click edges", "Turn page"),
              ("Click centre", "Show or hide controls"), ("T", "All pages"), ("G", "Go to page"), ("B", "Bookmark"), ("N  P", "Next / previous volume"),
              ("Esc", "Leave full screen, then book")],
             [("F  F11", "Full screen, OCR-friendly"), ("D", "One or two pages"), ("V", "Long strip"), ("R", "Reading direction"), ("W", "Fit width"),
              ("C", "Crop margins"), ("S", "Shift page pairing"), ("+  −  Z", "Zoom in, out, reset"), ("L", "Select text on the page"),
              ("Ctrl+C", "Copy the page as an image, or the selected text"), ("Ctrl+Shift+C", "Copy all the text")]]


class Reader(QWidget):
    def __init__(self, window, library, book):
        super().__init__()
        self.window_, self.library, self.book = window, library, book
        self.prefs, self.title = library.prefs(book), library.title(book)
        state = library.state(book)
        self.solo, self.bookmarks = set(state.get("solo", [0])), list(state.get("bookmarks", []))
        self.pages, self.loader, self.sizes, self.spreads, self.page, self.zoom = None, None, [], [], 0, 1.0
        self.closed, self.pinned, self.panel, self.failed_ = False, False, None, False
        self.thumbs = QThreadPool()
        self.thumbs.setMaxThreadCount(3)
        self.words, self.text = WordLookup(self), PageText(self)
        self.canvas = Canvas(self)
        self._build()
        self.hiding = QTimer(self, singleShot=True, interval=500)
        self.hiding.timeout.connect(self._hide_controls)
        self.toasting = QTimer(self, singleShot=True, interval=1100)
        self.toasting.timeout.connect(self.toast.hide)
        self.message = paper("Opening…", 14, theme.SEMI)
        self.message.setParent(self)
        self.message.adjustSize()
        self.refresh()
        run(lambda: self._open(book.id), self._opened)

    # ------------------------------------------------------------ interface
    def _build(self):
        self.top, self.bottom = Bar(self, True), Bar(self, False)
        self.controls, self.out = True, 1.0   # whether the bars are wanted, and how far out they are
        self.gliding = Glide(self)
        self.gliding.valueChanged.connect(self._glide)
        self.gliding.finished.connect(self._glided)
        name = paper(self.title, 14, theme.BOLD)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        top = self.top.box
        library = InkButton("Library", self.window_.close_book, "Back to the library (Backspace)", on_ink=True, icon="back")
        top.addWidget(library)
        top.addSpacing(6)
        top.addWidget(name, 1)
        self.buttons = {}
        for key, icon, tip, action in [
            ("single", "single", "Single page (D)", lambda: self.set_mode("single")), ("double", "double", "Two pages (D)", lambda: self.set_mode("double")),
            ("strip", "strip", "Long strip (V)", lambda: self.set_mode("strip")), ("rtl", None, "", self.toggle_direction),
            ("fit_width", "width", "Fit width (W)", self.toggle_fit), ("crop", "crop", "Crop margins (C)", self.toggle_crop),
            ("pages", "grid", "All pages (T)", self.show_pages), ("bookmark", "bookmark", "Bookmark (B)", self.toggle_bookmark),
            ("text", "text", "Select text on the page (L)", self.toggle_text), ("words", "words", "Look up words under the pointer (U)", self.toggle_words), ("help", "help", "Shortcuts (H)", self.show_help),
            ("full", "full", "Full screen (F)", self.window_.toggle_full_screen)]:
            if key == "rtl":
                button = InkButton("Right to left", action, "Reading direction (R)", outlined=True, on_ink=True)
            else:
                button = IconButton(icon, tip, action, on_ink=True)
            self.buttons[key] = button
            top.addWidget(button)
        bottom = self.bottom.box
        bottom.setSpacing(16)
        bottom.setContentsMargins(24, 16, 24, 6)
        self.left_volume = IconButton("previous", "", lambda: self.neighbour(1 if self.prefs["rtl"] else -1), on_ink=True)
        self.right_volume = IconButton("next", "", lambda: self.neighbour(-1 if self.prefs["rtl"] else 1), on_ink=True)
        self.slider, self.count = Slider(self), InkButton("", self.ask_page, "Go to page (G)", outlined=True, on_ink=True)
        for widget in (self.left_volume, self.slider, self.count, self.right_volume):
            bottom.addWidget(widget, 1 if widget is self.slider else 0)
        self.toast = Panel(self)
        self.toast_text = paper("", 13, theme.SEMI)
        column(self.toast, 0, (18, 10, 18, 10)).addWidget(self.toast_text)
        self.toast.hide()
        self.end = Panel(self)
        self.end.hide()

    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        self.canvas.setGeometry(0, 0, w, h)
        self._place_bars()
        self.message.move((w - self.message.width()) // 2, h // 2)
        for widget in (self.toast, self.end, self.panel):
            if widget:
                self.centre(widget)

    def _place_bars(self):
        w, h, hidden = self.width(), self.height(), round(58 * (1 - self.out))
        self.top.setGeometry(0, -hidden, w, 58)
        self.bottom.setGeometry(0, h - 58 + hidden, w, 58)

    def centre(self, widget):
        if getattr(widget, "fills", False):
            widget.setGeometry(40, 40, self.width() - 80, self.height() - 80)
        else:
            widget.adjustSize()
            widget.move((self.width() - widget.width()) // 2, (self.height() - widget.height()) // 2)

    def refresh(self):
        """Buttons as things are now."""
        b, p = self.buttons, self.prefs
        for mode in ("single", "double", "strip"):
            b[mode].set(p["mode"] == mode)
        b["rtl"].name = "← Right to left" if p["rtl"] else "Left to right →"
        b["rtl"].updateGeometry()
        b["fit_width"].set(p["fit_width"])
        b["crop"].set(p["crop"])
        for key in ("rtl", "fit_width", "crop"):
            b[key].setVisible(not self.strip)
        b["bookmark"].set(self.bookmarked)
        b["text"].setVisible(self.text.supported)
        b["text"].set(self.text.on)
        b["words"].setVisible(self.words.offered)
        b["words"].set(self.words.active)
        b["full"].set(icon="window" if self.window_.isFullScreen() else "full")
        for button, offset in ((self.left_volume, 1 if p["rtl"] else -1), (self.right_volume, -1 if p["rtl"] else 1)):
            tip = "Next volume (N)" if offset > 0 else "Previous volume (P)"
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.setEnabled(self.library.neighbour(self.book, offset) is not None)
        if self.sizes:
            pages = [self.page] if self.strip else self.current
            self.count.name = (f"{pages[0] + 1}" if len(pages) == 1 else f"{pages[0] + 1}–{pages[-1] + 1}") + f" / {len(self.sizes)}"
            self.count.updateGeometry()
        self.slider.update()
        self.top.update()

    def say(self, message, time_=1100):
        self.toast_text.setText(message)
        self.centre(self.toast)
        self.toast.show()
        self.toast.raise_()
        self.toasting.start(time_)

    def pointer_near_edge(self, near):
        """Controls appear only near the top or bottom edge, so they never cover art you're capturing."""
        if near:
            self.hiding.stop()
            self.show_controls(True)
        elif self.controls and not self.pinned and not self.hiding.isActive():
            self.hiding.start()

    def _hide_controls(self):
        if self.top.underMouse() or self.bottom.underMouse():   # resting on a bar is using it: look again later
            self.hiding.start(500)
        else:
            self.show_controls(False)

    def show_controls(self, on):
        """The bars glide in from their edge, and leave a little more slowly."""
        if self.closed or on == self.controls:
            return
        self.controls = on
        self.gliding.stop()
        if on:
            for bar in (self.top, self.bottom):
                bar.show()
                bar.raise_()
        if calm() or not self.isVisible():
            self.out = float(on)
            self._place_bars()
            self._glided()
            return
        self.gliding.start(self.out, float(on), 240 if on else 320, QEasingCurve.Type.OutCubic if on else QEasingCurve.Type.InOutCubic)

    def _glide(self, value):
        self.out = value
        self._place_bars()

    def _glided(self):
        if not self.controls:
            self.top.hide()
            self.bottom.hide()

    def toggle_controls(self):
        self.hiding.stop()
        self.pinned = not self.controls
        self.show_controls(self.pinned)

    # ------------------------------------------------------------ opening
    @staticmethod
    def _open(path):
        try:
            return books.open_book(path), ""
        except books.BookError as e:
            return None, str(e)

    def _opened(self, result):
        pages, error = result or (None, "This file couldn’t be opened.")
        if self.closed:
            if pages:
                run(pages.close)
            return
        if not pages:
            self.failed_ = True
            self.message.setText(error)
            self.message.setWordWrap(True)
            self.message.setFixedWidth(min(460, self.width() - 60))
            self.message.adjustSize()
            self.resizeEvent(None)
            return
        self.message.hide()
        self.pages, self.sizes, self.loader = pages, pages.sizes, Loader(pages, self.page_loaded)
        shapes = sorted(h / w for w, h in self.sizes)
        if not self.library.has_prefs(self.book) and shapes[len(shapes) // 2] > 2.2:   # webtoons have very tall pages
            self.prefs["mode"] = "strip"
        state = self.library.state(self.book)
        self.page = 0 if state.get("finished") else min(state.get("page", 0), len(self.sizes) - 1)
        self.library.update(self.book, count=len(self.sizes), opened=now(), finished=None, hidden=None, page=self.page)
        self.turned = time.monotonic()
        self.pair()
        self.canvas.start()
        self.refresh()
        self.hiding.start(2500)
        self.hiding.setInterval(500)

    def page_loaded(self, page):
        if self.prefs["crop"] and page in self.canvas.shown and not self.strip:
            self.canvas.keep()   # margins are only known once the page has been seen
        self.canvas.show_pages()

    def close_book(self):
        self.closed = True
        self.words.end()
        self.text.end()
        self.hiding.stop()
        self.toasting.stop()
        self.thumbs.clear()
        if self.loader:
            self.thumbs.waitForDone(2000)
            self.loader.close()

    # ------------------------------------------------------------ moving
    @property
    def strip(self):
        return self.prefs["mode"] == "strip"

    @property
    def spread(self):
        return next((i for i, s in enumerate(self.spreads) if self.page in s), 0)

    @property
    def current(self):
        return self.spreads[self.spread] if self.spreads else []

    def pair(self):
        self.spreads = books.spreads(self.sizes, self.prefs["mode"] == "double", self.solo)

    def turn(self, delta):
        if not self.sizes:
            return
        if self.end.isVisible():
            if delta > 0:
                self.neighbour(1)
            else:
                self.end.hide()
            return
        if delta > 0:
            self._log(1 if self.strip else len(self.current))
        target = (self.page if self.strip else self.spread) + delta
        if target >= (len(self.sizes) if self.strip else len(self.spreads)):
            self.past_end()
        elif target >= 0:
            if delta > 0:
                self.canvas.remember()
            if not self.strip:
                self.canvas.animate(delta)
            self.go(target if self.strip else self.spreads[target][0], returning=delta < 0)

    def can_turn(self, delta):
        """Whether turning would show anything else."""
        if self.end.isVisible():
            return delta < 0 or self.library.neighbour(self.book, 1) is not None
        return bool(self.sizes) and (delta > 0 or self.spread > 0)

    def _log(self, pages):
        """Time counts up to three minutes a page: beyond that, the reader has left."""
        self.library.log(pages, min(time.monotonic() - self.turned, 180))
        self.turned = time.monotonic()

    @property
    def covered(self):
        """Something lies over the page, so the pointer is not on its words."""
        return self.panel is not None or self.end.isVisible()

    def past_end(self):
        self.words.close()
        self.library.update(self.book, finished=True)
        for child in self.end.findChildren(QWidget):
            child.deleteLater()
        if self.end.layout():
            QWidget().setLayout(self.end.layout())
        box = column(self.end, 14, (34, 28, 34, 28))
        after = self.library.neighbour(self.book, 1)
        box.addWidget(paper("The end", 24, theme.HEAVY))
        box.addWidget(paper(f"Next: {self.library.label(after)}" if after else "That was the last one you have.", 14, opacity=.7))
        row = QHBoxLayout()
        row.setSpacing(10)
        if after:
            row.addWidget(InkButton("Read Next", lambda: self.neighbour(1), on_ink=True))
        row.addWidget(InkButton("Library", self.window_.close_book, outlined=True, on_ink=True))
        box.addLayout(row)
        self.end.show()
        self.end.raise_()
        self.centre(self.end)

    def go(self, page, returning=False):
        if not self.sizes:
            return
        self.end.hide()
        self.words.close()
        self.text.clear()
        page = min(max(page, 0), len(self.sizes) - 1)
        self.page = page if self.strip else next((s[0] for s in self.spreads if page in s), page)
        self._record()
        self.canvas.start(returning)
        self.refresh()

    def scrolled(self, page, at_end):
        if page != self.page:
            if page > self.page:
                self._log(min(page - self.page, 3))
            self.page = page
            self._record()
            self.refresh()
        if at_end:
            self.library.update(self.book, finished=True)

    def _record(self):
        last = not self.strip and self.spread == len(self.spreads) - 1
        self.library.update(self.book, page=self.page, finished=True if last else None)

    def neighbour(self, offset):
        other = self.library.neighbour(self.book, offset)
        if other:
            self.window_.open(other)

    # ------------------------------------------------------------ view options
    def change(self, message, **values):
        self.prefs.update(values)
        self.library.set_prefs(self.book, self.prefs)
        self.zoom = 1.0
        self.words.close()
        self.pair()
        if not self.strip and self.current:
            self.page = self.current[0]
        self.canvas.start()
        self.refresh()
        self.say(message)

    def set_mode(self, mode):
        self.change({"single": "Single page", "double": "Two pages", "strip": "Long strip"}[mode], mode=mode)

    def toggle_direction(self):
        self.change("Left to right" if self.prefs["rtl"] else "Right to left", rtl=not self.prefs["rtl"])

    def toggle_fit(self):
        self.change("Fit page" if self.prefs["fit_width"] else "Fit width", fit_width=not self.prefs["fit_width"])

    def toggle_crop(self):
        if self.strip:
            return self.say("Crop works with pages, not strips")
        return self.change("Full pages" if self.prefs["crop"] else "Margins cropped", crop=not self.prefs["crop"])

    def shift_pairing(self):
        """Fixes misaligned spreads: makes the current first page stand alone, moving later pairs by one."""
        if self.prefs["mode"] != "double" or not self.current:
            return
        self.solo ^= {self.current[0]}
        self.pair()
        self.page = self.current[0]
        self.library.update(self.book, solo=sorted(self.solo))
        self.canvas.start()
        self.refresh()
        self.say("Page pairing shifted")

    def set_zoom(self, value, point=None):
        value = min(max(value, .4 if self.strip else 1.0), 5.0)
        if value != self.zoom:
            self.zoom = value
            self.canvas.keep(point)

    @property
    def bookmarked(self):
        return any(p in self.bookmarks for p in ([self.page] if self.strip else self.current))

    def toggle_bookmark(self):
        pages = [self.page] if self.strip else self.current
        on = not self.bookmarked
        self.bookmarks = sorted(self.bookmarks + [self.page]) if on else [b for b in self.bookmarks if b not in pages]
        self.library.update(self.book, bookmarks=self.bookmarks or None)
        self.refresh()
        self.say("Bookmarked" if on else "Bookmark removed")

    def use_as_cover(self, page):
        self.library.update(self.book, cover=page or None)
        self.say("Cover changed")

    def toggle_words(self):
        if self.words.offered:
            self.words.toggle()
            self.refresh()
            self.say("Rest the pointer on a word" if self.words.active else "Word lookup off")

    def toggle_text(self):
        self.text.toggle()
        self.refresh()

    def copy(self, pages=None):
        """The pages as one image, at full size: handy for tools that read text from the clipboard."""
        pages = pages or ([self.page] if self.strip else self.current)
        images = [self.loader.images[p] for p in pages if p in self.loader.images] if self.loader else []
        if not images:
            return
        if self.prefs["rtl"]:
            images.reverse()
        h = max(i.height() for i in images)
        widths = [round(i.width() * h / i.height()) for i in images]
        out = QImage(sum(widths), h, QImage.Format.Format_RGB888)
        p, x = QPainter(out), 0
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for image, w in zip(images, widths):
            p.drawImage(QRect(x, 0, w, h), image)
            x += w
        p.end()
        QGuiApplication.clipboard().setImage(out)
        self.say("Pages copied" if len(images) > 1 else "Page copied")

    # ------------------------------------------------------------ panels
    def open_panel(self, name, panel, fills=False):
        self.close_panel()
        self.words.close()
        panel.setParent(self)
        self.panel, panel.name_, panel.fills = panel, name, fills
        self.centre(panel)
        panel.show()
        panel.raise_()

    def close_panel(self):
        if self.panel:
            self.panel.hide()
            self.panel.deleteLater()
            self.panel = None
            self.canvas.setFocus()

    def toggle_panel(self, name):
        """True when it was open, and now isn't."""
        was = self.panel is not None and self.panel.name_ == name
        self.close_panel()
        return was

    def show_help(self):
        if self.toggle_panel("help"):
            return
        panel = Panel()
        box = column(panel, 16, (28, 24, 28, 24))
        box.addWidget(paper("Shortcuts", 16, theme.HEAVY))
        row = QHBoxLayout()
        row.setSpacing(44)
        columns = [list(c) for c in SHORTCUTS]
        if self.words.connected:
            columns[1] += [("U", "Look up words under the pointer"), ("A", "Add the word to Anki")]
        for rows in columns:
            grid = QGridLayout()
            grid.setHorizontalSpacing(20)
            grid.setVerticalSpacing(9)
            for i, (key, what) in enumerate(rows):
                grid.addWidget(paper(key, 13, theme.SEMI), i, 0)
                grid.addWidget(paper(what, 13, opacity=.65), i, 1)
            grid.setRowStretch(len(rows), 1)
            row.addLayout(grid)
        box.addLayout(row)
        box.addWidget(InkButton("Close", self.close_panel, outlined=True, on_ink=True))
        self.open_panel("help", panel)

    def show_pages(self):
        if self.toggle_panel("pages") or not self.sizes:
            return
        panel = Panel()
        box = column(panel, 14, (24, 20, 14, 14))
        head = QHBoxLayout()
        head.addWidget(paper("All pages", 16, theme.HEAVY))
        head.addStretch()
        head.addWidget(IconButton("close", "Close (Esc)", self.close_panel, on_ink=True))
        box.addLayout(head)
        scroll, holder = QScrollArea(widgetResizable=True), QWidget()
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: #17161A; border: none; } QScrollBar::handle:vertical { background: #8a867e; }")
        flow = Flow(110, 14, 14)
        flow.setContentsMargins(0, 0, 0, 0)
        for page in range(len(self.sizes)):
            flow.addWidget(Thumb(self, page))
        holder.setLayout(flow)
        scroll.setWidget(holder)
        box.addWidget(scroll)
        self.open_panel("pages", panel, fills=True)
        QTimer.singleShot(0, lambda: scroll.ensureWidgetVisible(flow.itemAt(self.page).widget(), 0, 200))

    def ask_page(self):
        if self.sizes:
            page, ok = QInputDialog.getInt(self, "Go to Page", f"Page, from 1 to {len(self.sizes)}:", self.page + 1, 1, len(self.sizes))
            if ok:
                self.go(page - 1)

    # ------------------------------------------------------------ keyboard
    def escape(self):
        if self.panel:
            self.close_panel()
        elif self.words.shown:
            self.words.close()
        elif self.text.clear():
            pass
        elif self.end.isVisible():
            self.end.hide()
        elif self.window_.isFullScreen():
            self.window_.toggle_full_screen()
        else:
            self.window_.close_book()

    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        if modifier := {KEY.Key_Shift: "shift", KEY.Key_Control: "ctrl", KEY.Key_Alt: "alt"}.get(key):
            self.words.pressed(modifier)
            return event.ignore()
        if key == KEY.Key_Escape:
            return self.escape()
        if key == KEY.Key_Backspace:
            return self.window_.close_book()
        if not self.sizes or mods & Qt.KeyboardModifier.AltModifier:
            return event.ignore()
        if ctrl:
            text_ = self.text
            copy = (lambda: text_.copy_pages([self.page] if self.strip else self.current)) if mods & Qt.KeyboardModifier.ShiftModifier else (
                text_.copy_selected if text_.chosen else self.copy)
            action = {KEY.Key_C: copy, KEY.Key_Plus: lambda: self.set_zoom(self.zoom * 1.25), KEY.Key_Equal: lambda: self.set_zoom(self.zoom * 1.25),
                      KEY.Key_Minus: lambda: self.set_zoom(self.zoom / 1.25), KEY.Key_0: lambda: self.set_zoom(1.0)}.get(key)
            return action() if action else event.ignore()
        if self.panel and self.panel.name_ == "pages" and key not in (KEY.Key_T, KEY.Key_B):
            return event.ignore()
        forward = 1 if self.strip or not self.prefs["rtl"] else -1
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        action = {
            KEY.Key_Left: lambda: self.turn(-forward), KEY.Key_Right: lambda: self.turn(forward), KEY.Key_Down: lambda: self.canvas.step(1, .25),
            KEY.Key_Up: lambda: self.canvas.step(-1, .25), KEY.Key_Space: lambda: self.canvas.step(-1 if shift else 1, .85),
            KEY.Key_PageDown: lambda: self.canvas.step(1, .85), KEY.Key_Return: lambda: self.canvas.step(1, .85), KEY.Key_PageUp: lambda: self.canvas.step(-1, .85),
            KEY.Key_Home: lambda: self.go(0), KEY.Key_End: lambda: self.go(len(self.sizes) - 1), KEY.Key_F: self.window_.toggle_full_screen,
            KEY.Key_D: lambda: self.set_mode("single" if self.prefs["mode"] == "double" else "double"), KEY.Key_V: lambda: self.set_mode("double" if self.strip else "strip"),
            KEY.Key_R: self.toggle_direction, KEY.Key_W: self.toggle_fit, KEY.Key_S: self.shift_pairing, KEY.Key_N: lambda: self.neighbour(1),
            KEY.Key_P: lambda: self.neighbour(-1), KEY.Key_H: self.show_help, KEY.Key_Question: self.show_help, KEY.Key_T: self.show_pages, KEY.Key_G: self.ask_page,
            KEY.Key_B: self.toggle_bookmark, KEY.Key_C: self.toggle_crop, KEY.Key_U: self.toggle_words, KEY.Key_L: self.toggle_text, KEY.Key_A: self.words.add,
            KEY.Key_Plus: lambda: self.set_zoom(self.zoom * 1.25), KEY.Key_Equal: lambda: self.set_zoom(self.zoom * 1.25),
            KEY.Key_Minus: lambda: self.set_zoom(self.zoom / 1.25), KEY.Key_Z: lambda: self.set_zoom(1.0), KEY.Key_0: lambda: self.set_zoom(1.0)}.get(key)
        return action() if action else event.ignore()


__all__ = ["Reader", "text", "QVBoxLayout", "QPoint"]
