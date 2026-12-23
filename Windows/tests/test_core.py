"""The same checks as the Mac version (Source/Sources/TankoCheck), plus the files only Windows opens differently."""
import io
import re
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from tanko import books, known, metadata, names, works
from tanko.metadata import number_text

P, W = (2, 3), (4, 3)


@pytest.mark.parametrize("sizes, double, solo, want", [
    ([P] * 5, True, {0}, [[0], [1, 2], [3, 4]]), ([P, P, W, P, P], True, {0}, [[0], [1], [2], [3, 4]]),
    ([P] * 5, True, {0, 1}, [[0], [1], [2, 3], [4]]), ([P, W], False, set(), [[0], [1]])])
def test_spreads(sizes, double, solo, want):
    assert books.spreads(sizes, double, solo) == want


def shown(file):
    n = metadata.parse(file)
    return "|".join([n.name] + [s for s in (
        f"v{number_text(n.volume)}" if n.volume is not None else "", f"c{number_text(n.chapter)}" if n.chapter is not None else "",
        "+".join(n.artists), n.language or "", str(n.year or ""), n.label, f"“{n.subtitle}”" if n.subtitle else "") if s])


@pytest.mark.parametrize("file, want", [
    ("[Group] Yotsuba v01 (2009)", "Yotsuba|v1|2009"), ("Chapter 12", "|c12"), ("20th Century Boys 03", "20th Century Boys|v3"),
    ("よつばと! 第5巻", "よつばと!|v5|ja"), ("One Piece Tome 12", "One Piece|v12"), ("Akira", "Akira"), ("Yotsubato_T3", "Yotsubato|v3"),
    ("[浅野いにお] おやすみプンプン 第03巻", "おやすみプンプン|v3|浅野いにお|ja"), ("Naruto - Ch. 10.5", "Naruto|c10.5"),
    ("Berserk T01 (Miura) (2004) [Digital-1699] [Manga FR] (PapriKa+)", "Berserk|v1|Miura|fr|2004"),
    ("GTO T21 (Fujisawa) (2019) [Digital-1417] (Goody) [Fixed]", "GTO|v21|Fujisawa|2019"),
    ("Le Journal De Mon Père - 02 - La Séparation - (Jirō Taniguchi) - [2560]", "Le Journal De Mon Père|v2|Jirō Taniguchi|“La Séparation”"),
    ("Le Monde d'Edena 1 - Sur l'Etoile", "Le Monde d'Edena|v1|“Sur l'Etoile”"), ("T03 - Ce qui est en haut", "|v3|“Ce qui est en haut”"),
    ("1976 - Arzach", "Arzach|1976"), ("One Piece v103 (2023) (Digital) (1r0n)", "One Piece|v103|2023"),
    ("Berserk v01 (Digital) (danke-Empire)", "Berserk|v1"), ("Eyeshield 21", "Eyeshield 21"), ("Eyeshield 21 - 05", "Eyeshield 21|v5"),
    ("[Urasawa Naoki] Monster vol.04", "Monster|v4|Urasawa Naoki"), ("Naruto v05 c040", "Naruto|v5|c40"),
    ("Dragon Ball Perfect Edition T02", "Dragon Ball|v2|Perfect Edition"), ("(一般コミック) [大場つぐみ×小畑健] DEATH NOTE 第07巻", "DEATH NOTE|v7|大場つぐみ+小畑健|ja"),
    ("Akira - Katsuhiro Otomo", "Akira|Katsuhiro Otomo"), ("第3話", "|c3|ja"), ("Death Note (Obata, Takeshi) (2006)", "Death Note|Takeshi Obata|2006")])
def test_file_names(file, want):
    assert shown(file) == want


@pytest.mark.parametrize("a, b, same", [
    ("よつばと!", "Yotsubato", True), ("Bonne Nuit Punpun!", "Bonne nuit Punpun", True), ("ベルセルク", "Berserk", False),
    ("L'Incal", "Avant l'Incal", False), ("Le Journal de mon père", "Journal de mon pere", True), ("Dr. Slump", "Dr Slump", True)])
def test_keys(a, b, same):
    assert (names.key(a) == names.key(b)) == same


@pytest.mark.parametrize("a, b, same", [
    ("Miura", "三浦建太郎", True), ("Kentaro Miura", "Miura Kentarō", True), ("Asano", "浅野いにお", True), ("Inio Asano", "浅野いにお", True),
    ("Jiro Taniguchi", "Jirō Taniguchi", True), ("Kiyohiko Azuma", "あずまきよひこ", True), ("Miura", "Asano", False),
    ("Naoki Urasawa", "Naoko Takeuchi", False)])
def test_people(a, b, same):
    assert names.same_person(a, b) == same


def test_search():
    assert known.artist("鳥山明") == "Akira Toriyama"
    assert names.matches("berzerk", ["Berserk"]) and names.matches("yotsuba", ["よつばと!"])
    assert names.matches("asano punpun", ["Bonne nuit Punpun", "Inio Asano"]) and not names.matches("naruto", ["Berserk", "Kentaro Miura"])
    assert metadata.ranges(metadata.missing([1, 2, 5, 6, 9])) == "3–4, 7–8"


def organise(paths, fix=None):
    root = Path("/r")
    return works.organise([books.Book.at(root / p, root) for p in paths], corrections=fix, preferred=["fr", "en"])


def shape(catalog):
    return [f"{w.title} [{', '.join(w.artists)}] " + " ".join(f"{e.language or '?'}:{len(e.books)}" for e in w.editions) for w in catalog.works]


def test_organise():
    assert shape(organise([
        "French/Bonne nuit Punpun/Bonne Nuit Punpun! T01 (Asano) (2012) [Manga FR].cbz", "French/Bonne nuit Punpun/Bonne Nuit Punpun! T02 (Asano) (2012) [Manga FR].cbz",
        "Japanese/おやすみプンプン/[浅野いにお] おやすみプンプン 第01巻", "French/GTO - Great Teacher Onizuka/GTO T01 (Fujisawa) (2017).cbz", "French/GTO - Great Teacher Onizuka/GTO T02 (Fujisawa) (2017).cbz",
        "GTO v03.cbz", "BD/Moebius/L'Incal/T01 - L'incal noir.cbr", "BD/Moebius/L'Incal/HS - Les mystères.cbr", "BD/Moebius/Avant l'Incal/(Avant) T01 - Avant l'incal.cbr",
        "BD/Moebius/Arzak/1976 - Arzach", "BD/Moebius/Arzak/1977-1981 Arzach (rajout réedition)/couleur", "Japanese/よつばと!/[あずまきよひこ] よつばと! 第05巻/見開き",
        "Japanese/よつばと!/[あずまきよひこ] よつばと! 第05巻", "Yotsubato_T3.pdf", "Berserk T01 (Miura) (2004).cbz", "Berserck T02 (Miura) (2004).cbz", "ベルセルク 第03巻.zip",
    ])) == ["Arzak [Moebius] fr:2", "Avant l'Incal [Moebius] fr:1", "Berserk [Kentaro Miura] ja:3", "Bonne nuit Punpun [Inio Asano] fr:2 ja:1",
            "GTO - Great Teacher Onizuka [Toru Fujisawa] fr:3", "L'Incal [Moebius] fr:2", "よつばと! [Kiyohiko Azuma] ja:3"]
    assert shape(organise(["Stuff/Naruto v01.cbz", "Stuff/Naruto v02.cbz", "Stuff/Bleach v01.cbz", "Stuff/Foo.cbz"])) == [
        "Bleach [Tite Kubo] ?:1", "Foo [] ?:1", "Naruto [Masashi Kishimoto] ?:2"]
    assert shape(organise(["Books/Ren Asagiri/Paper Harbour v01 (Ren Asagiri) [EN].cbz", "Books/Ren Asagiri/Paper Harbour v02 (Ren Asagiri) [EN].cbz"])) == [
        "Paper Harbour [Ren Asagiri] en:2"]
    assert len(organise(["Dragon Ball/01.cbz", "Dragon Ball Z/01.cbz", "Dragon Ball Super/01.cbz"]).works) == 3


def test_corrections():
    two = ["French/Bonne nuit Punpun/T01 (Asano) (2012).cbz", "Japanese/おやすみプンプン/第01巻"]
    assert len(organise(two, {"apart": [organise(two).works[0].groups]}).works) == 2
    other = ["French/Le Truc/T01 (Zed) (2012).cbz", "Japanese/なにか/第01巻"]
    assert len(organise(other).works) == 2
    assert len(organise(other, {"together": [[w.id for w in organise(other).works]]}).works) == 1


def test_comic_info():
    out = {}
    books.apply_comic_info(b"<ComicInfo><Series>Foo</Series><Number>3</Number><Writer>A B, C D</Writer><LanguageISO>fr-FR</LanguageISO>"
                           b"<Manga>YesAndRightToLeft</Manga></ComicInfo>", out)
    assert (out["series"], out["number"], out["artists"], out["language"], out["right_to_left"]) == ("Foo", 3, ["A B", "C D"], "fr", True)


def test_known_list_is_the_mac_one():
    swift = (Path(__file__).parents[2] / "Source/Sources/TankoCore/Known.swift").read_text(encoding="utf-8")
    assert len(known.WORKS) == len([line for line in swift.split('"""')[1].splitlines() if " = " in line])
    assert dict(re.findall(r'"([^"]+)": "([^"]+)"', swift)) == known.NATIVE


# ---------------------------------------------------------------- real files
def png(n):
    out = io.BytesIO()
    Image.new("RGB", (20 + n, 30), (n * 40, 0, 0)).save(out, "PNG")
    return out.getvalue()


NAMES = ["第1話/10.png", "第1話/2.png", "第1話/1.png"]   # pages must come out as 1, 2, 10
FILES = {name: png(i) for i, name in enumerate(NAMES)}


def pack(kind, folder):
    source = folder / "source"
    for name, data in FILES.items():
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_bytes(data)
    target = folder / f"本.{kind}"
    if kind == "folder":
        return source / "第1話"
    if kind == "cbz":
        with zipfile.ZipFile(target, "w") as z:
            for name, data in FILES.items():
                z.writestr(name, data)
    elif kind == "cbt":
        with tarfile.open(target, "w") as t:
            t.add(source / "第1話", "第1話")
    elif kind == "cb7":
        seven = shutil.which("7z") or shutil.which("7zz")
        command = [seven, "a", "-t7z", str(folder / "a.7z"), "第1話"] if seven else ["bsdtar", "-a", "-cf", str(folder / "a.7z"), "第1話"]
        if not seven and not shutil.which("bsdtar"):
            pytest.skip("nothing here makes 7z files")
        subprocess.run(command, cwd=source, check=True, capture_output=True)
        (folder / "a.7z").rename(target)
    elif kind == "cbr":
        rar = shutil.which("rar") or next((str(p) for p in [Path(r"C:\Program Files\WinRAR\Rar.exe")] if p.exists()), None)
        if not rar:
            pytest.skip("nothing here makes rar files")
        subprocess.run([rar, "a", "-r", str(folder / "a.rar"), "第1話"], cwd=source, check=True, capture_output=True)
        (folder / "a.rar").rename(target)
    return target


@pytest.mark.parametrize("kind", ["folder", "cbz", "cbt", "cb7", "cbr"])
def test_open(kind, tmp_path):
    path = pack(kind, tmp_path)
    pages = books.open_book(path)
    assert [s[0] for s in pages.sizes] == [22, 21, 20]
    assert pages.image(2).size == (20, 30)
    assert books.cover(path, 0, 400).size == (22, 30)
    assert books.probe(path)["pages"] == 3
    folder = pages.folder
    pages.close()
    assert folder is None or not Path(folder).exists()


@pytest.mark.parametrize("kind, pack_", [("heic", "HEIF"), ("jxl", "JXL")])
def test_newer_pictures(kind, pack_, tmp_path):
    folder = tmp_path / "Lanterns v01"
    folder.mkdir()
    for i in range(3):
        Image.new("RGB", (300, 440), (200, 40, 60 * i)).save(folder / f"{i}.{kind}", pack_)
    assert [b.title for b in books.scan(tmp_path)] == ["Lanterns v01"]
    pages = books.open_book(folder)
    assert pages.sizes == [(300, 440)] * 3 and abs(pages.image(2).getpixel((150, 200))[0] - 200) < 12
    assert books.cover(folder, 0, 100).size == (68, 100) and books.probe(folder)["pages"] == 3


def test_pdf(tmp_path):
    path = tmp_path / "本.pdf"
    Image.new("RGB", (200, 300), "white").save(path, save_all=True, append_images=[Image.new("RGB", (300, 200), "red")])
    pages = books.open_book(path)
    assert len(pages.sizes) == 2 and pages.image(0).size == (2000, 3000)
    assert pages.image(1).getpixel((5, 5))[0] > 200
    pages.close()


def test_epub(tmp_path):
    path = tmp_path / "book.epub"
    with zipfile.ZipFile(path, "w") as z:
        order = ["c", "a", "b"]
        z.writestr("OEBPS/content.opf", "<package xmlns='http://www.idpf.org/2007/opf'><manifest>"
                   + "".join(f"<item id='{p}' href='{p}.xhtml'/>" for p in order) + "</manifest><spine>"
                   + "".join(f"<itemref idref='{p}'/>" for p in order) + "</spine></package>")
        for i, p in enumerate(order):
            z.writestr(f"OEBPS/{p}.xhtml", f"<html><img src='img/{p}.png'/></html>")
            z.writestr(f"OEBPS/img/{p}.png", png(i))
    assert books.is_comic(str(path))
    pages = books.open_book(path)
    assert [s[0] for s in pages.sizes] == [20, 21, 22]
    pages.close()


def test_broken_files(tmp_path):
    for name in ("bad.cbz", "bad.cbr", "bad.pdf"):
        (tmp_path / name).write_bytes(b"not a book")
        with pytest.raises(books.BookError):
            books.open_book(tmp_path / name)
        assert books.probe(tmp_path / name) is None
    with pytest.raises(books.BookError):
        books.open_book(tmp_path / "gone.cbz")


def test_scan(tmp_path):
    for name in ("Série/Tome 1.cbz", "Série/Tome 10.cbz", "Série/Tome 2.cbz", "Série/notes.txt", "Autre/第01巻/1.png"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(png(0) if name.endswith("png") else b"")
    found = books.scan(tmp_path)
    assert [b.title for b in found] == ["第01巻", "Tome 1", "Tome 2", "Tome 10"]
    assert found[0].folders == ("Autre",)


def test_margins():
    page = Image.new("L", (400, 600), 255)
    page.paste(0, (40, 60, 360, 540))
    left, top, right, bottom = books.content(page)
    assert abs(left - .09) < .02 and abs(top - .09) < .02 and abs(right - .91) < .02 and abs(bottom - .91) < .02
    assert books.content(Image.new("L", (400, 600), 255)) == (0, 0, 1, 1)
