"""Text of the pages: reading order, the separate process, selecting and copying."""
import os
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from test_app import Key, app, pause, press, read, wait, window  # noqa: F401 — fixtures

from tanko import recognition, selection
from tanko.recognition import Recogniser, arrange


def column(text, right, top, size=20, each=False):
    """A vertical line, as one word or one word for each character."""
    box = right - size, top, right, top + size * len(text)
    return [(c, (box[0], top + i * size, right, top + (i + 1) * size)) for i, c in enumerate(text)] if each else [(text, box)]


def row(text, left, top, size=20):
    out = []
    for word in text.split():
        out.append((word, (left, top, left + 10 * len(word), top + size)))
        left += 10 * len(word) + 8
    return out


def said(lines, right_to_left=True):
    return "".join(c[0] for c in arrange(lines, 400, 600, right_to_left))


def test_a_vertical_bubble_reads_from_the_right_without_its_furigana():
    lines = [column("海が見たい", 220, 100), column("朝までに", 250, 100, each=True), column("あさ", 262, 100, 10)]
    assert said(lines) == "朝までに海が見たい\n"


def test_bubbles_follow_the_direction_of_the_book():
    lines = [column("静かだね", 60, 20), column("待って", 380, 20), column("さようなら", 200, 300)]
    assert said(lines) == "待って\n静かだね\nさようなら\n"
    assert said(lines, False) == "静かだね\n待って\nさようなら\n"


def test_latin_words_keep_their_spaces():
    assert said([row("the last train", 20, 20), row("is gone", 24, 44)], False) == "the last train is gone\n"
    assert said([]) == ""


def test_every_character_has_its_place():
    found = arrange([column("街の", 200, 60)], 400, 600)
    assert [c[1:] for c in found] == [(.45, .1, .05, 20 / 600, 0), (.45, 80 / 600, .05, 20 / 600, 0)]


def ask(recogniser):
    return recogniser.read(b"\xff" * 300 * 100, 100, 100, 300, "ja", True)


def crashing(pipe, folder):
    """Dies at its first start, like OneOCR now and then, then answers."""
    mark = Path(folder) / "started"
    if not mark.exists():
        mark.touch()
        os._exit(3)
    while True:
        try:
            careful = pipe.recv()[-1]
        except EOFError:
            return
        # Two bubbles in the first page's upper right part, and one at the left.
        lines = [column("朝までに", 340, 40), column("海が見たい", 316, 40), column("静かだね", 60, 40)]
        pipe.send((arrange(lines, 400, 600), "careful" if careful else ""))


def always_crashing(pipe, _folder):
    if not pipe.recv()[-1]:
        os._exit(3)
    pipe.send(([], "careful"))


def test_a_crash_of_the_engine_is_survived(tmp_path):
    recogniser = Recogniser(tmp_path, crashing)
    characters, problem = ask(recogniser)
    assert "".join(c[0] for c in characters) == "朝までに海が見たい\n静かだね\n" and problem == ""
    recogniser.stop()
    assert ask(recogniser) == (None, "")
    recogniser = Recogniser(tmp_path, always_crashing)   # then without the Snipping Tool
    assert ask(recogniser) == ([], "careful")
    recogniser.stop()


@pytest.mark.skipif(os.name == "nt", reason="Windows can read")
def test_nothing_to_read_with_says_so(tmp_path):
    recogniser = Recogniser(tmp_path)
    characters, problem = ask(recogniser)
    assert characters is None and "Windows" in problem
    recogniser.stop()


@pytest.fixture
def reading(window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(selection.PageText, "supported", True)
    monkeypatch.setattr(selection, "Recogniser", lambda folder: Recogniser(folder, crashing))
    folder = selection.home("LOCALAPPDATA") / "TextRecognition"
    folder.mkdir()
    monkeypatch.setattr(QGuiApplication.clipboard().__class__, "setText", lambda _, value: copied.append(value))
    copied = []
    reader = read(window, "Paper Harbour")
    press(window, Key.Key_L)
    wait(lambda: 0 in reader.text.found)
    return window, reader, copied


def spot(reader, index, page=0):
    return reader.text._rect(page, index).center().toPoint()


def test_select_and_copy(reading):
    window, reader, copied = reading  # noqa: F811
    canvas, left = reader.canvas, Qt.MouseButton.LeftButton
    QTest.mousePress(canvas, left, pos=spot(reader, 4))
    for i in (6, 8):
        QTest.mouseMove(canvas, spot(reader, i))
        canvas.reader.text.drag(spot(reader, i))   # without a screen, moves carry no pressed button
    QTest.mouseRelease(canvas, left, pos=spot(reader, 8))
    assert reader.text.selected == "海が見たい" and len(reader.text.marks()) == 5 and reader.spread == 0
    QTest.keyClick(reader, Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert copied == ["海が見たい"]
    canvas.grab()
    press(window, Key.Key_Escape)                                      # clears the selection first
    assert reader.text.selected == "" and window.reader is reader
    QTest.mouseDClick(canvas, left, pos=spot(reader, 10))
    assert reader.text.selected == "静かだね"
    QTest.mouseClick(canvas, left, pos=QPoint(5, canvas.height() - 100))   # elsewhere: clears, and doesn't turn the page
    assert reader.text.selected == "" and reader.spread == 0
    QTest.mouseClick(canvas, left, pos=QPoint(5, canvas.height() - 100))
    assert reader.spread == 1
    wait(lambda: 1 in reader.text.found)
    at = spot(reader, 4, 1)
    assert reader.text.at(at) == (1, 4)
    press(window, Key.Key_L)
    assert not reader.text.on and reader.text.at(at) is None


def test_copy_all_the_text_without_selecting(reading):
    window, reader, copied = reading  # noqa: F811
    press(window, Key.Key_L, Key.Key_Left)
    wait(lambda: all(p in reader.loader.images for p in reader.current))
    QTest.keyClick(reader, Key.Key_C, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    wait(lambda: copied)
    assert copied[0].count("朝までに海が見たい\n静かだね") == 2 and not reader.text.on
    pause(20)


def test_a_missing_engine_turns_it_off_again(window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(selection.PageText, "supported", True)
    monkeypatch.setattr(Recogniser, "read", lambda *_: (None, "To read text, install something."))
    reader = read(window, "Paper Harbour")
    press(window, Key.Key_L)
    wait(lambda: not reader.text.on)
    assert reader.toast_text.text() == "To read text, install something." and not reader.buttons["text"].active


def test_furigana_needs_a_larger_neighbour():
    small = recognition._Line(column("かな", 100, 0, 10))
    assert not recognition._furigana(small, [small])
