# PyInstaller recipe: builds dist\Tanko\ (Tanko.exe and its libraries). See build.ps1.
# A folder rather than a single file: it starts faster, and Qt's files (LGPL) stay replaceable.
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules
from PySide6.QtCore import qVersion

sys.path.insert(0, SPECPATH)
from bundle_licenses import collect as collect_licenses  # noqa: E402

WINDOWS = Path(SPECPATH).parent
ROOT = WINDOWS.parent
VERSION = re.search(r'__version__ = "(.+)"', (WINDOWS / "tanko" / "__init__.py").read_text(encoding="utf-8")).group(1)
ICON = str(WINDOWS / "packaging" / "tanko.ico")


def useless(dest):
    """Files Tankō never uses: software OpenGL, networking, and translations other than the buttons'."""
    d = dest.replace("\\", "/").lower()
    name = d.rsplit("/", 1)[-1]
    return (name in ("opengl32sw.dll", "qt6network.dll") or "/plugins/tls/" in d or "/plugins/networkinformation/" in d
            or ("pyside6/translations/" in d and not name.startswith("qtbase_")))


app = Analysis([str(WINDOWS / "packaging" / "app_main.py")], pathex=[str(WINDOWS)],
               binaries=collect_dynamic_libs("pypdfium2_raw"),
               datas=[(ICON, "."), (str(ROOT / "Source" / "Resources" / "uyomi_helper.py"), "."), (str(ROOT / "LICENSE"), "."),
                      (str(ROOT / "THIRD_PARTY.md"), "."), *collect_data_files("pykakasi"), *collect_data_files("pypdfium2"),
                      *collect_data_files("pypdfium2_raw")],
               hiddenimports=collect_submodules("winrt"),
               excludes=["tkinter", "numpy", "pytest", "PyInstaller", "PySide6.QtNetwork"])
app.binaries = [entry for entry in app.binaries if not useless(entry[0])]
app.datas = [entry for entry in app.datas if not useless(entry[0])]
app.datas += collect_licenses((app,), WINDOWS / "build" / "licenses", VERSION, qVersion())
exe = EXE(PYZ(app.pure), app.scripts, [], exclude_binaries=True, name="Tanko", icon=ICON, console=False,
          version=str(WINDOWS / "packaging" / "version_info.txt"))
COLLECT(exe, app.binaries, app.datas, name="Tanko")
