"""The icon's language: paper, ink, one red, and gutters cut at a slight slant. Flat, no blur."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QMenu, QSizePolicy, QWidget

PAPER, INK, RED = QColor("#FBF6EA"), QColor("#17161A"), QColor("#E5372B")
RISE, LEAN = 0.148, 0.167   # slopes of the icon's two gutters
FAMILIES = ["Segoe UI", "Yu Gothic UI", "Meiryo", "Malgun Gothic", "Microsoft YaHei UI"]


def dark():
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def background():
    return INK if dark() else PAPER


def line(opacity=1.0):
    c = QColor(PAPER if dark() else INK)
    c.setAlphaF(opacity)
    return c


def faded(color, opacity):
    c = QColor(color)
    c.setAlphaF(opacity)
    return c


def css(color):
    return f"rgba({color.red()},{color.green()},{color.blue()},{color.alphaF():.2f})"


def font(size, weight=QFont.Weight.Normal):
    f = QFont(QGuiApplication.font())
    if QGuiApplication.platformName() == "windows":
        f.setFamilies(FAMILIES)
    f.setPixelSize(round(size))
    f.setWeight(weight)
    return f


BOLD, HEAVY, SEMI = QFont.Weight.Bold, QFont.Weight.ExtraBold, QFont.Weight.DemiBold

ICONS = {
    "back": "M15 5 8 12l7 7", "plus": "M12 5v14M5 12h14", "search": "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M15.5 15.5 20 20",
    "dots": "M5 12h.01M12 12h.01M19 12h.01", "close": "M6 6l12 12M18 6 6 18", "single": "M7 4h10v16H7z", "double": "M3 5h9v14H3zM12 5h9v14h-9z",
    "strip": "M8 3h8v5H8zM8 10h8v5H8zM8 17h8v4H8z", "width": "M4 5v14M20 5v14M8 12h8M10.500 9.500 8 12l2.500 2.500M13.500 9.500 16 12l-2.500 2.500",
    "crop": "M7 2v15h15M2 7h15v15", "grid": "M4 4h6v7H4zM14 4h6v7h-6zM4 14h6v6H4zM14 14h6v6h-6z", "bookmark": "M7 4h10v16l-5-4-5 4z",
    "words": "M4 5h7a1 1 0 0 1 1 1v13H5a1 1 0 0 1-1-1zM20 5h-7a1 1 0 0 0-1 1v13h7a1 1 0 0 0 1-1zM7 9h2M7 12h2M15 9h2M15 12h2",
    "help": "M9 9a3 3 0 1 1 4 2.800c-.8.400-1 1-1 1.700M12 17.500h.01M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18",
    "full": "M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7", "window": "M20 10h-6V4M14 10l7-7M4 14h6v6M10 14l-7 7",
    "previous": "M6 5v14M18 6l-8 6 8 6z", "next": "M18 5v14M6 6l8 6-8 6z", "star": "M12 3.500l2.600 5.500 6 .800-4.400 4.200 1.100 6-5.300-2.900-5.300 2.900 1.100-6L3.400 9.800l6-.800z",
    "pencil": "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3", "chevron": "M9 6l6 6-6 6", "down": "M6 9l6 6 6-6", "up": "M6 15l6-6 6 6", "check": "M5 12.500 10 17l9-10",
    "text": "M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M8 9h8M8 12h8M8 15h5", "play": "M8 5l11 7-11 7z",
}


@lru_cache(400)
def _icon(name, color, size, ratio, filled):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[name]}" fill="{color if filled else "none"}" '
           f'stroke="{color}" stroke-width="{3 if name == "dots" else 1.8}" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pixmap = QPixmap(QSize(round(size * ratio), round(size * ratio)))
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def draw_icon(p, name, color, rect, size=20, filled=False):
    c = rect.center()
    p.drawPixmap(QPointF(c.x() - size / 2, c.y() - size / 2), _icon(name, color.name(), size, p.device().devicePixelRatioF(), filled))


def slanted(r):
    """A box whose sides lean like the icon's vertical gutter."""
    d = r.height() * LEAN
    return QPolygonF([QPointF(r.left() + d, r.top()), QPointF(r.right(), r.top()), QPointF(r.right() - d, r.bottom()), QPointF(r.left(), r.bottom())])


class Painter(QPainter):
    def __init__(self, widget):
        super().__init__(widget)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)

    def shape(self, polygon, fill=None, stroke=None, width=1.5):
        self.setPen(QPen(stroke, width) if stroke else Qt.PenStyle.NoPen)
        self.setBrush(fill or Qt.BrushStyle.NoBrush)
        self.drawPolygon(polygon)

    def write(self, text, rect, font_, color, align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, elide=True):
        self.setFont(font_)
        self.setPen(color)
        self.drawText(rect, int(align), QFontMetrics(font_).elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width())) if elide else text)


class Clickable(QAbstractButton):
    """A widget that paints itself, and knows whether the pointer or the keyboard is on it."""

    def __init__(self, name, action=None, tip="", parent=None):
        super().__init__(parent)
        self.setText(name.replace("&", "&&"))
        self.setAccessibleName(tip or name)
        self.setToolTip(tip)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.name = name
        if action:
            self.clicked.connect(lambda: action())

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(event)

    def focus_ring(self, p):
        if self.hasFocus():
            p.setPen(QPen(RED, 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))


class InkButton(Clickable):
    """Solid ink (or outlined) button that turns red under the pointer. `on_ink`: for the reader's dark panels."""

    def __init__(self, name, action=None, tip="", outlined=False, on_ink=False, icon=None):
        super().__init__(name, action, tip)
        self.outlined, self.on_ink, self.icon_name, self.font_ = outlined, on_ink, icon, font(13, SEMI)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(QFontMetrics(self.font_).horizontalAdvance(self.name) + 38 + (20 if self.icon_name else 0), 32)

    def paintEvent(self, _):
        p = Painter(self)
        front, back = (PAPER, INK) if self.on_ink else (line(), background())
        hot = (self.underMouse() or self.hasFocus()) and self.isEnabled()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setOpacity(.75 if self.isDown() else 1 if self.isEnabled() else .4)
        p.shape(slanted(r), RED if hot else None if self.outlined else front, front if self.outlined and not hot else None)
        color = QColor("white") if hot else front if self.outlined else back
        if self.icon_name:
            draw_icon(p, self.icon_name, color, QRectF(r.left() + 16, r.top(), 14, r.height()), 14)
            r.setLeft(r.left() + 20)
        p.write(self.name, r, self.font_, color, Qt.AlignmentFlag.AlignCenter, elide=False)


class IconButton(Clickable):
    def __init__(self, icon, tip, action, size=26, on_ink=False):
        super().__init__(tip, action, tip)
        self.icon_name, self.on_ink, self.active, self.filled = icon, on_ink, False, False
        self.setFixedSize(size + (10 if on_ink else 0), size + (2 if on_ink else 0))

    def set(self, active=None, icon=None, filled=None):
        self.active = self.active if active is None else active
        self.icon_name = icon or self.icon_name
        self.filled = self.filled if filled is None else filled
        self.setCheckable(True)
        self.setChecked(self.active)
        self.update()

    def paintEvent(self, _):
        p = Painter(self)
        r = QRectF(self.rect())
        p.setOpacity(1 if self.isEnabled() else .35)
        if self.on_ink and self.active:
            p.shape(slanted(r), RED)
        hot = self.underMouse() and self.isEnabled()
        color = PAPER if self.on_ink and self.active else RED if hot or self.filled else PAPER if self.on_ink else line()
        draw_icon(p, self.icon_name, color, r, 18, self.filled)
        self.focus_ring(p)


class LinkButton(Clickable):
    def __init__(self, name, action, tip="", size=14, weight=SEMI, on_ink=False, underline=True, icon=None):
        super().__init__(name, action, tip)
        self.font_, self.on_ink, self.icon_name = font(size, weight), on_ink, icon
        self.font_.setUnderline(underline)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        m = QFontMetrics(self.font_)
        return QSize(m.horizontalAdvance(self.name) + 2 + (17 if self.icon_name else 0), m.height() + 2)

    def paintEvent(self, _):
        p, r = Painter(self), QRectF(self.rect())
        color = RED if self.underMouse() or self.hasFocus() else PAPER if self.on_ink else line()
        if self.icon_name:
            draw_icon(p, self.icon_name, color, QRectF(0, 0, 13, r.height()), 13)
            r.setLeft(17)
        p.write(self.name, r, self.font_, color, Qt.AlignmentFlag.AlignVCenter, elide=False)


class Tab(Clickable):
    def __init__(self, name, active, action):
        super().__init__(name, action)
        self.active = active
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(QFontMetrics(font(14, BOLD)).horizontalAdvance(self.name) + 22, 30)

    def paintEvent(self, _):
        p, r = Painter(self), QRectF(self.rect())
        p.write(self.name, r.adjusted(0, 0, -11, 0), font(14, BOLD if self.active else QFont.Weight.Medium),
                RED if self.underMouse() and not self.active else line(1 if self.active else .62), Qt.AlignmentFlag.AlignVCenter, elide=False)
        if self.active:
            p.fillRect(QRectF(0, r.bottom() - 3, r.width() - 20, 2.5), RED)
        self.focus_ring(p)


class Wordmark(Clickable):
    """"Tankō", with the macron in red."""

    def __init__(self, action):
        super().__init__("Tankō", action, "Back to the whole library")
        self.setFixedSize(100, 40)

    def paintEvent(self, _):
        p, f = Painter(self), font(28, HEAVY)
        m = QFontMetrics(f)
        base = (self.height() + m.capHeight()) / 2 + 2
        p.setFont(f)
        p.setPen(line())
        p.drawText(QPointF(0, base), "Tanko")
        x, w = m.horizontalAdvance("Tank"), m.horizontalAdvance("o")
        p.fillRect(QRectF(x + w * .16, base - m.xHeight() - 7.5, w * .68, 3.4), RED)


class Heading(QWidget):
    """A section title with its small red gutter; a link when it leads somewhere."""
    clicked = Signal()

    def __init__(self, text, note="", action=None, size=14):
        super().__init__()
        self.text, self.note, self.action, self.size_ = text, note, action, size
        self.setFixedHeight(24)
        self.setMinimumWidth(80)
        self.setAccessibleName(text)
        if action:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def mouseReleaseEvent(self, _):
        if self.action:
            self.action()

    def paintEvent(self, _):
        p = Painter(self)
        p.shape(slanted(QRectF(0, 4, 9, 15)), RED)
        color, f = RED if self.action and self.underMouse() else line(), font(self.size_, BOLD)
        text = QFontMetrics(f).elidedText(self.text, Qt.TextElideMode.ElideRight, self.width() - 40)
        p.write(text, QRectF(17, 0, self.width(), 24), f, color, Qt.AlignmentFlag.AlignVCenter, elide=False)
        x = 17 + QFontMetrics(f).horizontalAdvance(text) + 10
        if self.note:
            p.write(self.note, QRectF(x, 0, self.width() - x, 24), font(12), line(.62), Qt.AlignmentFlag.AlignVCenter, elide=False)
            x += QFontMetrics(font(12)).horizontalAdvance(self.note) + 8
        if self.action:
            draw_icon(p, "chevron", color, QRectF(x, 0, 12, 24), 12)


class Choice(LinkButton):
    """One of several values, picked from a menu."""

    def __init__(self, choices, value, changed=None):
        super().__init__("", lambda: None, size=13, underline=False, icon="down")
        self.choices, self.changed = choices, changed
        self.clicked.connect(lambda: self.pick())
        self.set(value)

    def set(self, value):
        self.value = value
        self.name = next((shown for shown, v in self.choices if v == value), self.choices[0][0])
        self.updateGeometry()
        self.update()

    def pick(self):
        menu = QMenu(self)
        for shown, value in self.choices:
            action = menu.addAction(shown)
            action.setCheckable(True)
            action.setChecked(value == self.value)
            action.triggered.connect(lambda _, v=value: self.chosen(v))
        menu.exec(self.mapToGlobal(QPoint(0, self.height() + 4)))

    def chosen(self, value):
        self.set(value)
        if self.changed:
            self.changed(value)


class Switch(Clickable):
    def __init__(self, name, on, changed):
        super().__init__(name)
        self.setCheckable(True)
        self.setChecked(on)
        self.toggled.connect(changed)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(QFontMetrics(font(13)).horizontalAdvance(self.name) + 34, 24)

    def paintEvent(self, _):
        p, hot = Painter(self), self.underMouse() or self.hasFocus()
        box = QRectF(1, 4, 20, 16)
        p.shape(slanted(box), RED if self.isChecked() else None, RED if self.isChecked() or hot else line())
        if self.isChecked():
            draw_icon(p, "check", QColor("white"), box, 13)
        p.write(self.name, QRectF(30, 0, self.width(), 24), font(13), RED if hot else line(), Qt.AlignmentFlag.AlignVCenter, elide=False)


def sheet():
    """Style of the ordinary widgets: menus, dialogs, fields."""
    back, front = css(background()), css(line())
    return f"""
    QMainWindow, QDialog, QScrollArea, #page {{ background: {back}; border: none; }}
    QLabel {{ color: {front}; background: transparent; }}
    QLineEdit {{ background: transparent; border: none; border-bottom: 2px solid {front}; color: {front}; padding: 5px 2px; selection-background-color: #E5372B; selection-color: white; }}
    QLineEdit:focus {{ border-bottom-color: #E5372B; }}
    QMenu {{ background: {back}; color: {front}; border: 2px solid {front}; padding: 5px 0; }}
    QMenu::item {{ padding: 6px 28px 6px 24px; }} QMenu::item:selected {{ background: #E5372B; color: white; }}
    QMenu::item:disabled {{ color: {css(line(.4))}; }} QMenu::separator {{ height: 1px; background: {css(line(.2))}; margin: 5px 12px; }}
    QToolTip {{ background: {back}; color: {front}; border: 1px solid {front}; padding: 4px 6px; }}
    QScrollBar:vertical {{ width: 12px; background: transparent; }} QScrollBar:horizontal {{ height: 0; }}
    QScrollBar::handle:vertical {{ background: {css(line(.28))}; min-height: 40px; margin: 2px 3px; }} QScrollBar::handle:vertical:hover {{ background: #E5372B; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; height: 0; }}
    """


def path_of(points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(*p) for p in points]))
    path.closeSubpath()
    return path
