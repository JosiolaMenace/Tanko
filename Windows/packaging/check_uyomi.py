"""Checks that a real Uyomi answers Tankō (its text recognition needs more than GitHub's machines have, so no word is read).

    python packaging/check_uyomi.py <Uyomi folder>
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from PySide6.QtCore import QCoreApplication  # noqa: E402

from tanko.words import Uyomi, is_uyomi  # noqa: E402

folder = Path(sys.argv[1]).resolve()
assert is_uyomi(folder), "not recognised as Uyomi's source folder"
app, uyomi, answers = QCoreApplication([]), Uyomi(folder), {}
uyomi.ask("hello", lambda a: answers.update(hello=a))
uyomi.ask("page", lambda a: answers.update(page=a), b"\xff" * (400 * 600 * 4), page="1", width=400, height=600)
end = time.monotonic() + 120
while len(answers) < 2 and time.monotonic() < end:
    app.processEvents()
    time.sleep(.01)
print(answers)
assert "delay" in answers.get("hello", {}), "no answer"
assert answers.get("page"), "the page was not received"
assert not uyomi.stopped
uyomi.stop()
