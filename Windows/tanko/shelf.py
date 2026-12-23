"""The library: every series, artist and folder, a page for each work, and search."""
import os
import subprocess
import sys

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QThreadPool, QTimer
from PySide6.QtGui import QAction, QActionGroup, QImage, QPixmap, QPixmapCache
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLayout, QLineEdit, QMenu, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from . import archive, books, metadata, names, theme
from .library import inside, run
from .theme import RED, Clickable, Heading, IconButton, InkButton, LinkButton, Painter, Tab, Wordmark, draw_icon, faded, font, line, slanted

TILE, GAP, MARGIN, RATIO = 146, 26, 32, 1.45
ALIGN = Qt.AlignmentFlag


def to_qimage(image):
    return QImage(image.tobytes(), image.width, image.height, image.width * 3, QImage.Format.Format_RGB888).copy()


class Covers:
    """Small covers, made once in the background and kept on disk."""

    def __init__(self, library):
        self.library, self.waiting, self.failed, self.pool = library, {}, set(), QThreadPool()
        self.pool.setMaxThreadCount(3)
        QPixmapCache.setCacheLimit(120_000)

    def get(self, book, widget):
        file, page = self.library.cover_file(book)
        pixmap = QPixmap()
        if QPixmapCache.find(str(file), pixmap):
            return pixmap
        if str(file) not in self.failed:
            if str(file) not in self.waiting:
                self.waiting[str(file)] = []
                run(lambda: self._make(book, file, page), lambda image: self._ready(str(file), image), self.pool)
            self.waiting[str(file)].append(widget)
        return None

    @staticmethod
    def _make(book, file, page):
        if not file.exists():
            try:
                image = books.cover(book.id, page, 520)
            except (books.BookError, archive.Unreadable, OSError):   # the reader says why when it is opened
                image = None
            if image is None:
                return None
            file.parent.mkdir(exist_ok=True)
            part = file.with_suffix(f".{os.getpid()}.part")
            image.save(part, "JPEG", quality=88)
            os.replace(part, file)
        return QImage(str(file))

    def _ready(self, key, image):
        if image is None or image.isNull():
            self.failed.add(key)
        else:
            QPixmapCache.insert(key, QPixmap.fromImage(image))
        for widget in self.waiting.pop(key, []):
            try:
                widget.update()
            except RuntimeError:   # the tile is gone
                pass

    def clear(self):
        QPixmapCache.clear()
        self.failed.clear()
        folder = self.library.probe_file.parent / "Covers"
        if folder.is_dir():
            for file in folder.glob("*.jpg"):
                file.unlink(missing_ok=True)


class Flow(QLayout):
    """Tiles in as many columns as fit, or (tile 0) things one after another, wrapped."""

    def __init__(self, tile=TILE, gap=GAP, row=30):
        super().__init__()
        self.items, self.tile, self.gap, self.row = [], tile, gap, row

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        return QSize(self.tile or 100, 30)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, True)

    def _arrange(self, rect, place):
        x, y, tall = rect.x(), rect.y(), 0
        columns = max(1, (rect.width() + self.gap) // (self.tile + self.gap)) if self.tile else 0
        width = min(176, (rect.width() - self.gap * (columns - 1)) // columns) if columns else 0
        for item in self.items:
            size = QSize(width, item.widget().heightForWidth(width)) if columns else item.sizeHint()
            if x > rect.x() and x + size.width() > rect.right() + 1:
                x, y, tall = rect.x(), y + tall + self.row, 0
            if place:
                item.setGeometry(QRect(QPoint(x, y), size))
            x, tall = x + size.width() + self.gap, max(tall, size.height())
        return y + tall - rect.y()


class Tile(Clickable):
    def __init__(self, shelf, book, title, note, action, menu, stack=False, progress=None, read=False, star=False):
        super().__init__(title, action)
        self.setAccessibleName(f"{title}, {note}")
        self.shelf, self.book, self.note, self.menu, self.stack, self.progress, self.read, self.star = shelf, book, note, menu, stack, progress, read, star
        policy = QSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def heightForWidth(self, width):
        return round(width * RATIO) + 62

    def sizeHint(self):
        return QSize(TILE, self.heightForWidth(TILE))

    def contextMenuEvent(self, event):
        self.menu(self).exec(event.globalPos())

    def paintEvent(self, _):
        p, w = Painter(self), self.width()
        hot, h = self.underMouse() or self.hasFocus(), round(w * RATIO)
        edge = RED if hot else line()
        front = QRectF(1, 1, w - (7 if self.stack else 2), h - (7 if self.stack else 2))
        if self.stack:   # more volumes behind the first
            p.setPen(theme.QPen(edge, 1.5))
            p.setBrush(theme.background())
            p.drawRect(front.translated(5, 5))
        cover = self.shelf.covers.get(self.book, self)
        if cover:
            target, shape = front, cover.width() / cover.height()
            source = QRectF(cover.rect())
            want = target.width() / target.height()
            if shape > want:   # filled, never stretched; wide jackets show the front cover's side
                source.setWidth(cover.height() * want)
                if shape > 1.1 and self.shelf.library.info(self.book).left_to_right:
                    source.moveRight(cover.width())
                elif shape <= 1.1:
                    source.moveCenter(QRectF(cover.rect()).center())
            else:
                source.setHeight(cover.width() / want)
            p.drawPixmap(target, cover, source)
        else:   # three empty panels, like the icon
            p.fillRect(front, theme.background())
            r, faint = front, line(.28)
            p.setPen(theme.QPen(faint, 5))
            p.drawLine(r.left(), r.top() + r.height() * .55, r.right(), r.top() + r.height() * .47)
            p.drawLine(r.left() + r.width() * .48, r.top() + r.height() * .51, r.left() + r.width() * .38, r.bottom())
        p.setPen(theme.QPen(edge, 2 if hot else 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(front)
        if self.progress and not self.read:
            bar = QRectF(front.left(), front.bottom() - 4, front.width(), 5)
            p.fillRect(bar, theme.PAPER)
            p.fillRect(QRectF(bar.left(), bar.top(), bar.width() * self.progress, 5), RED)
        if self.read:    # 読了, "finished reading"
            p.save()
            p.translate(front.right() - 15, front.top() + 24)
            p.rotate(4)
            p.fillRect(QRectF(-11, -19, 22, 38), RED)
            seal = font(13, theme.BOLD)
            p.write("読", QRectF(-11, -18, 22, 18), seal, theme.QColor("white"), ALIGN.AlignCenter, elide=False)
            p.write("了", QRectF(-11, -1, 22, 18), seal, theme.QColor("white"), ALIGN.AlignCenter, elide=False)
            p.restore()
        if self.star:
            draw_icon(p, "star", RED, QRectF(front.left() + 5, front.top() + 5, 20, 20), 20, True)
        p.write(self.name, QRectF(1, h + 8, w - 2, 18), font(13, theme.BOLD), RED if hot else line())
        p.write(self.note, QRectF(1, h + 27, w - 2, 17), font(11.5), line(.62))


class ContinuePanel(Clickable):
    def __init__(self, shelf, book):
        super().__init__(shelf.library.title(book), lambda: shelf.window_.open(book))
        self.shelf, self.book = shelf, book
        self.setFixedHeight(200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def contextMenuEvent(self, event):
        self.shelf.book_menu(self.book)(self).exec(event.globalPos())

    def paintEvent(self, _):
        p, library, hot = Painter(self), self.shelf.library, self.underMouse() or self.hasFocus()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        split = r.width() * .66
        lean = r.height() * theme.LEAN
        p.shape(theme.QPolygonF([r.topLeft(), theme.QPointF(split + lean / 2, r.top()), theme.QPointF(split - lean / 2, r.bottom()), r.bottomLeft()]), None, line(), 2)
        side = theme.QPolygonF([theme.QPointF(split + 9 + lean / 2, r.top()), r.topRight(), r.bottomRight(), theme.QPointF(split + 9 - lean / 2, r.bottom())])
        p.shape(side, RED)
        cover = self.shelf.covers.get(self.book, self)
        if cover:
            p.save()
            clip = theme.QPainterPath()
            clip.addPolygon(side)
            p.setClipPath(clip)
            area = side.boundingRect()
            height = area.height() - 26
            width = height * min(cover.width() / cover.height(), 1.5)
            source = QRectF(0, 0, cover.height() * width / height, cover.height())
            target = QRectF(area.center().x() - width / 2, area.top() + 13, width, height)
            p.drawPixmap(target, cover, source)
            p.setPen(theme.QPen(theme.INK, 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(target)
            p.restore()
        p.shape(side, None, line(), 2)
        state, width = library.state(self.book), split - 60
        started = library.started(self.book)
        p.write("Continue reading" if started else "Next to read", QRectF(24, 22, width, 18), font(12), line(.62))
        p.write(library.work(self.book).title, QRectF(24, 42, width, 36), font(26, theme.HEAVY), RED if hot else line())
        p.write(library.label(self.book), QRectF(24, 80, width, 20), font(14), line(.8))
        if started:
            p.write(f"Page {state.get('page', 0) + 1} of {state.get('count', 0)}", QRectF(24, r.bottom() - 48, width, 18), font(12, theme.SEMI), line())
            p.fillRect(QRectF(24, r.bottom() - 24, width, 4), line(.16))
            p.fillRect(QRectF(24, r.bottom() - 24, width * library.progress(self.book), 4), RED)


class Empty(QWidget):
    """The icon itself, drawn large: three empty panels waiting for a story."""

    def __init__(self, add):
        super().__init__()
        box = QVBoxLayout(self)
        box.addStretch(3)
        box.addSpacing(210)
        for text, f, color in [("Drop your manga here", font(24, theme.HEAVY), line()),
                               ("Folders of images, CBZ, CBR, CB7, ZIP, RAR, 7Z, PDF or EPUB.\nYour files stay where they are.", font(14), line(.62))]:
            label = QLabel(text, alignment=ALIGN.AlignCenter)
            label.setFont(f)
            label.setStyleSheet(f"color: {theme.css(color)}")
            box.addWidget(label)
            box.addSpacing(8)
        box.addSpacing(10)
        box.addWidget(InkButton("Choose Folder…", add), alignment=ALIGN.AlignHCenter)
        box.addStretch(4)

    def paintEvent(self, _):
        p, w, h = Painter(self), 250, 190
        top = self.layout().itemAt(2).widget().y() - h - 22
        p.translate((self.width() - w) / 2, top)
        for points, fill in [([(0, 0), (w, 0), (w, h * .42), (0, h * .55)], None), ([(0, h * .62), (w * .5, h * .56), (w * .42, h), (0, h)], None),
                             ([(w * .56, h * .553), (w, h * .49), (w, h), (w * .48, h)], RED)]:
            p.shape(theme.QPolygonF([theme.QPointF(*q) for q in points]), fill, line(), 4)


def column(widget=None, spacing=0, margins=(0, 0, 0, 0)):
    box = QVBoxLayout(widget)
    box.setSpacing(spacing)
    box.setContentsMargins(*margins)
    return box


def text(content, size=13, weight=theme.QFont.Weight.Normal, opacity=1.0, wrap=True):
    label = QLabel(content, wordWrap=wrap, textFormat=Qt.TextFormat.PlainText)
    label.setFont(font(size, weight))
    label.setStyleSheet(f"color: {theme.css(line(opacity))}")
    return label


class Shelf(QWidget):
    def __init__(self, window, library):
        super().__init__()
        self.window_, self.library, self.covers = window, library, Covers(library)
        self.path, self.edition_id, self.places = [], None, {}
        self.setObjectName("page")
        box = column(self)
        header = QHBoxLayout()
        header.setContentsMargins(MARGIN, 14, MARGIN, 12)
        header.setSpacing(14)
        self.search = QLineEdit(placeholderText="Series, artist, volume", clearButtonEnabled=True)
        self.search.setFixedWidth(240)
        self.search.setFont(font(13))
        self.typing = QTimer(self, singleShot=True, interval=120)
        self.typing.timeout.connect(self.searched)
        self.search.textChanged.connect(lambda _: self.typing.start())
        self.busy = text("Looking for books…", 12, opacity=.62)
        header.addWidget(Wordmark(self.home))
        header.addWidget(self.busy)
        header.addStretch()
        header.addWidget(self.search)
        header.addWidget(InkButton("Add", window.add_folder, "Add a folder of manga", icon="plus"))
        self.more = IconButton("dots", "Library options", self.options)
        header.addWidget(self.more)
        self.leave = InkButton("Exit Full Screen", window.toggle_full_screen, "Exit full screen (Esc)", outlined=True)
        header.addWidget(self.leave)
        box.addLayout(header)
        self.problems = QWidget()
        column(self.problems, 0, (MARGIN, 0, MARGIN, 6))
        box.addWidget(self.problems)
        self.scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame, horizontalScrollBarPolicy=Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.addWidget(self.scroll, 1)
        self.later = QTimer(self, singleShot=True, interval=0)
        self.later.timeout.connect(self.rebuild)
        library.changed.connect(self.refresh)
        library.scan_state.connect(self.refresh)
        self.rebuild()

    # ------------------------------------------------------------ moving around
    def refresh(self):
        if self.isVisible() or not self.scroll.widget():
            self.later.start()

    def showEvent(self, event):
        super().showEvent(event)
        self.later.start()

    def _go(self, change):
        if self.scroll.widget():
            self.places[len(self.path)] = self.scroll.verticalScrollBar().value()
        change()
        self.rebuild(self.places.get(len(self.path), 0))

    def show_(self, kind, value):
        def change():
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.path.append((kind, value))
            self.places[len(self.path)], self.edition_id = 0, None
        self._go(change)

    def back(self):
        if self.path:
            self._go(self.path.pop)
            return True
        if self.search.text():
            self.search.clear()
            return True
        return False

    def home(self):
        self.path = []
        self.search.clear()
        self.rebuild(0)

    def searched(self):
        if self.search.text():
            self.path = []
        self.rebuild(0)

    # ------------------------------------------------------------ building
    def rebuild(self, place=None):
        place = self.scroll.verticalScrollBar().value() if place is None and self.scroll.widget() else place or 0
        library = self.library
        self.busy.setVisible(library.scanning and not library.scanned)
        self.leave.setVisible(self.window_.isFullScreen())
        self.search.setVisible(bool(library.books))
        problems = self.problems.layout()
        while problems.count():
            problems.takeAt(0).widget().deleteLater()
        for folder in library.problems:
            problems.addWidget(self.problem(folder))
        self.problems.setVisible(bool(library.problems))
        page = QWidget(objectName="page")
        if not library.books:
            box = column(page)
            if library.scanned and not library.problems:
                box.addWidget(Empty(self.window_.add_folder))
        else:
            box = column(page, 34, (MARGIN, 18, MARGIN, 40))
            query = self.search.text().strip()
            if query and not self.path:
                self.results(box, query)
            elif self.path:
                self.route(box, *self.path[-1])
            else:
                self.overview(box)
            box.addStretch(1)
        self.scroll.setWidget(page)
        page.show()
        page.layout().activate()
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(place))

    def problem(self, folder):
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 4, 0, 4)
        box.addWidget(text(f"{folder} can’t be found. Its books and your progress are remembered.", 13), 1)

        def locate():
            new = QFileDialog.getExistingDirectory(self, "Where is this folder now?")
            if new:
                self.library.relocate(folder, os.path.abspath(new))
        box.addWidget(InkButton("Locate…", locate, outlined=True))
        box.addWidget(InkButton("Remove", lambda: self.library.remove_folder(folder), outlined=True))
        return row

    def grid(self, tiles):
        holder = QWidget()
        flow = Flow()
        flow.setContentsMargins(0, 0, 0, 0)
        for tile in tiles:
            flow.addWidget(tile)
        holder.setLayout(flow)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        holder.setSizePolicy(policy)
        return holder

    def section(self, box, title, tiles, note="", action=None):
        inner = column(spacing=16)
        inner.addWidget(Heading(title, note, action))
        inner.addWidget(self.grid(tiles))
        box.addLayout(inner)

    def work_tile(self, work, only=None):
        library, edition = self.library, self.library.current_edition(work)
        chosen = [b for b in edition.books if only is None or b in only] or only or work.books
        front = next((b for b in chosen if library.state(b).get("cover")), chosen[0])
        count = max(map(library.volume_count, work.editions)) if only is None else len(only)
        read = max(map(library.read_count, work.editions))
        languages = [(e.language or "").upper() for e in work.editions]
        single = len(work.books) == 1
        note = library.label(work.books[0]) if single and library.label(work.books[0]) != work.title else f"{count} volume{'' if count == 1 else 's'}"
        if len(languages) > 1:
            note += " · " + " + ".join(dict.fromkeys(filter(None, languages)))
        elif 0 < read < count:
            note += f" · {read} read"
        progress = library.progress(work.books[0]) if single and library.started(work.books[0]) else read / count if read and not single else None
        return Tile(self, front, work.title, note, lambda: self.show_("work", work.id), self.work_menu(work), len(chosen) > 1, progress,
                    library.status(work) == "Finished", library.is_favourite(work))

    def book_tile(self, book, full=False):
        library = self.library
        state, label = library.state(book), library.label(book)
        info = library.info(book)
        if state.get("opened") and not state.get("finished"):
            note = f"Page {state.get('page', 0) + 1} of {state.get('count', 0)}"
        elif info.subtitle and info.subtitle not in label:
            note = info.subtitle
        else:
            note = f"{info.pages} pages" if info.pages else ""
        return Tile(self, book, library.work(book).title if full else label, f"{label} · {note}" if full and note else label if full else note,
                    lambda: self.window_.open(book), self.book_menu(book), progress=library.progress(book) if library.started(book) else None,
                    read=state.get("finished", False))

    # ------------------------------------------------------------ pages
    def overview(self, box):
        library = self.library
        current = library.continue_reading()
        if current:
            box.addWidget(ContinuePanel(self, current[0]))
            if current[1:]:
                self.section(box, "Also reading", [self.book_tile(b, True) for b in current[1:7]])
        if library.catalog.suggestions:
            self.suggestion(box, library.catalog.suggestions[0])
        inner = column(spacing=20)
        bar = QHBoxLayout()
        bar.setSpacing(0)
        for name in ("Series", "Artists", "Folders"):
            bar.addWidget(Tab(name, library["grouping"] == name, lambda n=name: library.set("grouping", n)))
        bar.addStretch()
        for setting, choices, tip in [("filter", ["Everything", "Unread", "Reading", "Finished", "Favourites"], "Choose what to show"),
                                      ("sorting", ["Title", "Artist", "Recently Read", "Recently Added", "Number of Volumes"], "Sort order")]:
            button = LinkButton("Filter" if library[setting] == "Everything" else library[setting], lambda: None, tip, 13, underline=False, icon="down")
            button.clicked.connect(lambda _=0, b=button, s=setting, c=choices: self.choose(b, s, c))
            bar.addWidget(button)
            bar.addSpacing(18)
        inner.addLayout(bar)
        found = self.visible_works()
        if not found:
            inner.addWidget(text("Nothing here with this filter.", opacity=.62))
        elif library["grouping"] == "Series":
            inner.addWidget(self.grid([self.work_tile(w) for w in found]))
        else:
            sections = self.by_artist(found) if library["grouping"] == "Artists" else self.by_folder((), found)
            self.sections(inner, sections)
        box.addLayout(inner)

    def sections(self, box, sections):
        for i, (title, note, action, tiles) in enumerate(sections):
            if i:
                box.addSpacing(36)   # room enough to see at a glance where the next one starts
            self.section(box, title, [self.work_tile(*t) for t in tiles], note, action)

    def choose(self, button, setting, choices):
        menu = QMenu(self)
        group = QActionGroup(menu)
        for choice in choices:
            action = group.addAction(QAction(choice, menu, checkable=True, checked=self.library[setting] == choice))
            action.triggered.connect(lambda _, c=choice: self.library.set(setting, c))
            menu.addAction(action)
        menu.exec(button.mapToGlobal(QPoint(0, button.height() + 4)))

    def visible_works(self):
        library, wanted = self.library, self.library["filter"]
        found = [w for w in library.catalog.works if wanted == "Everything" or
                 (library.is_favourite(w) if wanted == "Favourites" else library.status(w) == wanted)]
        added = library.saved["added"]
        key = {"Artist": lambda w: w.artists[0].lower() if w.artists else "\uffff", "Recently Read": lambda w: -library.last_read(w),
               "Recently Added": lambda w: -round(max(added.get(b.id, 0) for b in w.books) / 60),
               "Number of Volumes": lambda w: -max(map(library.volume_count, w.editions))}.get(library["sorting"])
        return sorted(found, key=key) if key else found

    def by_artist(self, found):
        order = {}
        for w in found:
            for artist in w.artists or [""]:
                order.setdefault(artist, []).append((w,))
        return [(a or "Unknown artist", books_note(a), (lambda a=a: self.show_("artist", a)) if a else None, order[a])
                for a in sorted(order, key=lambda a: (not a, names.natural(a)))]

    def by_folder(self, base, found):
        """Sections for the folders directly inside `base` (library folder first, then folder names)."""
        sections = {}
        for w in found:
            mine = {}
            for b in w.books:
                place = (b.root, *b.folders)
                if place[:len(base)] == base:
                    # At the top, a single library folder is skipped: its subfolders are what matters.
                    mine.setdefault(place[:len(base) + 1 if base else 2], []).append(b)
            for place, own in mine.items():
                sections.setdefault(place, []).append((w, own))
        out = []
        for place in sorted(sections, key=lambda p: names.natural("/".join(p))):
            tiles, own = sections[place], len(place) == max(len(base), 1)
            deeper = not own and len(tiles) > 1 and any(len(b.folders) + 1 > len(place) for _, found_ in tiles for b in found_)
            note = os.path.basename(place[0]) if len(self.library.saved["folders"]) > 1 and len(place) == 2 else ""
            title = "In this folder" if own and base else place[-1] if len(place) > 1 else os.path.basename(place[0]) or place[0]
            out.append((title, note, (lambda p=place: self.show_("folder", p)) if deeper else None, tiles))
        return out

    def header(self, box, title, notes=()):
        inner = column(spacing=5)
        inner.addWidget(LinkButton("Library" if len(self.path) < 2 else "Back", self.back, size=13, underline=False, icon="back"))
        inner.addSpacing(8)
        inner.addWidget(text(title, 34, theme.HEAVY))
        for note in filter(None, notes):
            inner.addWidget(note if isinstance(note, QWidget) else text(note, 14, opacity=.62))
        box.addLayout(inner)

    def route(self, box, kind, value):
        library = self.library
        if kind == "artist":
            found = [w for w in library.catalog.works if value in w.artists]
            self.header(box, value, [books_note(value), f"{len(found)} series"])
            box.addWidget(self.grid([self.work_tile(w) for w in found]))
        elif kind == "folder":
            self.header(box, value[-1], [os.path.join(*value[:-1])])
            sections, place = self.by_folder(value, library.catalog.works), value
            while len(sections) == 1 and sections[0][2] and len(place) < 30:   # skips folders holding only one other folder
                place = (*place, sections[0][0])
                sections = self.by_folder(place, library.catalog.works)
            inner = column(spacing=20)
            self.sections(inner, sections)
            box.addLayout(inner)
        else:
            work = library.work_with(value)
            if work is None:
                self.path.pop()
                return self.overview(box)
            self.work_page(box, work)
        return None

    def work_page(self, box, work):
        library = self.library
        edition = next((e for e in work.editions if e.id == self.edition_id), None) or library.current_edition(work)
        seen, others = {names.key(work.title)}, []
        for t in work.other_titles:
            if names.key(t) not in seen:
                seen.add(names.key(t))
                others.append(t)
        artists = QWidget()
        flow = Flow(0, 16, 4)
        flow.setContentsMargins(0, 2, 0, 2)
        for a in work.artists:
            flow.addWidget(LinkButton(f"{a}  {books_note(a)}".strip(), lambda a=a: self.show_("artist", a)))
        artists.setLayout(flow)
        artists.setFixedHeight(28)
        count, read = library.volume_count(edition), library.read_count(edition)
        pages = sum(library.info(b).pages or 0 for b in edition.books)
        self.header(box, work.title, ["  ·  ".join(others), artists if work.artists else None, " · ".join(
            [f"{count} volume{'' if count == 1 else 's'}"] + ([f"{pages:,} pages"] if pages else []) + ([f"{read} read"] if read else []))])
        actions = QHBoxLayout()
        actions.setSpacing(12)
        following = library.next_to_read(edition)
        actions.addWidget(InkButton(("Continue " if library.started(following) else "Read ") + inside(library.label(following)), lambda: self.window_.open(following)))
        star = IconButton("star", "Favourite", lambda: library.toggle_favourite(work))
        star.set(filled=library.is_favourite(work))
        actions.addWidget(star)
        actions.addWidget(IconButton("pencil", "Edit title, artists and language", lambda: self.window_.edit(work)))
        more = IconButton("dots", "More", lambda: self.work_menu(work)(more).exec(more.mapToGlobal(QPoint(0, 28))))
        actions.addWidget(more)
        actions.addStretch()
        box.addLayout(actions)
        if len(work.editions) > 1:
            tabs = QHBoxLayout()
            tabs.setSpacing(0)

            def pick(e):
                self.edition_id = e.id
                self.rebuild()
            for e in work.editions:
                tabs.addWidget(Tab(e.name or "Unknown language", e is edition, lambda e=e: pick(e)))
            tabs.addStretch()
            box.addLayout(tabs)
        if edition.missing:
            box.addWidget(text(f"Missing volume{'' if len(edition.missing) == 1 else 's'} {metadata.ranges(edition.missing)}", opacity=.62))
        box.addWidget(self.grid([self.book_tile(b) for b in edition.books]))
        also = [w for w in library.catalog.works if w is not work and set(w.artists) & set(work.artists)]
        if also:
            self.section(box, "Also by " + " and ".join(work.artists[:2]), [self.work_tile(w) for w in also])

    def suggestion(self, box, found):
        library = self.library
        a, b = library.work_with(found[0]), library.work_with(found[1])
        if not a or not b:
            return
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(text(f"Are “{a.title}” and “{b.title}” the same work? {found[2]}.", 13), 1)
        row.addWidget(InkButton("Combine", lambda: library.combine(a, b)))
        row.addWidget(InkButton("Keep Apart", lambda: library.keep_apart(a, b), outlined=True))
        box.addLayout(row)

    def results(self, box, query):
        library = self.library

        def find(typos):
            all_, split = library.catalog.works, query.split()
            artists = sorted({a for w in all_ for a in w.artists if names.matches(query, [a, books_note(a)], typos)})
            series = [w for w in all_ if names.matches(query, w.search, typos)]
            volumes = []
            try:
                number = float(split[-1]) if len(split) > 1 else None   # "berserk 12"
            except ValueError:
                number = None
            for w in (w for w in all_ if len(w.books) > 1):
                named = number is not None and names.matches(" ".join(split[:-1]), w.search, typos)
                volumes += [b for b in w.books if (named and library.info(b).volume == number) or
                            (len(query) >= 3 and library.info(b).subtitle and names.matches(query, [library.info(b).subtitle], False))]
            return artists, series, volumes
        found = find(False)
        artists, series, volumes = found if any(found) else find(True)
        if artists:
            inner = column(spacing=14)
            inner.addWidget(Heading("Artists"))
            holder, flow = QWidget(), Flow(0, 10, 10)
            flow.setContentsMargins(0, 0, 0, 0)
            for a in artists:
                flow.addWidget(InkButton(f"{a}  {books_note(a)}".strip(), lambda a=a: self.show_("artist", a), outlined=True))
            holder.setLayout(flow)
            inner.addWidget(holder)
            box.addLayout(inner)
        if series:
            self.section(box, "Series", [self.work_tile(w) for w in series])
        if volumes:
            self.section(box, "Volumes", [self.book_tile(b, True) for b in volumes[:60]])
        if not (artists or series or volumes):
            box.addWidget(text(f"No matches for “{query}”", opacity=.62))

    # ------------------------------------------------------------ menus
    def options(self):
        menu = QMenu(self)
        menu.addAction("Add Files…", self.window_.add_files)
        menu.addAction("Refresh\tF5", self.library.rescan)
        if self.library.saved["folders"]:
            remove = menu.addMenu("Remove Folder")
            for folder in self.library.saved["folders"]:
                remove.addAction(folder.replace("&", "&&"), lambda f=folder: self.library.remove_folder(f))
        menu.addSeparator()
        menu.addAction("Duplicates…", self.window_.duplicates)
        menu.addAction("Reading Statistics…", self.window_.statistics)
        menu.addSeparator()
        menu.addAction("Settings…", self.window_.settings)
        menu.addAction("About Tankō", self.window_.about)
        menu.exec(self.more.mapToGlobal(QPoint(-120, self.more.height() + 4)))

    def book_menu(self, book):
        def build(widget):
            menu, library, state = QMenu(widget), self.library, self.library.state(book)
            menu.addAction("Read", lambda: self.window_.open(book))
            menu.addAction("Mark as Unread" if state.get("finished") else "Mark as Read", lambda: library.mark_read([book], not state.get("finished")))
            if library.started(book) and not state.get("hidden"):
                menu.addAction("Remove from Continue Reading", lambda: library.update(book, quiet=False, hidden=True))
            if state.get("cover"):
                menu.addAction("Use First Page as Cover", lambda: library.update(book, quiet=False, cover=None))
            menu.addSeparator()
            menu.addAction("Go to Series", lambda: self.show_("work", library.work(book).id))
            menu.addAction("Show in Folder", lambda: reveal(book.id))
            if book.id in library.saved["files"]:
                menu.addAction("Remove from Library", lambda: library.remove_file(book))
            return menu
        return build

    def work_menu(self, work):
        def build(widget):
            menu, library = QMenu(widget), self.library
            following = library.next_to_read(library.current_edition(work))
            menu.addAction(("Continue " if library.started(following) else "Read ") + inside(library.label(following)).replace("&", "&&"), lambda: self.window_.open(following))
            menu.addAction("Remove from Favourites" if library.is_favourite(work) else "Add to Favourites", lambda: library.toggle_favourite(work))
            menu.addAction("Mark All as Read", lambda: library.mark_read(work.books, True))
            menu.addAction("Mark All as Unread", lambda: library.mark_read(work.books, False))
            menu.addSeparator()
            menu.addAction("Edit Info…", lambda: self.window_.edit(work))
            menu.addAction("Combine With…", lambda: self.combine(work))
            if len(work.groups) > 1:
                apart = menu.addMenu("Separate")
                for group in work.groups:
                    apart.addAction(library.group_name(group, work, library.catalog.infos).replace("&", "&&"), lambda g=group: library.separate(g, work))
            menu.addSeparator()
            menu.addAction("Show in Folder", lambda: reveal(work.books[0].id))
            return menu
        return build

    def combine(self, work):
        others = {w.title + (f" — {w.artists[0]}" if w.artists else ""): w for w in self.library.catalog.works if w is not work}
        if not others:
            return
        name, ok = QInputDialog.getItem(self, "Combine", f"“{work.title}” is the same work as:", list(others), 0, False)
        if ok:
            self.library.combine(work, others[name])


def books_note(artist):
    from .known import NATIVE
    return NATIVE.get(artist, "")


def reveal(path):
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{path}"')   # its own quoting rules: not a list
    else:
        subprocess.Popen(["open", "-R", path])


__all__ = ["Shelf", "reveal", "to_qimage", "text", "column", "faded", "slanted"]
