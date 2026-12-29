"""Books on disk: finding them, reading their pages, and the facts inside them."""
import os
import re
import shutil
import sys
import tempfile
import threading
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import pillow_heif
import pillow_jxl  # noqa: F401 — teaches Pillow to open JPEG XL
from PIL import Image, ImageOps

from . import archive, metadata, names

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = None   # webtoon pages are very tall
IMAGES = {".jpg", ".jpeg", ".jpe", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif", ".heic", ".heif", ".jxl"}
ARCHIVES = {".cbz", ".zip", ".cbr", ".rar", ".cb7", ".7z", ".cbt", ".tar", ".epub"}


class BookError(Exception):
    pass


def is_book_file(path):
    return Path(path).suffix.lower() in ARCHIVES | {".pdf"}


def is_page(name):
    path = PurePosixPath(str(name).replace("\\", "/"))
    return path.suffix.lower() in IMAGES and not path.name.startswith(".") and "__MACOSX" not in path.parts


@dataclass(frozen=True)
class Book:
    path: str
    root: str = field(compare=False)
    folders: tuple = field(compare=False)   # between the library folder and the book
    title: str = field(compare=False)

    @classmethod
    def at(cls, path, root=None):
        path = Path(path)
        base = Path(root) if root else path.parent
        try:
            folders = path.parent.relative_to(base).parts
        except ValueError:
            folders = ()
        return cls(str(path), str(base), folders, path.stem if is_book_file(path) else path.name)

    @property
    def id(self):
        return self.path

    @property
    def parent(self):
        return os.path.dirname(self.path)

    @property
    def display_title(self):
        clean = re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", self.title).replace("_", " ")).strip()
        return clean or self.title


def image_files(folder):
    with os.scandir(folder) as items:
        found = [e.path for e in items if e.is_file() and is_page(e.name)]
    return sorted(found, key=lambda p: names.natural(os.path.basename(p)))


def size_on_disk(path):
    try:
        if os.path.isdir(path):
            with os.scandir(path) as items:
                return sum(e.stat().st_size for e in items if e.is_file())
        return os.path.getsize(path)
    except OSError:
        return 0


def scan(root):
    """Every book under `root`: archives, PDFs, and folders that directly contain images."""
    found = []

    def visit(folder):
        try:
            items = list(os.scandir(folder))
        except OSError:
            return
        images = False
        for item in items:
            if item.name.startswith((".", "$")) or item.name == "__MACOSX":
                continue
            try:
                if item.is_dir():
                    if not item.is_symlink():
                        visit(item.path)
                elif is_book_file(item.name):
                    if not item.name.lower().endswith(".epub") or is_comic(item.path):
                        found.append(Book.at(item.path, root))
                elif is_page(item.name):
                    images = True
            except OSError:
                continue
        if images:
            found.append(Book.at(folder, root))
    visit(str(root))
    return sorted(found, key=lambda b: names.natural(b.id))


def spreads(sizes, double, solo):
    """Groups pages for two-page view. Landscape pages and `solo` pages stand alone."""
    if not double:
        return [[i] for i in range(len(sizes))]

    def alone(i):
        return i in solo or sizes[i][0] > sizes[i][1]
    result, i = [], 0
    while i < len(sizes):
        pair = i + 1 < len(sizes) and not alone(i) and not alone(i + 1)
        result.append([i, i + 1] if pair else [i])
        i += len(result[-1])
    return result


def content(image):
    """The part of a page inside its empty border, as fractions (left, top, right, bottom). The whole page when unsure."""
    whole = (0.0, 0.0, 1.0, 1.0)
    w, h = 200, max(4, min(600, image.height * 200 // max(image.width, 1)))
    px = image.convert("L").resize((w, h), Image.Resampling.BOX).tobytes()
    corners = [px[w + 1], px[2 * w - 2], px[(h - 2) * w + 1], px[(h - 1) * w - 2]]
    if max(corners) - min(corners) >= 40:   # art bleeds off the page
        return whole
    paper = sum(corners) / 4
    busy = px.translate(bytes(abs(level - paper) > 40 for level in range(256)))   # in C: a loop over the pixels here would stall a page turn
    # A few stray pixels (dust, page edge shadows) don't count as content.
    rows = [y for y in range(h) if sum(busy[y * w:(y + 1) * w]) > w // 50]
    columns = [x for x in range(w) if sum(busy[x::w]) > h // 50]
    # Never cut more than a quarter from a side: that is composition, not margin.
    if not rows or not columns or rows[0] >= h / 4 or rows[-1] <= h * 3 / 4 or columns[0] >= w / 4 or columns[-1] <= w * 3 / 4:
        return whole
    return (max(0, columns[0] / w - .01), max(0, rows[0] / h - .01), min(1, (columns[-1] + 1) / w + .01), min(1, (rows[-1] + 1) / h + .01))


# ---------------------------------------------------------------- pages
TEMPORARY = Path(tempfile.gettempdir()) / "Tanko"


def _running(pid):
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
        return True
    import ctypes
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
    if not handle:
        return False
    running = kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 0x102   # still going
    kernel.CloseHandle(ctypes.c_void_p(handle))
    return running


def clean_up():
    """Removes pages left behind by a copy of the app that no longer runs."""
    if TEMPORARY.is_dir():
        for folder in TEMPORARY.iterdir():
            if folder.name.isdigit() and int(folder.name) != os.getpid() and not _running(int(folder.name)):
                shutil.rmtree(folder, ignore_errors=True)


def load(source, longest=None):
    """An upright RGB image, at most `longest` pixels on its long side."""
    with Image.open(source) as image:
        if longest and image.format == "JPEG":
            image.draft("RGB", (longest, longest))   # decodes small copies much faster
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            paper = Image.new("RGB", image.size, "white")
            paper.paste(image, mask=image.getchannel("A"))
            image = paper
        elif image.mode.startswith("I") or image.mode == "F":   # 16-bit greys
            image = image.point(lambda v: v / 256).convert("L").convert("RGB") if image.mode.startswith("I;16") else image.convert("L").convert("RGB")
        else:
            image = image.convert("RGB")
        if longest and max(image.size) > longest:
            image.thumbnail((longest, longest), Image.Resampling.LANCZOS)
        return image


def _size(path):
    try:
        with Image.open(path) as image:
            w, h = image.size
            return (h, w) if image.getexif().get(0x0112, 1) >= 5 else (w, h)
    except Exception:  # noqa: BLE001 — a damaged page keeps its place in the book
        return 2, 3


class ImagePages:
    def __init__(self, paths, folder=None):
        self.folder = folder
        if not paths:
            self.close()
            raise BookError("No pages were found in this file.")
        self.paths, self.sizes = paths, [_size(p) for p in paths]

    def image(self, i):
        w, h = self.sizes[i]
        # Full detail helps text recognition, but huge scans are capped. Tall webtoon strips are left alone.
        return load(self.paths[i], None if h > w * 3 else 4096)

    def thumbnail(self, i, longest):
        return load(self.paths[i], longest)

    def close(self):
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)


class PDFPages:
    lock = threading.Lock()   # PDFium works on one thing at a time

    def __init__(self, path):
        import pypdfium2
        try:
            with self.lock:
                self.document = pypdfium2.PdfDocument(path)
                self.sizes = [self.document.get_page_size(i) for i in range(len(self.document))]
        except pypdfium2.PdfiumError as e:
            raise BookError("This PDF couldn’t be opened. " + ("It is password-protected." if "assword" in str(e) else "It appears to be damaged.")) from e
        if not self.sizes:
            raise BookError("No pages were found in this file.")

    def image(self, i):
        return self.thumbnail(i, 3000)

    def thumbnail(self, i, longest):
        with self.lock:
            page = self.document[i]
            image = page.render(scale=longest / max(self.sizes[i])).to_pil().convert("RGB")
            page.close()
            return image

    def close(self):
        with self.lock:
            self.document.close()


def open_book(path):
    """The pages of a book. Slow (extracts archives): call off the main thread."""
    path = Path(path)
    if not path.exists():
        raise BookError("This file couldn’t be opened. It may have been moved or deleted.")
    try:
        if path.is_dir():
            return ImagePages(image_files(path))
        if path.suffix.lower() == ".pdf":
            return PDFPages(str(path))
        (TEMPORARY / str(os.getpid())).mkdir(parents=True, exist_ok=True)
        folder = tempfile.mkdtemp(dir=TEMPORARY / str(os.getpid()))
        pages, texts = [], {}
        try:
            for index, name, read in archive.files(path):
                if is_page(name):
                    # Named by index, never by the archive's own path, so nothing can escape the folder.
                    target = os.path.join(folder, str(index))
                    with open(target, "wb") as f:
                        for data in read():
                            f.write(data)
                    pages.append((name, target))
                elif path.suffix.lower() == ".epub":
                    _collect(name, read, texts)
            return ImagePages([p for _, p in _in_order(pages, texts)], folder)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
    except (archive.Unreadable, OSError) as e:
        raise BookError(f"This file couldn’t be opened. {e}") from e


def _in_order(pages, texts):
    """Archive order means nothing: by name, or by the order of an EPUB's spine."""
    pages = sorted(pages, key=lambda p: names.natural(p[0]))
    order = {n: i for i, n in reversed(list(enumerate(epub_images(texts)[0])))} if texts else {}
    shown = sorted((p for p in pages if p[0] in order), key=lambda p: order[p[0]])
    return shown or pages


def cover(path, page, longest):
    """Small cover image, without extracting the whole book."""
    import io
    path = Path(path)
    if path.is_dir():
        found = image_files(path)
        return load(found[page if page < len(found) else 0], longest) if found else None
    if path.suffix.lower() == ".pdf":
        pdf = PDFPages(str(path))
        try:
            return pdf.thumbnail(min(page, len(pdf.sizes) - 1), longest)
        finally:
            pdf.close()
    pages, texts = [], {}
    for index, name, read in archive.files(path):
        if is_page(name):
            pages.append((name, index))
        elif path.suffix.lower() == ".epub":
            _collect(name, read, texts)
    pages = _in_order(pages, texts)
    if not pages:
        return None
    wanted = pages[page if page < len(pages) else 0][1]
    for index, _, read in archive.files(path):
        if index == wanted:
            return load(io.BytesIO(b"".join(read())), longest)


# ---------------------------------------------------------------- EPUB
def _collect(name, read, texts):
    if name.lower().endswith((".opf", ".xhtml", ".html", ".htm", ".xml")):
        data = b"".join(read())
        if len(data) < 4 << 20:
            texts[name] = data


def _xml(data):
    if b"<!ENTITY" in data:   # never expanded: a way to fill the memory
        return None
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        return None


def epub_images(texts):
    """Image paths in reading order, and how many spine pages have no image."""
    opf = next((n for n in texts if n.lower().endswith(".opf")), None)
    package = _xml(texts[opf]) if opf else None
    if package is None:
        return [], 0

    def resolve(href, origin):
        parts = origin.split("/")[:-1]
        for piece in urllib.parse.unquote(href).split("/"):
            if piece == "..":
                parts[-1:] = []
            elif piece not in (".", ""):
                parts.append(piece)
        return "/".join(parts)
    hrefs = {e.get("id"): e.get("href") for e in package.iter() if e.tag.endswith("}item") or e.tag == "item"}
    paths, text_pages = [], 0
    for ref in package.iter():
        if not (ref.tag.endswith("}itemref") or ref.tag == "itemref") or not hrefs.get(ref.get("idref")):
            continue
        page = resolve(hrefs[ref.get("idref")], opf)
        if is_page(page):
            paths.append(page)
        elif page in texts:
            html = texts[page].decode("utf-8", "replace")
            found = [resolve(h, page) for h in re.findall(r"<(?:img|image)\b[^>]*?(?:src|xlink:href|href)\s*=\s*[\"']([^\"']+)[\"']", html, re.I)]
            found = [p for p in found if is_page(p)]
            text_pages += not found
            paths += [p for p in dict.fromkeys(found) if p not in paths]
    return paths, text_pages


_verdicts = {}


def is_comic(path):
    """Novels are EPUBs too; only picture books belong in the library."""
    key = path, os.path.getmtime(path)
    if key not in _verdicts:
        texts = {}
        try:
            for _, name, read in archive.files(path):
                _collect(name, read, texts)
        except (archive.Unreadable, OSError):
            pass
        paths, text_pages = epub_images(texts)
        _verdicts[key] = len(paths) >= 3 and text_pages * 3 < len(paths)
    return _verdicts[key]


# ---------------------------------------------------------------- facts inside a file
def probe(path):
    """Page count and ComicInfo.xml (written by many manga tools). None when unreadable. Call off the main thread."""
    path, out = Path(path), {"pages": 0}
    try:
        if path.is_dir():
            out["pages"] = len(image_files(path))
            info = path / "ComicInfo.xml"
            if info.is_file():
                apply_comic_info(info.read_bytes(), out)
        elif path.suffix.lower() == ".pdf":
            pdf = PDFPages(str(path))
            out["pages"] = len(pdf.sizes)
            pdf.close()
        else:
            for _, name, read in archive.files(path):
                if is_page(name):
                    out["pages"] += 1
                elif name.replace("\\", "/").split("/")[-1].lower() == "comicinfo.xml":
                    apply_comic_info(b"".join(read())[:1 << 20], out)
        return out
    except (archive.Unreadable, BookError, OSError):
        return None


def apply_comic_info(data, out):
    root = _xml(data)
    if root is None:
        return

    def text(name):
        return (root.findtext(name) or "").strip()

    def number(name):
        try:
            return float(text(name))
        except ValueError:
            return None
    out["series"], out["title"] = text("Series"), text("Title")
    out["number"] = number("Volume") if number("Volume") is not None else number("Number")
    if out["number"] and out["number"] >= 1900:   # some tools put the year in Volume
        out["number"] = number("Number")
    out["year"] = int(number("Year")) if number("Year") else None
    out["language"] = text("LanguageISO")[:2].lower()
    out["artists"] = list(dict.fromkeys(p for t in (text("Penciller"), text("Writer")) if t for p in metadata.people(t)))
    out["right_to_left"] = {"YesAndRightToLeft": True, "No": False}.get(text("Manga"))
