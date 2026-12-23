"""Streams files out of zip, rar, 7z and tar archives with libarchive, which Windows 10 and 11 include (as archiveint.dll,
the library behind tar.exe). Zip files that it cannot read, or a system without it, fall back to Python's own zipfile."""
import ctypes
import os
import sys
import zipfile
from ctypes import c_char_p, c_int, c_size_t, c_ssize_t, c_uint, c_void_p, c_wchar_p
from functools import lru_cache

EOF, WARN, DIRECTORY = 1, -20, 0o040000
CHUNK = 1 << 18


class Unreadable(Exception):
    pass


@lru_cache(1)
def _library():
    if sys.platform == "win32":
        path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "archiveint.dll")
    else:
        path = "/usr/lib/libarchive.2.dylib" if sys.platform == "darwin" else "libarchive.so.13"
        import locale
        locale.setlocale(locale.LC_CTYPE, "en_US.UTF-8")   # without it, libarchive can't return Japanese names
    lib = ctypes.CDLL(path)
    for name, result, arguments in [
        ("archive_read_new", c_void_p, []), ("archive_read_free", c_int, [c_void_p]),
        ("archive_read_support_filter_all", c_int, [c_void_p]), ("archive_read_support_format_all", c_int, [c_void_p]),
        ("archive_read_open_filename_w", c_int, [c_void_p, c_wchar_p, c_size_t]),
        ("archive_read_open_filename", c_int, [c_void_p, c_char_p, c_size_t]),
        ("archive_read_next_header", c_int, [c_void_p, ctypes.POINTER(c_void_p)]),
        ("archive_read_data", c_ssize_t, [c_void_p, c_void_p, c_size_t]),
        ("archive_error_string", c_char_p, [c_void_p]), ("archive_entry_filetype", c_uint, [c_void_p]),
        ("archive_entry_pathname_w", c_wchar_p, [c_void_p]), ("archive_entry_pathname", c_char_p, [c_void_p]),
        ("archive_entry_pathname_utf8", c_char_p, [c_void_p]),
    ]:
        function = getattr(lib, name)
        function.restype, function.argtypes = result, arguments
    return lib


def _name(lib, entry, index):
    if sys.platform == "win32" and (wide := lib.archive_entry_pathname_w(entry)):
        return wide
    raw = lib.archive_entry_pathname(entry) or lib.archive_entry_pathname_utf8(entry) or str(index).encode()
    for encoding in ("utf-8", "cp932"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def files(path):
    """Yields (index, name, read) for each regular file; read() returns an iterator of its bytes, before the next one is asked for."""
    if zipfile.is_zipfile(path):
        yield from _zip(path)
        return
    try:
        lib = _library()
    except (OSError, AttributeError) as e:
        raise Unreadable("This kind of archive needs a recent version of Windows 10 or 11.") from e
    archive = lib.archive_read_new()

    def failure():
        return Unreadable((lib.archive_error_string(archive) or b"Unknown archive error.").decode("utf-8", "replace"))
    try:
        lib.archive_read_support_filter_all(archive)
        lib.archive_read_support_format_all(archive)
        opened = (lib.archive_read_open_filename_w(archive, str(path), CHUNK) if sys.platform == "win32"
                  else lib.archive_read_open_filename(archive, os.fsencode(path), CHUNK))
        if opened != 0:
            raise failure()
        buffer, entry, index = ctypes.create_string_buffer(CHUNK), c_void_p(), -1

        def read():
            while n := lib.archive_read_data(archive, buffer, CHUNK):
                if n < 0:
                    raise failure()
                yield buffer.raw[:n]
        while (status := lib.archive_read_next_header(archive, ctypes.byref(entry))) != EOF:
            if status < WARN:
                raise failure()
            index += 1
            if lib.archive_entry_filetype(entry) & 0o170000 != DIRECTORY:
                yield index, _name(lib, entry, index), read
    finally:
        lib.archive_read_free(archive)


def _zip(path):
    try:
        with zipfile.ZipFile(path) as z:
            for index, info in enumerate(z.infolist()):
                if info.is_dir():
                    continue
                name = info.filename
                if not info.flag_bits & 0x800:   # not marked as UTF-8: often Japanese, sometimes unmarked UTF-8
                    raw = name.encode("cp437", "replace")
                    for encoding in ("utf-8", "cp932"):
                        try:
                            name = raw.decode(encoding)
                            break
                        except UnicodeDecodeError:
                            pass

                def read(info=info):
                    with z.open(info) as f:
                        while data := f.read(CHUNK):
                            yield data
                yield index, name.replace("\\", "/"), read
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as e:   # RuntimeError: password
        raise Unreadable(str(e)) from e
