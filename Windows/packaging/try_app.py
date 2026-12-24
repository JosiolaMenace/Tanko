"""Starts the built app like a reader would, and checks that it opens every kind of book. Windows only.

    python packaging/try_app.py <Tanko.exe> <folder for the pictures>
"""
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageGrab

exe, pictures = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
work = Path(tempfile.mkdtemp())
shelf = work / "Books é 日本"
shelf.mkdir()
pages = []
for i in range(4):
    data = BytesIO()
    Image.new("RGB", (600, 900), (60 * i, 90, 120)).save(data, "PNG")
    pages.append((f"{i:02d}.png", data.getvalue()))
loose = work / "loose"
loose.mkdir()
for name, data in pages:
    (loose / name).write_bytes(data)
with zipfile.ZipFile(shelf / "Zip v01.cbz", "w") as z:
    for name, data in pages:
        z.writestr(name, data)
with tarfile.open(shelf / "Tar v01.cbt", "w") as t:
    for name, _ in pages:
        t.add(loose / name, name)
Image.open(loose / "00.png").save(shelf / "Pdf v01.pdf", save_all=True, append_images=[Image.open(loose / n) for n, _ in pages[1:]])
subprocess.run(["7z", "a", str(shelf / "Seven v01.cb7"), *[str(loose / n) for n, _ in pages]], check=True, stdout=subprocess.DEVNULL)
rar = Path(os.environ["ProgramFiles"]) / "WinRAR" / "Rar.exe"
if rar.exists():
    subprocess.run([str(rar), "a", "-ep", "-inul", str(shelf / "Rar v01.cbr"), *[str(loose / n) for n, _ in pages]], check=True)
wanted = len(list(shelf.iterdir()))

env = {**os.environ, "TANKO_HOME": str(work / "home")}
data, local = work / "home" / "APPDATA", work / "home" / "LOCALAPPDATA"
data.mkdir(parents=True)
(data / "library.json").write_text(json.dumps({"folders": [str(shelf)]}), encoding="utf-8")


def run(name, *arguments, done):
    process = subprocess.Popen([str(exe), *arguments], env=env)
    try:
        end = time.monotonic() + 60
        while not done():
            assert process.poll() is None, f"{name}: the app stopped with code {process.returncode}"
            assert time.monotonic() < end, f"{name}: took too long"
            time.sleep(.25)
        time.sleep(3)
        pictures.mkdir(parents=True, exist_ok=True)
        ImageGrab.grab().save(pictures / f"screen-{name}.png")
        assert process.poll() is None
    finally:
        process.kill()
        process.wait()
    print(name, "ok", flush=True)


def probes():
    try:
        return json.loads((local / "probes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def states():
    try:
        return json.loads((data / "library.json").read_text(encoding="utf-8")).get("states", {})
    except OSError:   # Windows refuses it while the app is replacing the file: look again
        return {}


run("library", done=lambda: len(probes()) == wanted)
found = {Path(k.rsplit("|", 1)[0]).name: v["pages"] for k, v in probes().items()}
print(found)
assert set(found.values()) == {4}, found
for book in sorted(shelf.iterdir()):
    run(f"open{book.suffix}", str(book), done=lambda book=book: states().get(str(book), {}).get("count") == 4)
errors = local / "errors.txt"
assert not errors.exists(), errors.read_text(encoding="utf-8")
