"""Reads the text of drawn pages for real. Windows only.

    python packaging/check_text.py [Tanko.exe]          through the built app when given
    python packaging/check_text.py --engine             which engine reads, and with what result
"""
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parents[1]))
from tanko import recognition  # noqa: E402

work = Path(tempfile.mkdtemp())
FONTS = Path(r"C:\Windows\Fonts")


def page(name, draw):
    image = Image.new("RGB", (900, 1300), "white")
    draw(ImageDraw.Draw(image))
    image.save(work / name)
    return work / name


def english(d):
    f = ImageFont.truetype(FONTS / "arial.ttf", 40)
    d.text((80, 100), "The last train", font=f, fill="black")
    d.text((80, 150), "has already left", font=f, fill="black")


def japanese():
    return next((ImageFont.truetype(FONTS / n, 44) for n in ("YuGothM.ttc", "msgothic.ttc", "meiryo.ttc") if (FONTS / n).exists()), None)


def vertical(d):
    f = japanese()
    for x, text in ((760, "朝までに"), (700, "海が見たい"), (200, "静かだね")):
        for i, c in enumerate(text):
            d.text((x, 200 + i * 50), c, font=f, fill="black")


pages = [("en", page("english.png", english), "The last train has already left")]
if japanese():
    pages.append(("ja", page("vertical.png", vertical), "朝までに海が見たい\n静かだね"))

if sys.argv[1:] == ["--engine"]:
    for kind in (recognition.SnippingTool, recognition.BuiltIn):
        for language, file, want in pages:
            try:
                start = time.monotonic()
                engine, image = kind(work / "files", language), Image.open(file).convert("RGB")
                ready = time.monotonic()
                lines = engine.read(image)
                text = "".join(c[0] for c in recognition.arrange(lines, *image.size, language == "ja")).strip()
                print(f"{kind.__name__} {language}: {text!a} {'as drawn' if text == want else 'NOT as drawn'} "
                      f"(start {ready - start:.1f} s, read {time.monotonic() - ready:.1f} s)", flush=True)
            except Exception:  # noqa: BLE001
                print(kind.__name__, language, "unavailable:", traceback.format_exc().splitlines()[-1].encode("ascii", "replace").decode(), flush=True)
else:
    for language, file, want in pages:
        target = work / "out.txt"
        code = subprocess.run([sys.argv[1], "--read-text", str(file), str(target), language, "yes" if language == "ja" else "no"], timeout=120).returncode
        text = target.read_text(encoding="utf-8").strip()
        print(language, code, ascii(text), flush=True)
        assert language != "en" or (code == 0 and text == want), "the English page wasn't read as drawn"
        assert code == 0 or text.startswith("To read text"), "no explanation"
