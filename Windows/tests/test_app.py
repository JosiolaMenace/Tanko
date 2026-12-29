"""Drives the real window: library, reader, saving. Runs without a screen with QT_QPA_PLATFORM=offscreen."""
import datetime
import json
import os
import shutil
import sys
import time
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QThreadPool
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QTextBrowser

from tanko import library as library_module
from tanko import theme
from tanko.app import DuplicatesDialog, EditDialog, SettingsDialog, StatisticsDialog, UyomiDialog, Window
from tanko.library import Library
from tanko.words import card_side, frequency_mark

Key = Qt.Key


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication([])
    app.setFont(theme.font(13))
    return app


def book(path, pages=6, size=(300, 440)):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for i in range(pages):
            image, data = Image.new("RGB", size, "white"), BytesIO()
            ImageDraw.Draw(image).rectangle((40, 50, size[0] - 60, size[1] - 70), fill=(20 * i, 60, 90))
            image.save(data, "PNG")
            z.writestr(f"{i:02d}.png", data.getvalue())


def pause(ms):
    """Like QTest.qWait, which would keep Python's lock and starve the background work."""
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(.002)


def wait(until, seconds=15):
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end, "took too long"
        pause(10)


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("TANKO_HOME", str(tmp_path / "home"))
    for v in (1, 2, 4):
        book(tmp_path / "Books" / "Ren Asagiri" / f"Paper Harbour v0{v} (Ren Asagiri) [EN].cbz")
    book(tmp_path / "Books" / "Aya Mori" / "Lanterns v01 (Aya Mori).cbz")
    book(tmp_path / "Books" / "Long Way" / "Long Way c01.cbz", 3, (200, 900))
    (tmp_path / "Books" / "Broken v01.cbz").write_bytes(b"not an archive")
    window = Window(Library())
    window.resize(1000, 700)
    window.show()
    window.library.add([str(tmp_path / "Books")])
    wait(lambda: len(window.library.books) == 6 and len(window.library.probes) == 6)
    pause(50)
    yield window
    window.close()
    window.deleteLater()
    QThreadPool.globalInstance().waitForDone(3000)
    pause(20)


def work(window, title):
    return next(w for w in window.library.catalog.works if w.title == title)


def read(window, title, index=0):
    window.open(work(window, title).books[index])
    reader = window.reader
    wait(lambda: reader.loader and all(p in reader.loader.images for p in reader.current))
    return reader


def press(window, *keys):
    for key in keys:
        QTest.keyClick(window.reader or window, key)


def wheel(reader, dx=0, dy=0, steps=1, phase=Qt.ScrollPhase.NoScrollPhase):
    for _ in range(steps):
        at = QPointF(500, 350)
        event = QWheelEvent(at, reader.canvas.mapToGlobal(at), QPoint(), QPoint(dx, dy), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, phase, False)
        QApplication.sendEvent(reader.canvas, event)


def test_library_groups_and_finds(window):
    harbour = work(window, "Paper Harbour")
    assert [len(harbour.books), harbour.editions[0].missing, harbour.artists] == [3, [3], ["Ren Asagiri"]]
    for grouping in ("Artists", "Folders", "Series"):
        window.library.set("grouping", grouping)
        pause(20)
    assert any(s[0] == "Ren Asagiri" for s in window.shelf.by_artist(window.library.catalog.works))
    for query in ("asagiri", "paper harbor", "harbour 2", "nothing like it"):
        window.shelf.search.setText(query)
        pause(150)
    window.shelf.show_("work", harbour.id)
    window.shelf.show_("artist", "Ren Asagiri")
    assert window.shelf.back() and window.shelf.back() and not window.shelf.back()


def test_pages_turn_as_the_book_reads(window):
    reader = read(window, "Paper Harbour")
    assert reader.prefs["rtl"] and reader.current == [0]
    press(window, Key.Key_Left)
    assert reader.current == [1, 2]
    press(window, Key.Key_Right)
    assert reader.current == [0]
    press(window, Key.Key_R, Key.Key_Right)
    assert reader.current == [1, 2]
    press(window, Key.Key_D)
    assert reader.current == [1]
    press(window, Key.Key_V)
    assert reader.strip and len(reader.canvas.frames) == 6
    press(window, Key.Key_V, Key.Key_C, Key.Key_W, Key.Key_W, Key.Key_H, Key.Key_Escape, Key.Key_T, Key.Key_Escape, Key.Key_B)
    assert reader.bookmarked and window.reader is reader
    press(window, Key.Key_End)
    assert window.library.state(reader.book)["finished"]
    press(window, Key.Key_Right)
    assert reader.end.isVisible()
    press(window, Key.Key_Right)
    assert window.reader is not reader and window.library.info(window.reader.book).volume == 2
    wait(lambda: window.reader.sizes)
    assert not window.reader.prefs["rtl"]   # remembered for the whole series
    press(window, Key.Key_Escape)
    assert window.reader is None


def test_pairing_shifts(window):
    reader = read(window, "Paper Harbour")
    press(window, Key.Key_S)
    assert reader.current == [0, 1]
    press(window, Key.Key_S)
    assert reader.current == [0]


def test_a_nudge_does_not_turn_the_page_but_a_swipe_does_once(window):
    reader = read(window, "Paper Harbour")
    window.library.set("wheel", "pages")
    update, end = Qt.ScrollPhase.ScrollUpdate, Qt.ScrollPhase.ScrollEnd
    wheel(reader, dx=31, steps=8, phase=update)      # left to right: forward in a right-to-left book
    wheel(reader, phase=end)
    assert reader.spread == 0
    pause(230)
    wheel(reader, dx=31, steps=40, phase=update)
    pause(300)
    assert reader.spread == 0                        # the fingers are still there: so is the page
    wheel(reader, phase=end)
    assert reader.spread == 1
    wheel(reader, dx=31, steps=40, phase=update)     # what the swipe still carries
    wheel(reader, phase=end)
    assert reader.spread == 1
    pause(230)
    wheel(reader, dy=-31, steps=5, phase=update)
    wheel(reader, phase=end)
    assert reader.spread == 1
    pause(230)
    wheel(reader, dy=-120)                           # one notch of a mouse wheel
    assert reader.spread == 2


def test_moving_back_before_letting_go_keeps_the_page(window):
    reader = read(window, "Paper Harbour")
    canvas, update = reader.canvas, Qt.ScrollPhase.ScrollUpdate
    wheel(reader, dx=31, steps=60, phase=update)
    assert canvas.hint.progress == 1
    wheel(reader, dx=-31, steps=4, phase=update)
    assert canvas.hint.progress < 1
    wheel(reader, phase=Qt.ScrollPhase.ScrollEnd)
    assert reader.spread == 0


def test_the_touchpad_says_when_the_fingers_lift(window):
    from tanko.touchpad import touchpad
    pad, reader = touchpad(), read(window, "Paper Harbour")
    pad.report(2, [True, True, False])
    assert pad.holding
    wheel(reader, dx=31, steps=20)
    pause(250)
    pad.report(2, [True, True, False])
    wheel(reader, dx=1, steps=3)                     # a rest in the middle of a swipe loses nothing
    assert reader.spread == 0 and reader.canvas.hint.progress == 1
    pad.report(2, [True, False, False])
    assert reader.spread == 1 and not pad.holding
    wheel(reader, dx=31, steps=20)                   # Windows goes on scrolling for a while
    pause(150)
    assert reader.spread == 1
    pad.report(2, [True, True, False])               # a new swipe doesn't have to wait for it
    wheel(reader, dx=31, steps=20)
    pad.report(2, [False, False, False])
    assert reader.spread == 2
    pad.report(3, [True, True])                      # small touchpads tell in two reports
    assert pad.fingers == 0
    pad.report(0, [True, False])
    assert pad.fingers == 3
    pad.report(0, [False, False])
    assert pad.fingers == 0


def test_without_touchpad_reports_the_page_turns_when_the_movement_stops(window):
    reader = read(window, "Paper Harbour")
    wheel(reader, dx=31, steps=20)
    assert reader.spread == 0
    pause(180)
    assert reader.spread == 1


def test_a_wide_view_scrolls_before_it_turns(window):
    reader = read(window, "Paper Harbour")
    window.library.set("wheel", "pages")
    press(window, Key.Key_W)
    assert reader.canvas.at.y() == 0
    wheel(reader, dy=-120)
    assert reader.canvas.at.y() > 0 and reader.spread == 0
    for _ in range(12):
        if reader.spread:
            break
        press(window, Key.Key_Space)
    assert reader.spread == 1 and reader.canvas.at.y() == 0


def test_turning_back_lands_where_the_page_was_left(window):
    reader = read(window, "Paper Harbour")
    canvas = reader.canvas
    press(window, Key.Key_Left, Key.Key_Plus, Key.Key_Plus, Key.Key_Plus)
    assert reader.spread == 1 and canvas.at.y() > 0
    canvas.move_to(120, 260)
    left, spot = QPointF(canvas.at), canvas.spot(canvas.centre)
    press(window, Key.Key_Left)
    assert reader.spread == 2 and canvas.at.y() == 0            # the next page starts at its beginning
    press(window, Key.Key_Right)
    assert reader.spread == 1 and (canvas.at - left).manhattanLength() < 1
    press(window, Key.Key_Left, Key.Key_Plus)                   # another zoom: same place on the page, zoom kept
    zoom = reader.zoom
    press(window, Key.Key_Right)
    page, x, y = canvas.spot(canvas.centre)
    assert reader.zoom == zoom and page == spot[0] and abs(x - spot[1]) < .01 and abs(y - spot[2]) < .01
    press(window, Key.Key_Left, Key.Key_Z, Key.Key_Right)
    assert reader.zoom == 1 and reader.spread == 1
    reader.go(1)
    assert canvas.at.y() == 0


def test_a_swipe_announces_the_turn(window, monkeypatch):
    monkeypatch.setattr("tanko.reader.calm", lambda: False)     # whatever this computer's settings say
    reader = read(window, "Paper Harbour")
    canvas, update = reader.canvas, Qt.ScrollPhase.ScrollUpdate
    wheel(reader, dx=-31, steps=6, phase=update)        # nothing before the first page: nothing announced
    assert canvas.hint.progress == 0
    wheel(reader, phase=Qt.ScrollPhase.ScrollEnd)
    pause(230)
    wheel(reader, dx=31, steps=8, phase=update)
    assert .6 < canvas.hint.progress < .75 and canvas.hint.side == "left" and reader.spread == 0
    canvas.grab()
    wheel(reader, phase=Qt.ScrollPhase.ScrollEnd)
    pause(300)                                          # let go: it leaves, and the page stays
    assert canvas.hint.progress == 0 and reader.spread == 0
    wheel(reader, dy=-31, steps=6, phase=update)
    assert canvas.hint.side == "bottom"
    wheel(reader, dy=-31, steps=8, phase=update)
    assert reader.spread == 0 and canvas.hint.progress == 1
    wheel(reader, phase=Qt.ScrollPhase.ScrollEnd)
    pause(200)
    assert reader.spread == 1 and canvas.from_ == "bottom" and canvas.hint.progress == 0


def test_page_turns_are_soft_unless_told_otherwise(window, monkeypatch):
    monkeypatch.setattr("tanko.reader.calm", lambda: False)
    reader = read(window, "Paper Harbour")
    canvas = reader.canvas
    press(window, Key.Key_Left)
    assert reader.spread == 1 and canvas.from_ == "left" and canvas.before is not None
    pause(120)
    assert 0 < canvas.moved < 1
    canvas.grab()
    press(window, Key.Key_Left)                         # leafing fast: no waiting
    assert reader.spread == 2 and canvas.before is None
    pause(250)
    window.library.set("turn", "fade")
    press(window, Key.Key_Right)
    assert canvas.from_ is None and canvas.before is not None
    pause(400)
    assert canvas.before is None
    window.library.set("turn", "none")
    press(window, Key.Key_Right)
    assert reader.spread == 0 and canvas.before is None


def test_the_bars_glide_in_and_out(window, monkeypatch):
    calm = False
    monkeypatch.setattr("tanko.reader.calm", lambda: calm)
    reader = read(window, "Paper Harbour")
    top, bottom, height = reader.top, reader.bottom, reader.height()
    reader.pointer_near_edge(True)
    pause(300)
    assert top.y() == 0 and bottom.y() == height - 58
    for bar in (top, bottom):
        bar.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)    # wherever this computer's pointer is
    reader.pointer_near_edge(False)
    pause(660)                                          # half a second, then on their way out
    assert -58 < top.y() < 0 and height - 58 < bottom.y() < height and top.isVisible()
    reader.pointer_near_edge(True)                      # back before they are gone: from where they are
    at = top.y()
    pause(60)
    assert at < top.y() <= 0
    pause(300)
    assert top.y() == 0
    reader.show_controls(False)
    pause(400)
    assert not top.isVisible() and not bottom.isVisible()
    calm = True
    reader.show_controls(True)
    assert top.isVisible() and top.y() == 0


def test_the_bars_stay_while_the_pointer_rests_on_them(window):
    reader = read(window, "Paper Harbour")
    reader.pointer_near_edge(True)
    pause(300)
    reader.top.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)    # the pointer is on the bar,
    reader.canvas.leaveEvent(None)                                     # so it has left the page
    pause(1200)
    assert reader.controls and reader.top.isVisible()
    reader.top.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)
    pause(1200)
    assert not reader.controls and not reader.top.isVisible()


def test_clicks(window):
    reader = read(window, "Paper Harbour")
    reader.show_controls(False)
    size = reader.canvas.size()
    for x, spread in ((.2, 0), (.8, 0), (.05, 1), (.95, 0)):
        reader.show_controls(False)
        QTest.mouseClick(reader.canvas, Qt.MouseButton.LeftButton, pos=QPoint(round(size.width() * x), size.height() // 2))
        assert reader.spread == spread
    QTest.mouseClick(reader.canvas, Qt.MouseButton.LeftButton, pos=QPoint(size.width() // 2, size.height() // 2))
    assert reader.top.isVisible()


def test_zoom_and_crop(window):
    reader = read(window, "Paper Harbour")
    press(window, Key.Key_Left)
    wait(lambda: all(p in reader.loader.content for p in reader.current))
    before = reader.canvas.frames[1].width()
    press(window, Key.Key_C)
    left, top, right, bottom = reader.canvas.parts[1]
    assert left > .08 and top > .06 and right < .9 and bottom < .95
    page, x, y = reader.canvas.place(reader.canvas.frames[1].center())
    assert page == 1 and abs(x - (left + right) / 2) < .01 and abs(y - (top + bottom) / 2) < .01
    box = reader.canvas.rect_on(1, (left, top, right - left, bottom - top))
    assert abs(box.width() - reader.canvas.frames[1].width()) < 1.5
    press(window, Key.Key_C, Key.Key_Plus)
    assert reader.zoom > 1 and reader.canvas.frames[1].width() > before
    press(window, Key.Key_Z)
    assert reader.zoom == 1


def test_a_webtoon_opens_as_a_strip(window):
    reader = read(window, "Long Way")
    assert reader.strip
    press(window, Key.Key_End, *[Key.Key_PageDown] * 8)
    assert window.library.state(reader.book).get("finished")


def test_a_broken_file_says_so(window):
    window.open(work(window, "Broken").books[0])
    wait(lambda: window.reader.failed_)
    assert window.reader.message.isVisible() and window.reader.message.text()
    press(window, Key.Key_Escape)
    assert window.reader is None


def test_full_screen_can_be_left(window):
    read(window, "Lanterns")
    press(window, Key.Key_F)
    assert window.isFullScreen()
    press(window, Key.Key_Escape)
    assert not window.isFullScreen() and window.reader
    press(window, Key.Key_Escape)
    assert window.reader is None
    window.toggle_full_screen()
    press(window, Key.Key_Escape)
    assert not window.isFullScreen()


def test_going_back_to_the_library_keeps_full_screen(window):
    read(window, "Lanterns")
    press(window, Key.Key_F, Key.Key_Backspace)
    assert window.reader is None and window.isFullScreen() and window.shelf.leave.isVisible()


def test_progress_is_kept(window, tmp_path):
    reader = read(window, "Paper Harbour", 1)
    press(window, Key.Key_Left)
    press(window, Key.Key_Escape)
    window.library.save()
    saved = json.loads((tmp_path / "home" / "APPDATA" / "library.json").read_text(encoding="utf-8"))
    assert saved["states"][reader.book.id]["page"] == 1
    again = Library()
    wait(lambda: again.scanned)
    assert again.continue_reading()[0].id == reader.book.id
    again.save()


def test_progress_follows_a_moved_folder(window, tmp_path):
    read(window, "Lanterns")
    press(window, Key.Key_Left, Key.Key_Escape)
    os.rename(tmp_path / "Books" / "Aya Mori", tmp_path / "Books" / "Elsewhere")
    window.library.rescan()
    wait(lambda: any("Elsewhere" in b.id for b in window.library.books))
    assert window.library.state(next(b for b in window.library.books if "Elsewhere" in b.id))["page"] == 1


def test_corrections(window):
    library = window.library
    library.edit(work(window, "Lanterns"), "Lampions", ["Aya Mori"], "fr")
    wait(lambda: any(w.title == "Lampions" for w in library.catalog.works))
    found = work(window, "Lampions")
    assert found.artists == ["Aya Mori"] and found.editions[0].language == "fr"
    library.combine(found, work(window, "Paper Harbour"))
    wait(lambda: any(len(w.books) == 4 for w in library.catalog.works))
    dialog = EditDialog(window, found)
    dialog.show()
    dialog.reject()


def test_the_latest_correction_wins(window, monkeypatch):
    from tanko import works
    library, real = window.library, works.organise
    delays = iter((.4, 0))

    def slow_first(*arguments, **options):
        found = real(*arguments, **options)
        time.sleep(next(delays, 0))
        return found
    monkeypatch.setattr(works, "organise", slow_first)
    library.reorganise()
    library.edit(work(window, "Lanterns"), "Lampions", [])
    pause(700)
    assert work(window, "Lampions")
    library.rescan()
    library.edit(work(window, "Lampions"), "Lanternes", [])
    pause(500)
    assert work(window, "Lanternes") and len(library.books) == 6


def test_duplicates(window, tmp_path, monkeypatch):
    library, first = window.library, tmp_path / "Books" / "Aya Mori" / "Lanterns v01 (Aya Mori).cbz"
    assert not library.duplicates
    spare = tmp_path / "Books" / "Copies" / "Lanterns" / "Lanterns v01 (Aya Mori).cbz"
    spare.parent.mkdir(parents=True)
    shutil.copy(first, spare)
    library.rescan()
    wait(lambda: library.duplicates)
    pause(100)
    (found, label, copies), = library.duplicates
    assert found.title == "Lanterns" and label.startswith("Volume 1") and {b.id for b in copies} == {str(first), str(spare)}
    dialog = DuplicatesDialog(window)
    dialog.show()
    pause(300)
    dialog.grab()
    if sys.platform != "win32":   # on Windows, the real Recycle Bin
        monkeypatch.setattr(library_module.QFile, "moveToTrash", lambda path: (os.remove(path) is None, ""))
    assert library.move_to_bin(next(b for b in copies if b.id == str(spare))) == ""
    assert not spare.exists() and first.exists()
    wait(lambda: not library.duplicates)
    dialog.reject()
    shutil.copy(first, spare)
    library.rescan()
    wait(lambda: library.duplicates)
    last = next(b for b in library.duplicates[0][2] if b.id == str(spare))
    first.unlink()                # the other copy vanished meanwhile: this one is never touched
    assert "only one" in library.move_to_bin(last) and spare.exists()


def test_statistics(window):
    library, today = window.library, datetime.date.today()
    reader = read(window, "Paper Harbour")
    press(window, Key.Key_Left, Key.Key_Left, Key.Key_Right)
    assert library.pages_on(0) == 3 and library.saved["log"][today.isoformat()][1] < 60   # pages 1, then 2 and 3; going back isn't reading
    assert reader.current == [1, 2] and library.streak == 1
    press(window, Key.Key_Escape)
    for days, pages in ((1, 20), (2, 5), (4, 9)):
        library.saved["log"][(today - datetime.timedelta(days=days)).isoformat()] = [pages, 600]
    assert library.streak == 3
    del library.saved["log"][today.isoformat()]
    assert library.streak == 2     # today isn't lost yet
    dialog = StatisticsDialog(window)
    dialog.show()
    dialog.grab()
    dialog.reject()


def test_word_lookup_is_only_in_settings(window, tmp_path):
    reader = read(window, "Paper Harbour")
    assert not reader.words.offered and not reader.buttons["words"].isVisibleTo(reader.top)
    press(window, Key.Key_U, Key.Key_A)
    assert not reader.words.active and not reader.toast.isVisible()
    dialog = SettingsDialog(window)
    dialog.show()
    dialog.show_words("That folder doesn’t hold Uyomi’s source code.")
    assert window.library["uyomi"] == ""
    dialog.done(QDialog.DialogCode.Accepted)


def test_no_word_is_looked_up_under_a_panel(window, monkeypatch):
    reader = read(window, "Paper Harbour")
    monkeypatch.setattr(type(reader.words), "active", True)
    monkeypatch.setattr(reader.words, "want", lambda pages: None)
    page = reader.page
    middle = QPointF(reader.canvas.rect_on(page, (.4, .4, .2, .2)).center())

    def rests():
        reader.canvas.pointer(middle)
        return reader.words.rest.isActive()
    assert rests()
    reader.past_end()
    assert not reader.words.rest.isActive() and not rests()
    reader.end.hide()
    assert rests()
    reader.show_help()
    assert not reader.words.rest.isActive() and not rests()
    reader.close_panel()
    assert rests()


def test_the_card_takes_the_sides_uyomi_would():
    word = QRectF(500, 300, 40, 90)
    assert card_side(word, 340, 200, 1200, 900, vertical=True) == "left"
    assert card_side(word, 340, 200, 1200, 900, vertical=False) == "below"
    assert card_side(QRectF(60, 300, 40, 90), 340, 200, 1200, 900, vertical=True) == "right"
    assert card_side(word, 340, 200, 1200, 900, vertical=True, kept="right") == "right"
    assert card_side(QRectF(500, 800, 90, 40), 340, 200, 1200, 900, vertical=False) == "above"


def test_the_delay_runs_from_the_character_not_from_the_last_move(window, monkeypatch):
    reader = read(window, "Paper Harbour")
    words = reader.words
    monkeypatch.setattr(type(words), "active", True)
    asked = []

    class Helper:
        hello = {"delay": 300, "key": "none", "wheel": True}

        def ask(self, op, then, data=None, **values):
            asked.append(op)
            if op == "at":
                then({"key": [0, int(values["x"] > .5)]})

        def stop(self):
            pass
    words.uyomi, words.read = Helper(), [reader.page]
    box = reader.canvas.rect_on(reader.page, (.2, .4, .2, .2))
    words.moved(box.center(), reader.canvas.place(box.center()))
    pause(200)
    words.moved(box.center() + QPointF(3, 0), reader.canvas.place(box.center() + QPointF(3, 0)))
    pause(200)
    assert asked == ["at", "at", "hover"]   # still moving on it, the card was asked for all the same


def test_the_wheel_zooms_unless_told_to_turn_pages(window):
    reader = read(window, "Paper Harbour")
    wheel(reader, dy=-120)
    assert reader.spread == 0 and reader.zoom == 1            # already the whole page: nothing turns
    wheel(reader, dy=120, steps=2)
    assert reader.spread == 0 and reader.zoom > 1.4
    window.library.set("wheel", "pages")
    reader.set_zoom(1.0)
    pause(300)
    wheel(reader, dy=-120)
    assert reader.spread == 1


def test_the_settings_of_uyomi_say_when_it_is_gone(window, tmp_path):
    window.library.set("uyomi", str(tmp_path / "gone"))
    dialog = UyomiDialog(window)
    dialog.show()
    assert "no longer" in dialog.state.text() and dialog.helper is None
    dialog.checked({"dictionaries": True, "anki": False, "deck": "Uyomi"})
    assert "Anki is closed" in dialog.state.text()
    dialog.disconnect()
    assert window.library["uyomi"] == ""


def test_keys_work_from_the_page_and_qt_parts_can_be_asked_for(window):
    """A focus proxy from the page to its own parent sent PySide round in circles, freezing the app."""
    reader = read(window, "Paper Harbour")
    assert QTextBrowser(reader).verticalScrollBar() is not None and reader.canvas.screen() is not None
    reader.canvas.setFocus()
    QTest.keyClick(reader.canvas, Key.Key_Left)
    assert reader.spread == 1


def test_frequency_is_shown_as_chosen(window):
    word = {"common": 2, "commonLabel": "uncommon", "frequency": 5, "rank": 12345}
    assert frequency_mark(word, "scale").level == 5
    assert frequency_mark(word, "rank").text == "#12,345"
    assert frequency_mark(word, "word").text == "uncommon"
    assert "frequency 5 out of 10" in frequency_mark(word, "word").toolTip()
    unranked = {**word, "rank": None}   # a word known by its JLPT level only
    assert frequency_mark(unranked, "rank").level == 5
    assert frequency_mark({"common": None, "commonLabel": "", "frequency": None, "rank": None}, "scale") is None
    assert window.library["rarity"] == "scale"


def test_the_bar_is_full_for_common_words():
    """The helper runs with Uyomi's Python: only its scale is read here."""
    source = (Path(__file__).parents[2] / "Source" / "Resources" / "uyomi_helper.py").read_text(encoding="utf-8")
    scale = {}
    exec(source[source.index("BAR_RANKS"):source.index("def card(")], scale)
    ranks = (1, 500, 501, 1000, 1001, 2000, 2001, 4000, 4001, 8000, 8001, 15000, 15001, 25000, 25001, 50000, 50001, 100000, 100001)
    assert [scale["frequency"](r, None, False) for r in ranks] == [10, 10, 9, 9, 8, 8, 7, 7, 6, 6, 5, 5, 4, 4, 3, 3, 2, 2, 1]
    assert [scale["frequency"](None, n, False) for n in (5, 4, 3, 2, 1)] == [9, 8, 7, 6, 5]
    assert scale["frequency"](None, None, True) == 6 and scale["frequency"](None, None, False) is None
