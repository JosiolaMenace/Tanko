"""Takes the README's pictures of the Windows version, from the made-up books of make_demo.py.

    python Docs/take_pictures.py <folder of demo books> <folder for the pictures>
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1] / "Windows")]
os.environ["TANKO_HOME"] = tempfile.mkdtemp()

from PySide6.QtCore import QElapsedTimer, QEventLoop, Qt, QThreadPool  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from tanko import theme  # noqa: E402
from tanko.app import EditDialog, SettingsDialog, Window  # noqa: E402
from tanko.library import Library, now  # noqa: E402

books, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
app = QApplication([])
app.setStyle("Fusion")
app.setFont(theme.font(13))


def wait(until=lambda: False, seconds=20.0):
    timer = QElapsedTimer()
    timer.start()
    while not until() and timer.elapsed() < seconds * 1000:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)


def shoot(widget, name):
    wait(lambda: window.shelf.covers.pool.activeThreadCount() == 0 and not window.shelf.covers.waiting, 20)
    wait(seconds=.5)
    widget.grab().save(str(out / f"windows-{name}.png"))
    print(name, flush=True)


library = Library()
window = Window(library)
window.resize(1200, 860)
window.show()
library.add([str(books)])
wait(lambda: len(library.books) > 20 and len(library.probes) == len(library.books))


def book(title, number, language=None):
    work = next(w for w in library.catalog.works if w.title == title)
    edition = next(e for e in work.editions if language in (None, e.language))
    return next(b for b in edition.books if library.info(b).volume == number)


t = now()
for b, state in [(book("終電のねこ", 1), dict(finished=True, count=17, opened=t - 900)), (book("終電のねこ", 2), dict(finished=True, count=17, opened=t - 800)),
                 (book("終電のねこ", 3), dict(page=7, count=17, opened=t - 10)), (book("Tower Nine", 1), dict(page=4, count=11, opened=t - 500)),
                 (book("Lanterns", 1), dict(finished=True, count=9, opened=t - 5000)), (book("Lanterns", 2), dict(finished=True, count=9, opened=t - 4900)),
                 (book("Lanterns", 3), dict(finished=True, count=9, opened=t - 4800))]:
    library.update(b, **state)
library.keep_apart(library.work(book("Kumori", 1)), library.work(book("終電のねこ", 1)))
library.toggle_favourite(library.work(book("Paper Harbour", 1)))

for scheme, name in ((Qt.ColorScheme.Light, "light"), (Qt.ColorScheme.Dark, "dark")):
    app.styleHints().setColorScheme(scheme)
    theme.dark = lambda scheme=scheme: scheme == Qt.ColorScheme.Dark
    app.setStyleSheet(theme.sheet())
    window.shelf.rebuild(0)
    shoot(window, f"library-{name}")
    if name == "light":
        library.set("grouping", "Artists")
        window.shelf.rebuild(560)
        shoot(window, "artists")
        library.set("grouping", "Folders")
        window.shelf.rebuild(560)
        shoot(window, "folders")
        library.set("grouping", "Series")
        window.shelf.show_("work", library.work(book("Paper Harbour", 1)).id)
        shoot(window, "series")
        window.shelf.back()
        window.shelf.show_("work", library.work(book("Kumori", 1)).id)
        shoot(window, "editions")
        window.shelf.home()
        window.shelf.search.setText("asagiri")
        shoot(window, "search")
        window.shelf.home()
        for make, name_ in ((lambda: SettingsDialog(window), "settings"), (lambda: EditDialog(window, library.work(book("Kumori", 1))), "edit")):
            dialog = make()
            dialog.show()
            dialog.setFocus()
            shoot(dialog, name_)
            dialog.close()

window.open(book("終電のねこ", 3))
reader = window.reader
wait(lambda: reader.loader and all(p in reader.loader.images for p in reader.current))
reader.hiding.stop()
reader.show_controls(False)
pause(.5)
shoot(window, "reader")
reader.show_controls(True)
pause(.5)
shoot(window, "reader-controls")
reader.show_controls(False)
pause(.5)
reader.show_help()
shoot(window, "help")
reader.show_pages()
wait(lambda: reader.thumbs.activeThreadCount() == 0, 10)
shoot(window, "pages")
reader.close_panel()
reader.set_mode("strip")
wait(seconds=1.5)
shoot(window, "strip")
reader.set_mode("double")
reader.go(16)
reader.past_end()
wait(seconds=1.5)
shoot(window, "end")
window.close()
QThreadPool.globalInstance().waitForDone(5000)
