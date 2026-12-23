"""Draws the made-up books shown in the README's pictures. Nothing here is a real manga.

    python Docs/make_demo.py <folder>        (needs PySide6 and a Japanese font)
"""
import math
import random
import sys
import zipfile
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF

W, H = 1200, 1700
INK, WHITE, PAPER, RED = QColor("#17161A"), QColor("#FFFFFF"), QColor("#FBF6EA"), QColor("#E5372B")
JP = ["Hiragino Mincho ProN", "Yu Mincho", "MS Mincho", "Noto Serif CJK JP"]
SANS = ["Hiragino Sans", "Yu Gothic UI", "Meiryo", "Noto Sans CJK JP"]


def grey(v):
    return QColor(v, v, v)


def poly(*points):
    return QPolygonF([QPointF(*q) for q in points])


def shape(p, fill, *points):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fill)
    p.drawPolygon(poly(*points))


def circle(p, fill, x, y, r, stroke=None, width=5):
    p.setPen(QPen(stroke, width) if stroke else Qt.PenStyle.NoPen)
    p.setBrush(fill if fill is not None else Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(x, y), r, r)


def tone(p, r, size=9, dot=2.4, color=INK):
    """Screentone: rows of dots, like the printed page."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    for j in range(int(r.height() / size) + 1):
        for i in range(int(r.width() / size) + 1):
            p.drawEllipse(QPointF(r.left() + i * size + (j % 2) * size / 2, r.top() + j * size), dot, dot)


# ---------------------------------------------------------------- scenes: each fills a rectangle
def sky(p, r, rnd, moon=True):
    p.fillRect(r, INK)
    for _ in range(int(r.width() * r.height() / 5000)):
        circle(p, WHITE, r.left() + rnd.random() * r.width(), r.top() + rnd.random() * r.height() * .8, rnd.choice([1.2, 1.8, 2.8]))
    if moon:
        m = min(r.width(), r.height()) * .17
        circle(p, WHITE, r.left() + r.width() * .72, r.top() + r.height() * .3, m)


def city(p, r, rnd):
    sky(p, r, rnd)
    for depth, shade in ((.5, 95), (.34, 40)):
        x = r.left() - 10
        while x < r.right():
            w = rnd.uniform(50, 120)
            top = r.bottom() - r.height() * depth * rnd.uniform(.6, 1.15)
            p.fillRect(QRectF(x, top, w + 1, r.bottom() - top), grey(shade))
            for wy in range(int(top) + 16, int(r.bottom()) - 10, 30):
                for wx in range(int(x) + 12, int(x + w) - 14, 24):
                    if rnd.random() < .42:
                        p.fillRect(QRectF(wx, wy, 11, 15), WHITE)
            x += w


def hills(p, r, rnd):
    p.fillRect(r, WHITE)
    circle(p, WHITE, r.left() + r.width() * .3, r.top() + r.height() * .32, min(r.width(), r.height()) * .16, INK)
    for level, shade in ((.5, 200), (.64, 120), (.8, 23)):
        path = QPainterPath(QPointF(r.left(), r.bottom()))
        shift = rnd.random() * 6
        for i in range(41):
            x = i / 40
            y = level + .09 * math.sin(x * 7 + shift) + .05 * math.sin(x * 17 + shift * 2)
            path.lineTo(r.left() + x * r.width(), r.top() + y * r.height())
        path.lineTo(r.right(), r.bottom())
        p.fillPath(path, grey(shade))
    p.setPen(QPen(INK, 4))
    for i in range(5):   # birds
        x, y = r.left() + r.width() * (.55 + .08 * i), r.top() + r.height() * (.18 + .05 * (i % 3))
        p.drawPolyline(poly((x - 16, y - 7), (x, y), (x + 16, y - 7)))


def sea(p, r, rnd):
    sky(p, r, rnd)
    top = r.top() + r.height() * .58
    p.fillRect(QRectF(r.left(), top, r.width(), r.height()), WHITE)
    p.setPen(QPen(INK, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    y, step = top + 18, 20
    while y < r.bottom() + 30:
        path, x = QPainterPath(), r.left() - rnd.random() * 60
        path.moveTo(x, y)
        while x < r.right():
            path.quadTo(x + step * 1.5, y - step * .9, x + step * 3, y)
            x += step * 3
        p.drawPath(path)
        y += step
        step *= 1.22


def train(p, r, rnd):
    sky(p, r, rnd, moon=False)
    y, h = r.top() + r.height() * .4, r.height() * .36
    p.fillRect(QRectF(r.left(), y, r.width(), h), WHITE)
    p.fillRect(QRectF(r.left(), y + h * .72, r.width(), h * .09), grey(110))
    w = h * .62
    x = r.left() + 24
    while x < r.right():
        window = QRectF(x, y + h * .16, w, h * .42)
        p.fillRect(window, grey(215))
        p.setPen(QPen(INK, 5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(window)
        x += w + 26
    p.fillRect(QRectF(r.left(), y + h, r.width(), 14), INK)
    for i in range(int(r.width() / 90) + 1):
        circle(p, grey(150), r.left() + 45 + i * 90, y + h + 16, 20, WHITE, 5)
    p.fillRect(QRectF(r.left(), y + h + 38, r.width(), 6), WHITE)
    p.setPen(QPen(WHITE, 4))
    for _ in range(12):
        ly, lx = r.top() + rnd.random() * r.height() * .34, r.left() + rnd.random() * r.width()
        p.drawLine(QPointF(lx, ly), QPointF(lx + rnd.uniform(60, 240), ly))


def lines(p, r, rnd):
    p.fillRect(r, WHITE)
    cx, cy = r.left() + r.width() * .5, r.top() + r.height() * .5
    far = r.width() + r.height()
    for i in range(110):
        a = i / 110 * math.tau + rnd.uniform(-.02, .02)
        near, half = min(r.width(), r.height()) * rnd.uniform(.38, .56), rnd.uniform(.004, .016)
        shape(p, INK, (cx + near * math.cos(a), cy + near * math.sin(a)), (cx + far * math.cos(a - half), cy + far * math.sin(a - half)),
              (cx + far * math.cos(a + half), cy + far * math.sin(a + half)))


def rain(p, r, rnd):
    p.fillRect(r, grey(228))
    tone(p, r)
    p.setPen(QPen(WHITE, 5))
    for _ in range(int(r.width() * r.height() / 4500)):
        x, y = r.left() + rnd.random() * r.width() * 1.2, r.top() + rnd.random() * r.height()
        p.drawLine(QPointF(x, y), QPointF(x - 14, y + 54))
    umbrella(p, r.center().x(), r.top() + r.height() * .42, min(r.width(), r.height()) * .3)


def blank(p, r, rnd):
    p.fillRect(r, WHITE)


def toned(p, r, rnd):
    p.fillRect(r, WHITE)
    tone(p, r, 11, 2.2, grey(120))


def umbrella(p, x, y, s, fill=INK):
    path = QPainterPath(QPointF(x - s, y))
    path.arcTo(QRectF(x - s, y - s, s * 2, s * 2), 180, -180)
    for i in range(4):
        path.quadTo(x + s - s * (i * .5 + .25), y - s * .22, x + s - s * (i + 1) * .5, y)
    p.fillPath(path, fill)
    p.setPen(QPen(INK, s * .05, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(x, y - s), QPointF(x, y + s * 1.0))
    cat(p, x + s * .42, y + s * 1.12, s * .92, INK)


# ---------------------------------------------------------------- the cat
def cat(p, x, y, s, fill=INK, eyes=WHITE):
    """Sitting, seen from behind or the front, `s` tall, standing on (x, y)."""
    body, head = QPainterPath(), QPainterPath()
    body.addEllipse(QRectF(x - s * .28, y - s * .62, s * .56, s * .64))
    head.addEllipse(QRectF(x - s * .23, y - s * .93, s * .46, s * .4))
    body = body.united(head)
    for side in (-1, 1):
        ear = QPainterPath(QPointF(x + side * s * .22, y - s * .7))
        ear.lineTo(x + side * s * .2, y - s * 1.04)
        ear.lineTo(x + side * s * .04, y - s * .88)
        ear.lineTo(x + side * s * .04, y - s * .7)
        ear.closeSubpath()
        body = body.united(ear)
    tail = QPainterPath(QPointF(x + s * .2, y - s * .06))
    tail.cubicTo(x + s * .62, y + s * .02, x + s * .58, y - s * .42, x + s * .42, y - s * .46)
    p.setPen(QPen(fill, s * .09, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(tail)
    p.fillPath(body, fill)
    if eyes:
        for side in (-1, 1):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(eyes)
            p.drawEllipse(QPointF(x + side * s * .095, y - s * .73), s * .045, s * .055)
            p.setBrush(fill)
            p.drawEllipse(QPointF(x + side * s * .09, y - s * .73), s * .016, s * .042)


def face(p, r, rnd):
    """Close-up, filling the panel."""
    p.fillRect(r, WHITE)
    tone(p, r, 10, 2.2, grey(100))
    s = min(r.width(), r.height() * 1.15)
    x, y = r.center().x(), r.center().y() + s * .12
    for side in (-1, 1):
        shape(p, INK, (x + side * s * .43, y - s * .02), (x + side * s * .38, y - s * .52), (x + side * s * .06, y - s * .3))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(INK)
    p.drawEllipse(QPointF(x, y), s * .45, s * .36)
    for side in (-1, 1):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(x + side * s * .19, y - s * .04), s * .11, s * .125)
        p.setBrush(INK)
        p.drawEllipse(QPointF(x + side * s * .18, y - s * .03), s * .05, s * .1)
        circle(p, WHITE, x + side * s * .165, y - s * .08, s * .02)
        p.setPen(QPen(WHITE, 4))
        for k in (-1, 0, 1):
            p.drawLine(QPointF(x + side * s * .2, y + s * .15 + k * s * .012), QPointF(x + side * s * .5, y + s * .13 + k * s * .05))
    shape(p, WHITE, (x - s * .035, y + s * .1), (x + s * .035, y + s * .1), (x, y + s * .14))


def window(p, r, rnd):
    """From inside the train, the cat looks out."""
    p.fillRect(r, WHITE)
    inner = r.adjusted(r.width() * .12, r.height() * .1, -r.width() * .12, -r.height() * .26)
    p.save()
    path = QPainterPath()
    path.addRoundedRect(inner, 34, 34)
    p.setClipPath(path, Qt.ClipOperation.IntersectClip)
    city(p, inner, rnd)
    p.restore()
    p.setPen(QPen(INK, 9))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(inner, 34, 34)
    p.fillRect(QRectF(r.left(), inner.bottom() + 16, r.width(), 10), INK)
    s = r.height() * .5
    cat(p, r.left() + r.width() * .34, inner.bottom() + 18, s, WHITE, None)
    cat(p, r.left() + r.width() * .34, inner.bottom() + 18, s * .93, INK, None)


def station(p, r, rnd):
    sky(p, r, rnd)
    floor = r.top() + r.height() * .78
    p.fillRect(QRectF(r.left(), floor, r.width(), r.height()), WHITE)
    p.fillRect(QRectF(r.left(), floor + 16, r.width(), 8), INK)
    x = r.left() + r.width() * .2
    lamp = r.top() + r.height() * .2
    shape(p, grey(90), (x + 60, lamp + 20), (x + 130, lamp + 20), (x + 290, floor), (x - 70, floor))
    p.fillRect(QRectF(x, lamp, 9, floor - lamp), WHITE)
    p.fillRect(QRectF(x, lamp, 130, 9), WHITE)
    p.fillRect(QRectF(x + 66, lamp + 6, 60, 16), WHITE)
    cat(p, x + 110, floor + 4, r.height() * .3, INK)


# ---------------------------------------------------------------- text
def vertical(p, text, x, y, size, color=INK, families=JP, bold=True):
    """Columns from right to left, starting at the top right corner (x, y)."""
    f = QFont()
    f.setFamilies(families)
    f.setPixelSize(size)
    f.setBold(bold)
    p.setFont(f)
    p.setPen(color)
    for i, col in enumerate(text.split("\n")):
        for j, c in enumerate(col):
            box = QRectF(x - (i + 1) * size * 1.32, y + j * size * 1.06, size * 1.2, size * 1.06)
            if c in "。、":
                box.translate(size * .6, -size * .55)
            if c in "ー…〜":
                p.save()
                p.translate(box.center())
                p.rotate(90)
                p.drawText(QRectF(-size, -size, size * 2, size * 2), Qt.AlignmentFlag.AlignCenter, c)
                p.restore()
            else:
                p.drawText(box, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip, c)


def balloon(p, text, x, y, size=40):
    cols = text.split("\n")
    w, h = len(cols) * size * 1.32, max(map(len, cols)) * size * 1.06
    p.setPen(QPen(INK, 5))
    p.setBrush(WHITE)
    p.drawEllipse(QPointF(x, y), w * .5 + size * 1.0, h * .5 + size * 1.15)
    vertical(p, text, x + w / 2, y - h / 2, size)


def box_text(p, text, x, y, size=34):
    cols = text.split("\n")
    w, h = len(cols) * size * 1.32 + 26, max(map(len, cols)) * size * 1.06 + 28
    p.setPen(QPen(INK, 4))
    p.setBrush(WHITE)
    p.drawRect(QRectF(x, y, w, h))
    vertical(p, text, x + w - 13, y + 14, size, bold=False)


def sound(p, text, x, y, size, angle=-8):
    p.save()
    p.translate(x, y)
    p.rotate(angle)
    path, f = QPainterPath(), QFont()
    f.setFamilies(SANS)
    f.setPixelSize(size)
    f.setWeight(QFont.Weight.Black)
    path.addText(0, 0, f, text)
    p.strokePath(path, QPen(WHITE, 16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.fillPath(path, INK)
    p.restore()


# ---------------------------------------------------------------- pages
def panel(p, points, scene, rnd, extra=None):
    q = poly(*points)
    p.save()
    path = QPainterPath()
    path.addPolygon(q)
    path.closeSubpath()
    p.setClipPath(path)
    scene(p, q.boundingRect(), rnd)
    if extra:
        extra(p, q.boundingRect())
    p.restore()
    p.setPen(QPen(INK, 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolygon(q)


L, R, T, B = 90, W - 90, 100, H - 110
LAYOUTS = [
    [[(L, T), (R, T), (R, 700), (L, 770)], [(620, 760), (R, 728), (R, B), (560, B)], [(L, 798), (590, 762), (530, B), (L, B)]],
    [[(L, T), (R, T), (R, 480), (L, 530)], [(L, 556), (R, 506), (R, 1050), (L, 1000)], [(L, 1026), (R, 1076), (R, B), (L, B)]],
    [[(640, T), (R, T), (R, 780), (590, 800)], [(L, T), (610, T), (560, 802), (L, 822)], [(L, 850), (R, 806), (R, B), (L, B)]],
    [[(L, T), (R, T), (R, 900), (L, 960)], [(700, 946), (R, 928), (R, B), (650, B)], [(L, 988), (670, 948), (620, B), (L, B)]],
]

STORY = [
    (0, [(station, None), (face, None), (blank, "ねこ")], [("終電は\nもう行って\nしまった", .22, .575), ("でも、\nまだ帰れない", .84, .49)], None),
    (1, [(train, None), (lines, "ねこ"), (hills, None)], [("待って！", .8, .37), ("朝までに\n海が見たい", .75, .70)], ("ガタン ゴトン", 130, 400, 100)),
    (2, [(window, None), (rain, None), (sea, None)], [("窓の外で\n街の明かりが\n星になる", .83, .13), ("静かだね", .22, .62)], None),
    (3, [(sea, "cat"), (toned, "ねこ"), (face, None)], [("着いた…", .2, .13), ("波の音が\n聞こえる？", .8, .62)], ("ザザーン", 150, 830, 130)),
    (1, [(city, None), (rain, None), (train, None)], [("雨の日は\n本を読もう", .8, .38), ("次の駅で\n降ります", .22, .70)], None),
    (0, [(hills, "cat"), (city, None), (window, None)], [("約束を\n覚えている？", .76, .12), ("もちろん", .72, .55)], None),
    (3, [(rain, None), (face, None), (station, None)], [("傘を\n忘れたの？", .8, .13), ("ありがとう", .86, .60)], ("ポツ ポツ", 130, 230, 100)),
    (2, [(face, None), (train, None), (hills, "cat")], [("もう少しで\n朝だ", .87, .11), ("新しい一日が\n始まる", .22, .59)], None),
]


def new_page(color=WHITE):
    image = QImage(W, H, QImage.Format.Format_RGB888)
    image.fill(color)
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    return image, p


def page(number, seed):
    layout, scenes, balloons, noise = STORY[(number + seed) % len(STORY)]
    rnd = random.Random(seed * 100 + number)
    image, p = new_page()
    for points, (scene, extra) in zip(LAYOUTS[layout], scenes):
        def add(p, r, extra=extra):
            if extra == "cat":
                cat(p, r.left() + r.width() * .5, r.bottom() - 12, r.height() * .36, INK if scene is not hills else WHITE)   # noqa: B023
            elif extra:
                cat(p, r.center().x(), r.bottom() - 40, r.height() * (.44 if r.height() > r.width() else .62))
        panel(p, points, scene, rnd, add if extra else None)
    if noise:
        sound(p, *noise)
    for text, x, y in balloons:
        balloon(p, text, x * W, y * H)
    f = QFont()
    f.setPixelSize(26)
    p.setFont(f)
    p.setPen(INK)
    p.drawText(QRectF(0, H - 80, W, 40), Qt.AlignmentFlag.AlignCenter, str(number))
    p.end()
    return image


def cover(series, volume):
    colors, scene = [QColor(c) for c in series["colors"]], series["scene"]
    back, front, accent = colors[volume % 3], colors[(volume + 1) % 3], colors[(volume + 2) % 3]
    image, p = new_page(back)
    rnd = random.Random(series["title"] + str(volume))
    if scene == "moon":
        circle(p, front, W * .5, 760, 380)
        shape(p, accent, (0, 1180), (W, 1040), (W, H), (0, H))
        cat(p, W * .5, 1190, 560, INK, front)
    elif scene == "waves":
        circle(p, accent, W * .7, 560, 210)
        for i in range(7):
            path = QPainterPath(QPointF(0, H))
            y = 820 + i * 130
            for k in range(61):
                path.lineTo(k / 60 * W, y + 44 * math.sin(k / 60 * 11 + i * 1.7 + volume))
            path.lineTo(W, H)
            p.fillPath(path, front if i % 2 == 0 else back)
    elif scene == "towers":
        x = 0
        while x < W:
            w = rnd.uniform(110, 210)
            top = rnd.uniform(620, 1180)
            shape(p, rnd.choice([front, accent]), (x, top + 34), (x + w, top), (x + w, H), (x, H))
            for wy in range(int(top) + 70, H, 74):
                for wx in range(int(x) + 26, int(x + w) - 34, 48):
                    if rnd.random() < .5:
                        p.fillRect(QRectF(wx, wy, 22, 34), back)
            x += w + 10
    elif scene == "umbrella":
        for _ in range(70):
            x, y = rnd.random() * W * 1.1, rnd.random() * H
            shape(p, front, (x, y), (x + 9, y), (x - 21, y + 110), (x - 30, y + 110))
        umbrella(p, W * .47, 930, 400, accent)
    elif scene == "peaks":
        circle(p, accent, W * .32, 600, 160)
        shape(p, front, (-100, H), (430, 700), (980, H))
        shape(p, accent, (430, 700), (300, 950), (400, 900), (470, 970), (560, 960))
        shape(p, INK, (420, H), (930, 880), (1400, H))
    elif scene == "gutters":
        shape(p, front, (0, 0), (W, 0), (W, 760), (0, 940))
        shape(p, accent, (0, 1000), (560, 916), (440, H), (0, H))
        circle(p, back, W * .72, 1240, 190)
        cat(p, W * .5, 842, 420, PAPER if front == INK else INK, front)
    else:
        for i in range(9):
            circle(p, front if i % 2 else accent, W * .5, 980, 560 - i * 62)
        cat(p, W * .5, 1180, 330, INK, accent)
    light = back.lightnessF() < .5
    text = WHITE if light else INK
    f = QFont()
    f.setFamilies(SANS)
    f.setWeight(QFont.Weight.Black)
    size = 170
    title = series.get("cover", series["title"])
    f.setPixelSize(size)
    while max(QFontMetrics(f).horizontalAdvance(part) for part in title.split("\n")) > W - 160:
        size -= 6
        f.setPixelSize(size)
    if scene == "gutters":
        text = WHITE if front.lightnessF() < .5 else INK
    p.setPen(text)
    p.setFont(f)
    p.drawText(QRectF(80, 90, W - 160, 480), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, title)
    f.setPixelSize(46)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    label = QRectF(0, H - 130, W, 130)
    p.fillRect(label, INK)
    p.setPen(PAPER)
    p.drawText(label.adjusted(80, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, series.get("artist_on_cover", series["artist"]))
    p.drawText(label.adjusted(0, 0, -80, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, str(volume))
    p.end()
    return image


NIGHT, SEA, CITY, WARM, FOREST = ["#1F2A44", "#F2C14E", "#E5372B"], ["#F6E7CB", "#2B6777", "#E5372B"], ["#EFE9DC", "#17161A", "#E5372B"], \
    ["#F3A712", "#FBF6EA", "#A8201A"], ["#DDE5C8", "#386150", "#F2C14E"]
SERIES = [
    dict(title="終電のねこ", cover="終電の\nねこ", artist="Hana Tsukimi", artist_on_cover="月見はな", scene="moon", colors=NIGHT,
         name="Japanese/月見はな/[月見はな] 終電のねこ 第{:02d}巻", volumes=[1, 2, 3, 4, 5, 6], pages=16),
    dict(title="Kumori", artist="Hana Tsukimi", scene="umbrella", colors=["#C9D6DF", "#52616B", "#E5372B"],
         name="French/Kumori/Kumori T{:02d} (Hana Tsukimi) (2019) [FR]", volumes=[1, 2, 3], pages=10),
    dict(title="Kumori", cover="Kumori\n曇り", artist="Hana Tsukimi", scene="umbrella", colors=["#C9D6DF", "#52616B", "#E5372B"],
         name="Japanese/月見はな/[Hana Tsukimi] Kumori v{:02d} (2018) [JP]", volumes=[1, 2, 3, 4], pages=10),
    dict(title="Paper Harbour", cover="Paper\nHarbour", artist="Ren Asagiri", scene="waves", colors=SEA,
         name="English/Paper Harbour/Paper Harbour v{:02d} (Ren Asagiri) (2021) [EN]", volumes=[1, 2, 3, 5], pages=10),
    dict(title="Tower Nine", cover="Tower\nNine", artist="Ren Asagiri", scene="towers", colors=CITY,
         name="English/Tower Nine/Tower Nine v{:02d} (Ren Asagiri) (2020) [EN]", volumes=[1, 2], pages=10),
    dict(title="Le Col du vent", cover="Le Col\ndu vent", artist="Lucie Maréchal", scene="peaks", colors=FOREST,
         name="BD/Lucie Maréchal/Le Col du vent T{:02d} (Lucie Maréchal) (2016)", volumes=[1, 2, 3], pages=8),
    dict(title="Quiet Gutters", cover="Quiet\nGutters", artist="Io Minase", scene="gutters", colors=["#FBF6EA", "#E5372B", "#17161A"],
         name="English/Quiet Gutters v{:02d} (Io Minase) (2023) [EN]", volumes=[1], pages=8),
    dict(title="Lanterns", artist="Io Minase", scene="rings", colors=WARM,
         name="English/Lanterns/Lanterns v{:02d} (Io Minase) (2022) [EN]", volumes=[1, 2, 3], pages=8),
]


def jpeg(image):
    data = QByteArray()
    out = QBuffer(data)
    out.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(out, "JPEG", 90)
    return bytes(data)


def main(folder):
    _app = QGuiApplication.instance() or QGuiApplication([])
    for s, series in enumerate(SERIES):
        for volume in series["volumes"]:
            path = Path(folder) / (series["name"].format(volume) + ".cbz")
            path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("000.jpg", jpeg(cover(series, volume)))
                for n in range(1, series["pages"] + 1):
                    z.writestr(f"{n:03d}.jpg", jpeg(page(n, s * 3 + volume - 1 if s else volume - 1)))


if __name__ == "__main__":
    main(sys.argv[1])
