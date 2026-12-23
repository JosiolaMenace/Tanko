"""Reads the text of a page with what Windows has: the Snipping Tool's recognition on Windows 11 (it reads vertical Japanese), else the
one built into Windows. Nothing is sent anywhere. It runs in a process of its own: the Snipping Tool's now and then crashes while starting."""
import multiprocessing
import os
import shutil
import subprocess
import sys
import threading
import traceback
from pathlib import Path

from PIL import Image

FILES = ("oneocr.dll", "oneocr.onemodel", "onnxruntime.dll")


class Unavailable(Exception):
    pass


# ---------------------------------------------------------------- engines: (text, (left, top, right, bottom)) words, line by line
def _around(boxes):
    lefts, tops, rights, bottoms = zip(*boxes)
    return min(lefts), min(tops), max(rights), max(bottoms)


class SnippingTool:
    """OneOCR, through the files of the Snipping Tool installed on this PC, which can only be loaded from a copy."""

    def __init__(self, folder, _language):
        if sys.platform != "win32" or sys.getwindowsversion().build < 22000:
            raise Unavailable("the Snipping Tool reads text on Windows 11 only")
        folder = Path(folder)
        if not all((folder / f).exists() for f in FILES):
            self._copy(folder)
        import oneocr
        oneocr.CONFIG_DIR = str(folder)
        self.engine = oneocr.OcrEngine()

    @staticmethod
    def _copy(folder):
        shell = Path(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        found = subprocess.run([str(shell), "-NoProfile", "-Command", "(Get-AppxPackage Microsoft.ScreenSketch).InstallLocation"],
                               capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
        source = Path(found) / "SnippingTool"
        if not found or not all((source / f).exists() for f in FILES):
            raise Unavailable("the Snipping Tool isn’t installed, or is too old")
        folder.mkdir(parents=True, exist_ok=True)
        for f in FILES:   # a copy cut short must not pass for the file
            shutil.copyfile(source / f, folder / (f + ".part"))
            os.replace(folder / (f + ".part"), folder / f)

    def read(self, image):
        w, h = image.size
        scale = min(1, 10000 / max(w, h))
        if scale < 1:
            image = image.resize((max(round(w * scale), 1), max(round(h * scale), 1)))
        if min(image.size) < 50:   # refused when smaller
            larger = Image.new("RGB", (max(image.width, 50), max(image.height, 50)), "white")
            larger.paste(image)
            image = larger
        result = self.engine.recognize_pil(image)
        if result.get("error"):
            raise RuntimeError(result["error"])

        def box(r):
            xs, ys = [r[f"x{i}"] / scale for i in (1, 2, 3, 4)], [r[f"y{i}"] / scale for i in (1, 2, 3, 4)]
            return min(xs), min(ys), max(xs), max(ys)
        lines = [[(w["text"], box(w["bounding_rect"])) for w in line["words"] if w["text"] and w["bounding_rect"]] for line in result["lines"]]
        return [line for line in lines if line]


class BuiltIn:
    """Windows.Media.Ocr: on every Windows 10 and 11, for the languages added with their optical character recognition."""

    def __init__(self, _folder, language):
        try:
            from winrt.windows.globalization import Language
            from winrt.windows.media.ocr import OcrEngine
        except ImportError as e:
            raise Unavailable("Windows’ text recognition is missing") from e
        if not OcrEngine.is_language_supported(Language(language)):
            raise Unavailable("Windows has no text recognition for this language")
        self.engine, self.longest = OcrEngine.try_create_from_language(Language(language)), OcrEngine.max_image_dimension

    def read(self, image):
        import asyncio

        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter
        scale = min(1, self.longest / max(image.size))
        if scale < 1:
            image = image.resize((max(round(image.width * scale), 1), max(round(image.height * scale), 1)))
        writer = DataWriter()
        writer.write_bytes(image.convert("RGBA").tobytes("raw", "BGRA"))
        bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, image.width, image.height)

        async def recognise():
            return await self.engine.recognize_async(bitmap)

        def box(r):
            return r.x / scale, r.y / scale, (r.x + r.width) / scale, (r.y + r.height) / scale
        return [[(w.text, box(w.bounding_rect)) for w in line.words] for line in asyncio.run(recognise()).lines]


# ---------------------------------------------------------------- from lines to text in reading order
def _spaced(a, b):
    """Latin words are separated by spaces; Japanese ones aren't, whatever the engine says."""
    return bool(a and b) and ord(a) < 0x2E80 and ord(b) < 0x2E80 and not a.isspace()


class _Line:
    def __init__(self, words):
        self.words, self.box = words, _around([b for _, b in words])
        self.text = "".join(t for t, _ in words)
        w, h = self.box[2] - self.box[0], self.box[3] - self.box[1]
        self.vertical = None if len(self.text) < 2 or max(w, h) < 1.3 * min(w, h) else h > w

    @property
    def along(self):
        return (self.box[1], self.box[3]) if self.vertical else (self.box[0], self.box[2])

    @property
    def across(self):
        return (self.box[0], self.box[2]) if self.vertical else (self.box[1], self.box[3])

    @property
    def size(self):
        return max(self.across[1] - self.across[0], 1)


def _shared(a, b):
    return min(a[1], b[1]) - max(a[0], b[0])


def _furigana(line, others):
    """Small kana along a line at least 1.6 times as large: the reading of its kanji, not more text."""
    return all(0x3040 <= ord(c) <= 0x30FF for c in line.text) and any(
        o.vertical == line.vertical and o.size > 1.6 * line.size and -_shared(line.across, o.across) < .5 * line.size
        and _shared(line.along, o.along) > .7 * (line.along[1] - line.along[0]) for o in others if o is not line)


def _together(a, b):
    """Two lines of the same bubble."""
    size = min(a.size, b.size)
    return (a.vertical == b.vertical and max(a.size, b.size) < 1.7 * size and -.5 * size < -_shared(a.across, b.across) < size
            and _shared(a.along, b.along) > .3 * min(a.along[1] - a.along[0], b.along[1] - b.along[0]))


def _reading_order(blocks, right_to_left):
    """Cuts the page into rows, then rows into columns, wherever a gap runs all the way through."""
    if len(blocks) < 2:
        return blocks
    for low, high, backwards in ((1, 3, False), (0, 2, right_to_left)):
        ordered = sorted(blocks, key=lambda b: b[0][low])
        reach, parts = None, []
        for block in ordered:
            if reach is None or block[0][low] >= reach:
                parts.append([])
            parts[-1].append(block)
            reach = max(block[0][high], reach if reach is not None else block[0][high])
        if len(parts) > 1:
            return [b for part in (reversed(parts) if backwards else parts) for b in _reading_order(part, right_to_left)]
    return sorted(blocks, key=lambda b: (b[0][1], -b[0][2] if right_to_left else b[0][0]))


def arrange(lines, width, height, right_to_left=True):
    """Every character in reading order: (text, left, top, width, height, block), as fractions of the page. The text carries the space or
    the new line that follows it, so joining the texts of a selection gives what to copy."""
    lines = [_Line(words) for words in lines]
    tall = sum(len(line.text) * (1 if line.vertical else -1) for line in lines if line.vertical is not None) > 0
    for line in lines:
        line.vertical = tall if line.vertical is None else line.vertical
    lines = [line for line in lines if not _furigana(line, lines)]
    groups = []
    for line in lines:
        near = [g for g in groups if any(_together(line, other) for other in g)]
        groups = [g for g in groups if g not in near] + [[line, *(x for g in near for x in g)]]
    blocks = [(_around([line.box for line in g]), g) for g in groups]
    out = []
    for number, (_, group) in enumerate(_reading_order(blocks, right_to_left)):
        group.sort(key=lambda line: -line.box[2] if line.vertical else line.box[1])
        words = [(text, box, line.vertical) for line in group for text, box in line.words]
        for i, (text, (left, top, right, bottom), vertical) in enumerate(words):
            after = words[i + 1][0] if i + 1 < len(words) else ""
            n = len(text)
            for j, c in enumerate(text):
                follows = "" if j + 1 < n else "\n" if not after else " " if _spaced(c, after[0]) else ""
                w, h = right - left, bottom - top
                box = (left, top + h * j / n, w, h / n) if vertical else (left + w * j / n, top, w / n, h)
                out.append((c + follows, box[0] / width, box[1] / height, box[2] / width, box[3] / height, number))
    return out


# ---------------------------------------------------------------- the process
def serve(pipe, folder):
    engines, refused = {}, set()

    def engine(language, careful):
        reasons = []
        for kind in (BuiltIn,) if careful else (SnippingTool, BuiltIn):
            key = kind, language if kind is BuiltIn else ""
            if key in refused:
                continue
            try:
                if key not in engines:
                    engines[key] = kind(folder, language)
                return engines[key]
            except Exception as e:  # noqa: BLE001 — whatever is wrong with one, the next may work
                traceback.print_exc()
                refused.add(key)
                reasons.append(str(e))
        new = sys.platform == "win32" and sys.getwindowsversion().build >= 22000
        raise Unavailable("To read text, install or update Snipping Tool from the Microsoft Store." if new else
                          "To read text, add the book’s language in Windows’ settings, with its optical character recognition.")
    while True:
        try:
            data, width, height, stride, language, right_to_left, careful = pipe.recv()
        except (EOFError, OSError):
            return
        try:
            image = Image.frombuffer("RGB", (width, height), data, "raw", "RGB", stride, 1)
            answer = arrange(engine(language, careful).read(image), width, height, right_to_left), ""
        except Unavailable as e:
            answer = None, str(e)
        except Exception:  # noqa: BLE001 — one unreadable page
            traceback.print_exc()
            answer = [], ""
        try:
            pipe.send(answer)
        except OSError:
            return


class Recogniser:
    """Talks to that process. read() waits for the answer: call it off the main thread, one page at a time."""

    def __init__(self, folder, target=serve):
        self.folder, self.target, self.process, self.pipe, self.stopped, self.lock = str(folder), target, None, None, False, threading.Lock()

    def _start(self):
        with self.lock:
            if self.stopped:
                raise EOFError
            context = multiprocessing.get_context("spawn")
            self.pipe, theirs = context.Pipe()
            self.process = context.Process(target=self.target, args=(theirs, self.folder), daemon=True)
            self.process.start()
            theirs.close()

    def read(self, data, width, height, stride, language, right_to_left):
        """(characters, "") or (None, why not)."""
        for attempt in range(3):   # a crash at start is often a one-off; after two, without the Snipping Tool
            try:
                if self.process is None:
                    self._start()
                self.pipe.send((data, width, height, stride, language, right_to_left, attempt == 2))
                return self.pipe.recv()
            except (EOFError, OSError):
                if self.stopped:
                    break
                self._drop()
        return None, "" if self.stopped else "The text of this page couldn’t be read."

    def _drop(self):
        with self.lock:
            process, self.process = self.process, None
        if process:
            process.terminate()
            self.pipe.close()

    def stop(self):
        with self.lock:
            self.stopped = True
            if self.process:
                self.process.terminate()   # a read that is waiting gets the end of the pipe
