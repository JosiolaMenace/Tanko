"""The window, its dialogs, and starting up."""
import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QLockFile, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QMainWindow, QMessageBox, QStackedWidget

from . import __version__, books, metadata, theme
from .library import Library, home, now
from .reader import BACKDROPS, Reader
from .shelf import Shelf, column, text
from .theme import Choice, Heading, InkButton, Switch, font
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
        self.setMinimumSize(760, 520)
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

    def choice(self, name, setting, choices):
        box, row = Choice(choices, self.library[setting], lambda value: self.library.set(setting, value)), QHBoxLayout()
        box.setAccessibleName(name)
        row.addWidget(text(name), 1)
        row.addWidget(box)
        self.box.addLayout(row)

    def switch(self, name, setting, into=None):
        (into or self.box).addWidget(Switch(name, self.library[setting], lambda on: self.library.set(setting, on)))

    def show_words(self, problem=""):
        while self.words.count():
            item = self.words.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if folder := self.library["uyomi"]:
            self.switch("Look up words under the pointer", "lookup", self.words)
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


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    sys.excepthook = show_error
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
