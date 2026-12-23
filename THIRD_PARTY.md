# Third-party components

Tankō is free software under the **GNU General Public License v3.0 or later** (see [LICENSE](LICENSE)).

## Mac version

It uses only what macOS already contains (AppKit, SwiftUI, PDFKit, Vision, libarchive). Nothing else is bundled.

## Windows version

The app carries the full licence text of everything it bundles in `_internal\licenses`, with the list of versions.

| Component | Role | Licence |
|---|---|---|
| [Python](https://www.python.org/) | Runs Tankō; embeds OpenSSL, libffi, zlib, SQLite and others, and Microsoft's C++ runtime | PSF License; the others follow it in `licenses\Python` |
| [Qt](https://www.qt.io/) and [PySide6](https://pypi.org/project/PySide6-Essentials/) | Interface | LGPL-3.0. Qt's libraries are separate files that can be replaced. [Source code](https://download.qt.io/official_releases/QtForPython/pyside6/) |
| [Pillow](https://pypi.org/project/pillow/) | Images | MIT-CMU; its embedded libraries' licences are in its licence file |
| [pillow-heif](https://pypi.org/project/pillow-heif/), with libheif, libde265 and x265 | HEIC images | BSD-3-Clause; LGPL-3.0; LGPL-3.0; GPL-2.0-or-later |
| [pillow-jxl-plugin](https://pypi.org/project/pillow-jxl-plugin/), with libjxl | JPEG XL images | GPL-3.0-or-later; BSD-3-Clause |
| [oneocr](https://pypi.org/project/oneocr/) | Calls the Snipping Tool's text recognition | MIT |
| [PyWinRT](https://pypi.org/project/winrt-runtime/) | Calls Windows' built-in text recognition | MIT |
| [pypdfium2](https://pypi.org/project/pypdfium2/) with [PDFium](https://pdfium.googlesource.com/pdfium/) | PDF | Apache-2.0 or BSD-3-Clause |
| [pykakasi](https://pypi.org/project/pykakasi/), with jaconv, Deprecated and wrapt | Romaji, for searching Japanese titles | GPL-3.0-or-later; MIT; MIT; BSD |
| [PyInstaller](https://pyinstaller.org/) | Starts the bundled Python | GPL-2.0-or-later, with an exception for bundled programs |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | The installer | Inno Setup License |

RAR, 7Z and TAR files are read with Windows' own copy of libarchive, and text with the Snipping Tool installed on the PC or
Windows' own recognition. None of these is distributed with Tankō.

## Works with, not included

| Program | Role | Licence |
|---|---|---|
| [Uyomi](https://github.com/JosiolaMenace/Uyomi) | Optional word lookup | GPL-3.0-or-later |
| [Anki](https://apps.ankiweb.net/) with [AnkiConnect](https://ankiweb.net/shared/info/2055492159) | Flashcards, through Uyomi | AGPL-3.0 / GPL-3.0 |
