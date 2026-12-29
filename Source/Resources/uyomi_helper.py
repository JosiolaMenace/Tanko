"""Runs Uyomi's own text recognition, dictionary and Anki code for Tankō, without Uyomi's windows.

Started by Tankō with Uyomi's Python:  python uyomi_helper.py <Uyomi folder>
Requests come on stdin, one JSON object per line ("bytes": n raw pixel bytes follow). Answers go to stdout, one JSON
object per line, with the request's "id". Nothing in Uyomi's folder, settings or dictionaries is changed.

Text recognition stays on the main thread, whose run loop Live Text needs; lookups and Anki each have their own, so a
page being read never delays a card, and a closed Anki never delays a lookup.
"""
import os
import sys

# This script's own folder is left out of the imports: in the built Windows app it holds Tankō's Python files, which
# Uyomi's Python must not load ("Module use of python313.dll conflicts with this version of Python").
HERE = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
sys.path = [p for p in sys.path if os.path.normcase(os.path.abspath(p or ".")) != HERE]

import html
import json
import queue
import re
import threading
import traceback
from collections import OrderedDict

out = os.fdopen(os.dup(1), "w", encoding="utf-8")
os.dup2(2, 1)   # a library that prints must not end up among the answers
# Requests are read from a copy of stdin, and stdin itself is left empty. On Windows, a library that looks at stdin while
# it loads would wait for the read under way to end: the first page was then only read once another request arrived.
requests = os.fdopen(os.dup(0), "rb")
os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
sys.path.insert(0, sys.argv[1])
out_lock = threading.Lock()


def answer(request, **values):
    with out_lock:
        out.write(json.dumps({"id": request["id"], **values}, ensure_ascii=False) + "\n")
        out.flush()


from uyomi.config import SETTINGS_FILE, Settings  # noqa: E402
from uyomi.i18n import set_language, tr  # noqa: E402

TAG = re.compile(r"(<span class='kw'>)(.*?)</span>", re.S)


class Session:
    """What depends on Uyomi's settings; made again when they change."""

    def __init__(self):
        from uyomi.anki import AnkiAdder, AnkiClient
        from uyomi.source import make_source
        self.stamp = self.now()
        self.s = s = Settings.load()
        set_language(s.language)
        self.source = make_source(s, timeout=2.0)
        url = os.environ.get("TANKO_ANKI_URL")   # tests only
        self.adder = AnkiAdder(make_source(s, timeout=15.0), *([AnkiClient(url)] if url else []),
                               format_name=s.anki_format, deck=s.anki_deck, known_query=s.anki_known_query)
        self.adder.dictionaries = self.dictionaries = (s.main_dictionary, s.backup_dictionary)
        self.adder.audio = s.anki_audio

    @staticmethod
    def now():
        try:
            return SETTINGS_FILE.stat().st_mtime_ns
        except OSError:
            return 0


session, session_lock = None, threading.Lock()


def current():
    global session
    with session_lock:
        if session is None or session.stamp != Session.now():
            session = Session()
        return session


# ---------------------------------------------------------------- pages
pages = OrderedDict()     # key -> uyomi.model.Page
engine = None


def read_page(request, pixels):
    global engine
    from PIL import Image

    from uyomi.engines import open_engine
    from uyomi.pipeline import ocr_image
    if engine is None:
        engine = open_engine(current().s.engine)[0]
    image = Image.frombytes("RGBX", (request["width"], request["height"]), pixels).convert("RGB")
    page = ocr_image(image, engine)
    pages[request["page"]] = page
    while len(pages) > 40:
        pages.popitem(last=False)
    answer(request, blocks=len(page.blocks), chars=sum(len(b.chars) for b in page.blocks), ms=round(page.ocr_ms))


# ---------------------------------------------------------------- cards
shown = {}      # number of the card -> what adding it to Anki needs (the last few cards)
cards = 0


def rect(page, box):
    left, top, right, bottom = box.bounds()
    return [left / page.width, top / page.height, (right - left) / page.width, (bottom - top) / page.height]


def example(ex):
    parts, at = [], 0
    for m in TAG.finditer(ex.jp_html):
        parts += [[ex.jp_html[at:m.start()], False], [m.group(2), True]]
        at = m.end()
    parts.append([ex.jp_html[at:], False])
    return {"text": [[html.unescape(re.sub(r"<[^>]+>", "", t)), k] for t, k in parts if t], "translation": ex.en}


def kanji_rows(use, term, reading):
    from uyomi.kanji import MAX_MEANINGS, kanji_chars, main_readings, split_reading
    entries = {}
    for c in kanji_chars(term):
        try:
            found = use.source.kanji_entries(c)
        except Exception:  # noqa: BLE001 — no kanji dictionary: the card goes without
            return []
        if found:
            entries[c] = found[0]
    split = split_reading(term, reading, entries)
    return [{"kanji": c, "meaning": ", ".join((entries[c].get("definitions") or [])[:MAX_MEANINGS]),
             "readings": [[r.text.replace(".", ""), r.same(split.used.get(c))]
                          for r in main_readings(entries[c], split.used.get(c))]}
            for c in kanji_chars(term) if c in entries]


# The bar of Uyomi's card, kept here so that it works with every version of Uyomi: rank up to which a word fills 10
# marks, 9, 8… and, for a word no frequency dictionary knows, its JLPT level.
BAR_RANKS = (500, 1000, 2000, 4000, 8000, 15000, 25000, 50000, 100000)
JLPT_BAR = {5: 9, 4: 8, 3: 7, 2: 6, 1: 5}


def frequency(rank, jlpt, news):
    """From 10, among the most common words, to 1, very rare. None when nothing is known."""
    if rank is not None:
        return 10 - sum(rank > limit for limit in BAR_RANKS)
    return JLPT_BAR.get(jlpt, 6 if news else None)


def card(use, page, hit, text, entries, index, senses=0):
    """The same choices as Uyomi's card (card.card_html), as data."""
    global cards
    from uyomi.app_card import entry_length
    from uyomi.card import (COMMONNESS, MAX_GLOSSES, MAX_SECOND, commonness, first_example, inflection_text,
                            split_dictionaries)
    from uyomi.jlpt import default_index
    from uyomi.yomitan import frequency_rank, inflection_rules, word_tags
    e = entries[index]
    hw = (e.get("headwords") or [{}])[0]
    term, reading = hw.get("term", ""), hw.get("reading", "")
    original = ((hw.get("sources") or [{}])[0]).get("originalText", "")
    main, second = split_dictionaries(e, *use.dictionaries)
    if not main:
        main, second = second, []
    known = frequency_rank(e)[0], default_index().entry_level(e), any(t.lower().startswith("news") for t in word_tags(e))
    common = commonness(*known)
    rules = inflection_rules(e)
    glosses = list(dict.fromkeys(g for s in second for g in s.glosses))
    others, labels = [], set()
    for i, other in enumerate(entries):
        o = (other.get("headwords") or [{}])[0]
        t, r = o.get("term", ""), o.get("reading", "")
        label = t if not r or r == t else f"{t} {r}"
        if i != index and t and label not in labels and (t, r or t) != (term, reading or term):
            labels.add(label)
            others.append({"index": i, "label": label})
    ex = first_example(main)
    length = entry_length(e)
    most = senses or use.s.card_senses   # Tankō may ask for more or fewer meanings than Uyomi shows
    cards += 1
    shown[cards] = (page, hit, text, entries, index, length)
    shown.pop(cards - 20, None)
    return {
        "card": cards, "term": term, "reading": reading if reading != term else "",
        "original": original if original != term else "", "inflection": inflection_text(rules) if rules else "",
        "note": tr("usually kana") if reading and reading != term and main and main[0].usually_kana else "",
        "common": common, "commonLabel": tr(COMMONNESS[common][1]) if common is not None else "",
        "frequency": frequency(*known), "rank": known[0],
        "senses": ["; ".join(s.glosses[:MAX_GLOSSES]) + ("; …" if len(s.glosses) > MAX_GLOSSES else "")
                   for s in main[:most]],
        "more": max(len(main) - most, 0), "second": " · ".join(glosses[:MAX_SECOND]),
        "example": example(ex) if ex else None, "others": others[:3], "kanji": kanji_rows(use, term, reading),
        "audio": use.s.card_audio,
        "boxes": [rect(page, c.area) for c in hit.block.span(hit.offset, length)],
    }


recent = OrderedDict()    # text -> entries


def spot(page, hit):
    """Which character of the page this is, as Uyomi tells one hover from the next."""
    return [next(i for i, block in enumerate(page.blocks) if block is hit.block), hit.offset]


def at(request):
    """The character under the pointer, without looking anything up."""
    page = pages.get(request["page"])
    hit = page.hit(request["x"] * page.width, request["y"] * page.height) if page else None
    answer(request, key=spot(page, hit) if hit else None)


def hover(request):
    use = current()
    page = pages.get(request["page"])
    hit = page.hit(request["x"] * page.width, request["y"] * page.height) if page else None
    if hit is None:
        return answer(request)
    text, key = hit.text(use.s.scan_length), id(use)
    here = {"here": rect(page, hit.char.area), "vertical": hit.block.vertical, "key": spot(page, hit)}
    entries = recent.get((key, text))
    if entries is None:
        entries = use.source.term_entries(text)
        recent[(key, text)] = entries
        while len(recent) > 300:
            recent.popitem(last=False)
    if not entries:
        return answer(request, **here)
    answer(request, **here, word=card(use, page, hit, text, entries, 0, request.get("senses", 0)))


def other(request):
    """Another word starting at the same place."""
    if request["card"] not in shown:
        return answer(request)
    page, hit, text, entries, _, _ = shown[request["card"]]
    answer(request, word=card(current(), page, hit, text, entries, request["index"], request.get("senses", 0)))


def adjust(request):
    """The next longer (step 1) or shorter (step -1) word at the same place, as Uyomi's wheel does."""
    from uyomi.app_card import entry_length
    if request["card"] not in shown:
        return answer(request)
    page, hit, text, entries, index, _ = shown[request["card"]]
    lengths = sorted({entry_length(e) for e in entries}, reverse=True)
    i = lengths.index(entry_length(entries[index])) + (1 if request["step"] < 0 else -1)
    if not 0 <= i < len(lengths):
        return answer(request, end=True)
    index = next(n for n, e in enumerate(entries) if entry_length(e) == lengths[i])
    answer(request, word=card(current(), page, hit, text, entries, index, request.get("senses", 0)))


# ---------------------------------------------------------------- Anki and pronunciation
known_for = None


def anki(request):
    from uyomi.anki import SENTENCE_REACH, AnkiAdder
    from uyomi.app_card import short_model
    from uyomi.layout import sentence_context
    global known_for
    if request["card"] not in shown:
        return answer(request)
    use = current()
    page, hit, text, entries, index, length = shown[request["card"]]
    entries = [entries[index]] + [e for i, e in enumerate(entries) if i != index]
    if request["op"] == "anki":
        if not use.adder.anki.listening():
            return answer(request, status="closed")
        if known_for is not use:
            use.adder.refresh_known(True)
            known_for = use
        result = use.adder.probe(*AnkiAdder.word_of(entries))
    else:
        lookup = text if index == 0 else text[:length]
        block, offset = sentence_context(page.blocks, hit.block, hit.offset, SENTENCE_REACH)
        result = use.adder.add(lookup, block, offset, length, entries, force=request.get("force", False))
    decks = getattr(result, "decks", None) or ([result.deck] if result.deck else [])   # an older Uyomi may name none
    names = list(dict.fromkeys(name.rsplit("::", 1)[-1] for name in decks))
    answer(request, status=result.status, message=result.message, source=short_model(result.source or ""), deck=", ".join(names),
           forceable=result.forceable, notes=list(result.note_ids))


def show_in_anki(request):
    answer(request, count=current().adder.open_in_anki(request["notes"]))


def audio(request):
    from uyomi.anki import AnkiAdder
    from uyomi.audio import audio_file, word_audio
    if request["card"] not in shown:
        return answer(request)
    _, _, _, entries, index, _ = shown[request["card"]]
    term, reading, _ = AnkiAdder.word_of([entries[index]])
    status, data = word_audio(term, reading)
    answer(request, status=status, path=str(audio_file(term, reading, data)) if data else "")


def hello(request):
    use = current()
    answer(request, ready=use.source.listening(), delay=use.s.hover_delay_ms, key=use.s.lookup_key, wheel=use.s.wheel_adjust)


def uyomi_card(request):
    """Uyomi's own card for a word, as its window would show it: HTML, colours, sizes and button pictures."""
    if request["card"] not in shown:
        return answer(request)
    import base64

    from uyomi.card import BAR, BAR_PX, ICON_NAMES, ICON_SCHEME, RARITY_MAX, card_html, icon_size, scaled, styled_card
    from uyomi.kanji import kanji_chars
    from uyomi.overlay import FURIGANA_COLOR, FURIGANA_PX, POPUP_PAD, POPUP_THEMES, POPUP_TOP, POPUP_WIDTH, bar_icon, card_icon
    from PySide6.QtCore import QBuffer, QIODevice
    use = current()
    _, _, _, entries, index, _ = shown[request["card"]]
    entries = [entries[index]] + [e for i, e in enumerate(entries) if i != index]
    scale, theme, ratio = use.s.card_scale / 100, use.s.card_theme, float(request["ratio"])
    kanji = None
    if request["kanji"]:
        term = (entries[0].get("headwords") or [{}])[0].get("term", "")
        kanji = {c: found[0] for c in kanji_chars(term) if (found := use.source.kanji_entries(c))}
    status, notes = request.get("status"), request.get("notes")
    deck, message = request.get("deck"), request.get("message", "")
    where = tr("in Anki · {deck}").format(deck=deck) if deck else ""
    if status == "duplicate" and where:
        message = where
    body = card_html(entries, anki_status=status, anki_message=message, anki_button_shown=status != "closed",
                     anki_forceable=request.get("forceable", False), anki_open_shown=bool(notes), kanji_links=True, kanji=kanji,
                     dictionaries=use.dictionaries, audio_link=use.s.card_audio, max_senses=request.get("senses") or use.s.card_senses,
                     frequency_details=use.s.frequency_details)

    if status in ("present", "added") and where:   # Uyomi says it in a tooltip, which Tankō's window of the card lacks
        body += f"<div style='margin-top:6px; font-size:12px; color:#9C8F84'>{html.escape(where)}</div>"

    def png(image):
        data = QBuffer()
        data.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(data, "PNG")
        return base64.b64encode(bytes(data.data())).decode()
    icons = {ICON_SCHEME + name: png(card_icon(name, icon_size(scale), ratio, theme)) for name in ICON_NAMES}
    icons.update({f"{ICON_SCHEME}{BAR}{level}": png(bar_icon(level, scaled(BAR_PX[0], scale), scaled(BAR_PX[1], scale), ratio, theme))
                  for level in range(1, RARITY_MAX + 1)})
    back, edge, fore = POPUP_THEMES[theme]
    answer(request, html=styled_card(body, scale, theme), icons=icons, width=round(POPUP_WIDTH * scale), pad=POPUP_PAD, top=POPUP_TOP,
           back=back.name(back.NameFormat.HexArgb), edge=edge.name(edge.NameFormat.HexArgb), fore=fore.name(),
           accent=FURIGANA_COLOR[theme].name(), furigana=round(FURIGANA_PX * scale))


def status(request):
    """What the settings show about the link: what answers, and what Uyomi is set to."""
    use = current()
    answer(request, dictionaries=use.source.listening(), anki=use.adder.anki.listening(), deck=use.s.anki_deck,
           delay=use.s.hover_delay_ms, key=use.s.lookup_key, senses=use.s.card_senses)


# ---------------------------------------------------------------- threads
HANDLERS = {"hello": ("words", hello), "at": ("words", at), "hover": ("words", hover), "other": ("words", other), "adjust": ("words", adjust),
            "anki": ("anki", anki), "add": ("anki", anki), "show": ("anki", show_in_anki), "status": ("anki", status),
            "style": ("words", uyomi_card), "audio": ("audio", audio)}
queues = {name: queue.Queue() for name in ("pages", "words", "anki", "audio")}


def run(request, handler, *more):
    try:
        handler(request, *more)
    except Exception as e:  # noqa: BLE001 — said on the card; the next request starts afresh
        traceback.print_exc()
        answer(request, error=str(e) or type(e).__name__)


def work(name):
    while True:
        run(*queues[name].get())


def listen():
    while line := requests.readline():
        request = json.loads(line)
        if request["op"] == "page":
            queues["pages"].put((request, read_page, requests.read(request["bytes"])))
        else:
            name, handler = HANDLERS[request["op"]]
            queues[name].put((request, handler))
    os._exit(0)   # Tankō is gone


for name in ("words", "anki", "audio"):
    threading.Thread(target=work, args=(name,), daemon=True).start()
threading.Thread(target=listen, daemon=True).start()
work("pages")
