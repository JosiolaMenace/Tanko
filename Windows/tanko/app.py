"""The window, its dialogs, and starting up."""
import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QByteArray, QDate, QEvent, QLocale, QLockFile, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QMainWindow, QMessageBox, QScrollArea, QStackedWidget, QToolTip, QWidget

from . import __version__, books, metadata, theme
from .library import Library, home, now
from .reader import BACKDROPS, Reader
from .shelf import Shelf, column, reveal, text
from .theme import RED, Choice, Heading, InkButton, Painter, Switch, font, line
from .words import is_uyomi

HOME_PAGE = "https://github.com/JosiolaMenace/Tanko"


def resource(name):
    base = getattr(sys, "_MEIPASS", None)
    return str(Path(base) / name if base else Path(__file__).parents[1] / "packaging" / name)


class Window(QMainWindow):
    def __init__(self, library):
        super().__init__()
        self.library, self.reader, self.before_full = library, None, None
        self.setWindowTitle("Tankō")
        self.setMinimumSize(800, 520)
        self.setAcceptDrops(True)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.shelf = Shelf(self, library)
        self.stack.addWidget(self.shelf)
        if not self.restoreGeometry(QByteArray.fromBase64(library["geometry"].encode())):
            self.resize(1160, 820)
        for keys, action in [("F11", self.toggle_full_screen), ("F5", library.rescan), ("Ctrl+F", self.find), ("Ctrl+O", self.add_files),
                             ("Ctrl+,", self.settings), ("Ctrl+Q", self.close), ("Alt+Left", self.back), ("Ctrl+W", self.back)]:
            QShortcut(QKeySequence(keys), self, action)

    # ------------------------------------------------------------ books
    def open(self, book):
        if self.reader:
            self._end_reader()
        elif self.library["full_screen"] and not self.isFullScreen():
            self.toggle_full_screen()
        self.reader = Reader(self, self.library, book)
        self.stack.addWidget(self.reader)
        self.stack.setCurrentWidget(self.reader)
        self.reader.setFocus()
        self.reader.canvas.setFocusProxy(self.reader)
        self.setWindowTitle(self.reader.title)

    def _end_reader(self):
        old, self.reader = self.reader, None
        old.close_book()
        self.stack.removeWidget(old)
        old.deleteLater()

    def close_book(self):
        if self.reader:
            self._end_reader()
            self.stack.setCurrentWidget(self.shelf)
            self.setWindowTitle("Tankō")
            self.shelf.setFocus()
            self.shelf.rebuild()

    def back(self):
        if self.reader:
            self.close_book()
        else:
            self.shelf.back()

    def find(self):
        if not self.reader:
            self.shelf.search.setFocus()
            self.shelf.search.selectAll()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and not self.reader:
            if not self.shelf.back() and self.isFullScreen():
                self.toggle_full_screen()
        elif event.key() == Qt.Key.Key_Backspace and not self.reader:
            self.shelf.back()
        else:
            super().keyPressEvent(event)

    def toggle_full_screen(self):
        """An ordinary borderless window over the whole screen, so tools that draw over the screen still can."""
        if self.isFullScreen():
            self.showMaximized() if self.before_full else self.showNormal()
        else:
            self.before_full = self.isMaximized()
            self.showFullScreen()
        if self.reader:
            self.reader.refresh()
        else:
            self.shelf.later.start()

    def add(self, paths):
        book = self.library.add([p for p in paths if p])
        if book:
            self.open(book)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder of manga")
        if folder:
            self.add([folder])

    def add_files(self):
        kinds = " ".join("*" + e for e in sorted(books.ARCHIVES | {".pdf"}))
        self.add(QFileDialog.getOpenFileNames(self, "Choose books", filter=f"Books ({kinds})")[0])

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def changeEvent(self, event):
        super().changeEvent(event)
        # New files are noticed when coming back to the window.
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and now() - self.library.scanned_at > 20:
            self.library.rescan()

    def closeEvent(self, event):
        if not self.isFullScreen():
            self.library.set("geometry", self.saveGeometry().toBase64().data().decode(), quiet=True)
        if self.reader:
            self._end_reader()
        self.library.save()
        event.accept()

    # ------------------------------------------------------------ dialogs
    def edit(self, work):
        EditDialog(self, work).exec()

    def settings(self):
        dialog = SettingsDialog(self)
        dialog.setFocus()
        dialog.exec()
        if self.reader:
            self.reader.canvas.update()

    def duplicates(self):
        DuplicatesDialog(self).exec()

    def statistics(self):
        StatisticsDialog(self).exec()

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle("About Tankō")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setIconPixmap(QIcon(resource("tanko.ico")).pixmap(64, 64))
        box.setText(f"<b>Tankō {__version__}</b><br>A quiet manga reader.<br><br>Free software under the GNU GPL v3.0 or later.<br>"
                    f"<a href='{HOME_PAGE}'>{HOME_PAGE.removeprefix('https://')}</a>")
        box.exec()


class Dialog(QDialog):
    def __init__(self, window, title, width=500):
        super().__init__(window)
        self.window_, self.library = window, window.library
        self.setWindowTitle(title)
        self.setFixedWidth(width)
        self.box = column(self, 16, (28, 24, 28, 24))
        self.box.addWidget(text(title, 22, theme.HEAVY))

    def fit(self):
        """Exactly as tall as its wrapped texts need."""
        self.box.invalidate()
        self.box.activate()
        self.setFixedHeight(self.box.totalHeightForWidth(self.width()) if self.box.hasHeightForWidth() else self.box.totalSizeHint().height())

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()


class EditDialog(Dialog):
    def __init__(self, window, work):
        super().__init__(window, "Edit Info")
        self.work = work
        self.title, self.artists, self.language = QLineEdit(work.title), QLineEdit(", ".join(work.artists)), None
        form = QFormLayout()
        form.setVerticalSpacing(14)
        form.addRow("Title", self.title)
        form.addRow("Artists", self.artists)
        if len(work.editions) == 1:
            named = sorted(((name, code) for code, name in metadata.LANGUAGE_NAMES.items()))
            self.language = Choice([("Unknown", ""), *named], work.editions[0].language or "")
            form.addRow("Language", self.language)
        self.box.addLayout(form)
        self.box.addWidget(text("Separate artists with commas. Your files are not renamed.", 11.5, opacity=.62))
        row = QHBoxLayout()
        if self.library.is_corrected(work):
            row.addWidget(InkButton("Reset", lambda: (self.library.reset(work), self.accept()), "Back to what the files say", outlined=True))
        row.addStretch()
        row.addWidget(InkButton("Cancel", self.reject, outlined=True))
        row.addWidget(InkButton("Save", self.save))
        self.box.addLayout(row)

    def save(self):
        language = None
        if self.language and self.language.value != (self.work.editions[0].language or ""):
            language = self.language.value
        self.library.edit(self.work, self.title.text().strip() or self.work.title, [a.strip() for a in self.artists.text().split(",") if a.strip()], language)
        self.accept()


class SettingsDialog(Dialog):
    def __init__(self, window):
        super().__init__(window, "Settings", 540)
        self.box.addWidget(Heading("Reading"))
        self.choice("New series open as", "mode", [("Two pages", "double"), ("Single page", "single")])
        self.choice("Page turns", "turn", [("Slide", "slide"), ("Fade", "fade"), ("None", "none")])
        self.choice("Background", "backdrop", [(n, n) for n in BACKDROPS])
        self.switch("Open books in full screen", "full_screen")
        self.box.addWidget(text("Manga reads right to left; folders named BD or Comics read left to right, and tall webtoons scroll. "
                                "Changing any of these while reading is remembered for that series.", 11.5, opacity=.62))
        self.box.addSpacing(6)
        self.box.addWidget(Heading("Word lookup"))
        self.words = column(spacing=10)
        self.box.addLayout(self.words)
        self.show_words()
        self.box.addSpacing(6)
        self.box.addWidget(Heading("Library"))
        self.choice("Show titles in", "titles", [("My language", "mine"), ("Original language", "original")])
        self.switch("Combine the same series automatically", "combine")
        self.box.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(InkButton("Show Library Data", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(home()))), "Your progress and daily backups", outlined=True))
        row.addWidget(InkButton("Rebuild Covers", lambda: (window.shelf.covers.clear(), window.shelf.rebuild()), outlined=True))
        row.addStretch()
        row.addWidget(InkButton("Done", self.accept))
        self.box.addLayout(row)

    def choice(self, name, setting, choices, into=None):
        box, row = Choice(choices, self.library[setting], lambda value: self.library.set(setting, value)), QHBoxLayout()
        holder = QWidget()   # so that the row can be taken away as one widget
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        box.setAccessibleName(name)
        row.addWidget(text(name), 1)
        row.addWidget(box)
        (into or self.box).addWidget(holder)

    def switch(self, name, setting, into=None):
        (into or self.box).addWidget(Switch(name, self.library[setting], lambda on: self.library.set(setting, on)))

    def show_words(self, problem=""):
        while self.words.count():
            item = self.words.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if folder := self.library["uyomi"]:
            self.switch("Look up words under the pointer", "lookup", self.words)
            self.choice("Word frequency", "rarity", [("Bar", "scale"), ("Rank", "rank"), ("In words", "word")], self.words)
            self.words.addWidget(text("The bar is full for the most common words and nearly empty for rare ones. The rank is the word’s place among the most used: "
                                      "#1 is the most common.", 11.5, opacity=.62))
            self.words.addWidget(text(f"Uses the dictionaries, settings and Anki deck of Uyomi, in {folder}. For books in Japanese.", 11.5, opacity=.62))
            self.words.addWidget(InkButton("Disconnect", lambda: self.connect_to(""), outlined=True))
        else:
            self.words.addWidget(text("Optional. Connect Uyomi, installed from its source code, to see what a Japanese word means by resting the pointer on it.", 11.5, opacity=.62))
            if problem:
                self.words.addWidget(text(problem, 12, theme.SEMI))
            self.words.addWidget(InkButton("Connect…", self.pick, outlined=True))
        if self.isVisible():
            self.fit()

    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose the folder of Uyomi’s source code")
        if folder and is_uyomi(folder):
            self.connect_to(os.path.abspath(folder))
        elif folder:
            self.show_words("That folder doesn’t hold Uyomi’s source code with its .venv. The ready-made Uyomi app can’t be connected.")

    def connect_to(self, folder):
        self.library.set("uyomi", folder, quiet=True)
        if folder:
            self.library.set("lookup", True, quiet=True)
        self.show_words()


class Cover(QWidget):
    def __init__(self, covers, book):
        super().__init__()
        self.covers, self.book = covers, book
        self.setFixedSize(44, 64)

    def paintEvent(self, _):
        p, box = Painter(self), QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        picture = self.covers.get(self.book, self)
        if picture:
            scale = max(box.width() / picture.width(), box.height() / picture.height())
            w, h = box.width() / scale, box.height() / scale
            p.drawPixmap(box, picture, QRectF((picture.width() - w) / 2, (picture.height() - h) / 2, w, h))
        p.setPen(line())
        p.drawRect(box)


class DuplicatesDialog(Dialog):
    def __init__(self, window):
        super().__init__(window, "Duplicates", 660)
        self.note, self.list = text(""), QScrollArea(widgetResizable=True)
        self.box.addWidget(self.note)
        self.box.addWidget(self.list)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(InkButton("Done", self.accept))
        self.box.addLayout(row)
        self.library.changed.connect(self.show_found)
        self.show_found()

    def show_found(self):
        found = self.library.duplicates
        self.note.setText("The same volume in the same language, stored more than once." if found else "Every volume is there only once.")
        self.list.setVisible(bool(found))
        self.list.setFixedHeight(min(400, sum(50 + 78 * len(books) for _, _, books in found)))
        at, page = self.list.verticalScrollBar().value(), QWidget(objectName="page")
        rows = column(page, 12, (0, 0, 14, 0))
        for i, (work, label, copies) in enumerate(found):
            if i:
                rows.addSpacing(12)
            rows.addWidget(Heading(work.title, label))
            for book in copies:
                rows.addLayout(self.copy(book))
        rows.addStretch(1)
        self.list.setWidget(page)
        self.list.verticalScrollBar().setValue(at)
        if self.isVisible():
            self.fit()

    def copy(self, book):
        library, state = self.library, self.library.state(book)
        pages, row, facts = library.info(book).pages, QHBoxLayout(), column(spacing=3)
        read = "read" if state.get("finished") else f"on page {state.get('page', 0) + 1}" if library.started(book) else ""
        facts.addWidget(text(os.path.basename(book.id), 12.5, theme.SEMI))
        facts.addWidget(text(book.parent, 11.5, opacity=.62))
        facts.addWidget(text(" · ".join(filter(None, [f"{pages} pages" if pages else "", QLocale().formattedDataSize(books.size_on_disk(book.id)), read])), 11.5, opacity=.62))
        row.setSpacing(14)
        row.addWidget(Cover(self.window_.shelf.covers, book))
        row.addLayout(facts, 1)
        row.addWidget(InkButton("Show", lambda: reveal(book.id), "Show in its folder", outlined=True))
        row.addWidget(InkButton("Delete…", lambda: self.delete(book), "Move this copy to the Recycle Bin", outlined=True))
        return row

    def delete(self, book):
        box = QMessageBox(self)
        box.setWindowTitle("Duplicates")
        box.setText("Move this copy to the Recycle Bin?")
        box.setInformativeText(os.path.basename(book.id) + "\n\nYou can put it back from the Recycle Bin.")
        yes = box.addButton("Move to Recycle Bin", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        if box.clickedButton() is yes and (problem := self.library.move_to_bin(book)):
            QMessageBox.warning(self, "Couldn’t move the file", problem)

    def done(self, code):
        self.library.changed.disconnect(self.show_found)
        super().done(code)


class Days(QWidget):
    """Pages read on each of the last 30 days."""

    def __init__(self, pages):
        super().__init__()
        self.pages = pages
        self.setFixedHeight(112)
        self.setMouseTracking(True)
        self.setAccessibleName("Pages read each day: " + ", ".join(map(str, pages)))

    def paintEvent(self, _):
        p, most, step = Painter(self), max(*self.pages, 1), self.width() / len(self.pages)
        for i, pages in enumerate(self.pages):
            tall = max(2, 110 * pages / most)
            p.fillRect(QRectF(round(i * step), self.height() - tall, round(step) - 5, tall), RED if pages else line(.16))

    def mouseMoveEvent(self, event):
        i = min(max(int(event.position().x() * len(self.pages) / self.width()), 0), len(self.pages) - 1)
        day = QDate.currentDate().addDays(i + 1 - len(self.pages))
        QToolTip.showText(event.globalPosition().toPoint(), f"{QLocale().toString(day, QLocale.FormatType.ShortFormat)}: {self.pages[i]} pages", self)


class StatisticsDialog(Dialog):
    def __init__(self, window):
        super().__init__(window, "Reading", 560)
        library, log = self.library, self.library.saved["log"].values()
        minutes = int(sum(seconds for _, seconds in log) / 60)
        figures = QHBoxLayout()
        figures.setSpacing(34)
        for value, label in [(f"{sum(bool(library.state(b).get('finished')) for b in library.books):,}", "volumes read"),
                             (f"{sum(pages for pages, _ in log):,}", "pages read"),
                             (f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60}", "reading"),
                             (str(library.streak), "day in a row" if library.streak == 1 else "days in a row")]:
            figure = column(spacing=0)
            figure.addWidget(text(value, 28, theme.HEAVY, wrap=False))
            figure.addWidget(text(label, 12, opacity=.62, wrap=False))
            figures.addLayout(figure)
        figures.addStretch()
        self.box.addLayout(figures)
        self.box.addSpacing(8)
        self.box.addWidget(text("Pages, last 30 days", 12, theme.SEMI, .62))
        self.box.addWidget(Days([library.pages_on(d) for d in reversed(range(30))]))
        ends = QHBoxLayout()
        ends.addWidget(text(QLocale().toString(QDate.currentDate().addDays(-29), "d MMM"), 11.5, opacity=.62, wrap=False))
        ends.addStretch()
        ends.addWidget(text("Today", 11.5, opacity=.62, wrap=False))
        self.box.addLayout(ends)
        row = QHBoxLayout()
        row.addWidget(text("Counted on this PC only.", 11.5, opacity=.62), 1)
        row.addWidget(InkButton("Done", self.accept))
        self.box.addLayout(row)


def show_error(kind, value, trace):
    """An unexpected error is written down, and never closes the app."""
    message = "".join(traceback.format_exception(kind, value, trace))
    if sys.stderr:
        sys.stderr.write(message)
    try:
        with open(home("LOCALAPPDATA") / "errors.txt", "a", encoding="utf-8") as f:
            f.write(message + "\n")
    except OSError:
        pass


def read_text(picture, target, language="ja", right_to_left="yes"):
    """Tanko.exe --read-text page.png text.txt [ja] [yes]: the text of a picture, without opening the window."""
    from .recognition import Recogniser
    page = books.load(picture)
    recogniser = Recogniser(home("LOCALAPPDATA") / "TextRecognition")
    characters, problem = recogniser.read(page.tobytes(), page.width, page.height, page.width * 3, language, right_to_left == "yes")
    recogniser.stop()
    Path(target).write_text(problem if characters is None else "".join(c[0] for c in characters), encoding="utf-8")
    return 1 if characters is None else 0


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    sys.excepthook = show_error
    if arguments[:1] == ["--read-text"]:
        return read_text(*arguments[1:])
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JosiolaMenace.Tanko")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Tankō")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(resource("tanko.ico")))
    app.setStyle("Fusion")
    app.setFont(font(13))
    app.setStyleSheet(theme.sheet())
    lock = QLockFile(str(home("LOCALAPPDATA") / "running.lock"))
    if not lock.tryLock(100):   # two copies would overwrite each other's progress
        QMessageBox.information(None, "Tankō", "Tankō is already open.")
        return 0
    books.clean_up()
    window = Window(Library())
    app.styleHints().colorSchemeChanged.connect(lambda _: (app.setStyleSheet(theme.sheet()), window.shelf.rebuild()))
    window.show()
    files = [a for a in arguments if not a.startswith("-") and os.path.exists(a)]
    if files:
        QTimer.singleShot(0, lambda: window.add(files))
    code = app.exec()
    lock.unlock()
    return code
