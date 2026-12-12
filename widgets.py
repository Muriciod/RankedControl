import re
import sqlite3
from itertools import groupby

from PySide6.QtCore import Qt, QRectF, QPointF, QSize
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient, QFont)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QPushButton, QHBoxLayout,
                               QVBoxLayout, QToolTip, QSizePolicy, QMenu, QFileDialog, QMessageBox)

from ranks import RANKS, UNRANKED, CUSTOM, custom_emblem, custom_png, emblem

BLUE, RED, WHITE, MUTED = "#549bff", "#ff667a", "#f1f5fc", "#98a7be"
COLORS = {"W": BLUE, "L": RED, "won": BLUE, "lost": RED, "active": "#56daca",
          "abandoned": MUTED, "D": "#e4b969", "R": "#b3a7ea"}
STYLE = """
QWidget { color:#eef4ff; font: 14px 'Segoe UI'; }
QWidget#root,QDialog,QMessageBox,QToolTip {background:#0a0d13}
QToolTip {border:1px solid #334661; padding:6px}
QFrame#rail {background:#0e121b; border-right:1px solid #1f2735}
QFrame#card {background:#121823; border:1px solid #222d3e; border-radius:14px}
QFrame#tray {background:#0e131d; border:1px solid #242e3f; border-radius:10px}
QScrollArea,QScrollArea>QWidget>QWidget {background:transparent; border:none}
QScrollBar { background:transparent; width:8px; height:8px }
QScrollBar::handle { background:#33425b; min-height:30px; border-radius:4px }
QScrollBar::add-line,QScrollBar::sub-line {height:0;width:0}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
QPushButton {border:1px solid #2a364a; border-radius:8px; background:#182130;
 padding:9px 14px; font-weight:600; color:#d8e2f2}
QPushButton:hover {background:#21314a;border-color:#4b6792}
QPushButton:pressed {background:#182439}
QPushButton:focus {border-color:#6da3ff}
QPushButton:disabled {color:#67788e;background:#131a26;border-color:#202835}
QPushButton:checked {color:#86baff;background:#172e54;border-color:#397fe8}
QPushButton#primary {background:#2269f5; border:1px solid #3983ff; color:white}
QPushButton#primary:hover {background:#347aff}
QPushButton#primary:pressed {background:#1354c7}
QPushButton#primary:disabled {background:#182843;color:#667f9f;border-color:#213451}
QPushButton#nav {text-align:left;padding:12px 13px;background:transparent;color:#a4b2c7;border-color:transparent}
QPushButton#nav:hover,QPushButton#ghost:hover {background:#192231;color:white}
QPushButton#nav:checked {background:#14294b;color:#78afff;border-color:#1e3962}
QPushButton#ghost {background:transparent;color:#aebfd6;border-color:transparent;padding:6px 8px}
QLineEdit,QSpinBox,QDateEdit,QComboBox,QPlainTextEdit {background:#0c111b;color:#e7edfa;
border:1px solid #2a3649; border-radius:7px; padding:8px; selection-background-color:#245cba}
QComboBox QAbstractItemView {background:#151e2c;selection-background-color:#203d6c;outline:none}
QLineEdit:focus,QSpinBox:focus,QComboBox:focus,QPlainTextEdit:focus {border-color:#3f8dff}
QCalendarWidget QWidget {background:#192333;color:white}
QCalendarWidget QToolButton {background:#192333;color:white}
QCheckBox {spacing:9px}
QProgressBar {background:#273144; border:none; border-radius:3px}
QProgressBar::chunk {background:#418cff;border-radius:3px}
"""
RESULT_STYLE = """
QPushButton#win:checked {background:#193f77;border-color:#3d91ff;color:#a2ccff}
QPushButton#loss:checked {background:#48202f;border-color:#ef516c;color:#ff98a5}
QPushButton#danger {color:#ff7a8d;background:#2a1721;border-color:#512333}
QPushButton#danger:hover {background:#472131}
"""


class Theme:
    def __init__(self, game):
        self.accent = RED if game == "VAL" else BLUE
        self.style = self.stylesheet(STYLE) + RESULT_STYLE

    def color(self, value):
        color = QColor(value)
        if self.accent == RED:
            # Mantén la luminosidad y la transparencia de los degradados originales.
            color.setHsl(354, color.hslSaturation(), color.lightness(), color.alpha())
        return color

    def stylesheet(self, css):
        if self.accent == BLUE:
            return css
        return re.sub(r"#[0-9a-f]{6}\b", lambda m: self.color(m.group()).name(), css)


THEMES = {game: Theme(game) for game in ("LOL", "VAL")}


PATHS = {
"previous":"M15 4l-8 8 8 8",
"next":"M9 4l8 8-8 8",
"Dashboard":"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
"Nueva serie":"M12 3a9 9 0 1 0 .01 0M12 8v8M8 12h8",
"Historial":"M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v6l4 2",
"Estadísticas":"M4 20V10M10 20V4M16 20v-7M22 20V7",
"Configuración":"M4 6h9m5 0h3M4 12h2m5 0h10M4 18h9m5 0h3M13 6a2.5 2.5 0 1 0 .01-.01M6 12a2.5 2.5 0 1 0 .01-.01M13 18a2.5 2.5 0 1 0 .01-.01",
"pin":"M14 3l7 7m-9-5 7 7m-5-7-6 5-4 1 9 9 1-4 5-6M4 20l5-5",
"compact":"M4 3h16v18H4zM10 11h7v7h-7z",
"expand":"M4 10V4h6M14 4h6v6M4 14v6h6M20 14v6h-6",
"arrow":"M4 12h16m-6-6 6 6-6 6",
"plus":"M12 5v14M5 12h14",
"target":"M12 2a10 10 0 1 0 .01 0M12 7a5 5 0 1 0 .01 0M12 11v2",
"chart":"M3 18l6-7 4 4 8-10M15 5h6v6",
"guard":"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 12l3 3 5-6",
"time":"M12 3a9 9 0 1 0 .01 0M12 7v6l3 2",
"undo":"M4 10h10a5 5 0 0 1 0 10H7M9 5l-5 5 5 5",
"edit":"M4 16L17 3l4 4-13 13-5 1zM14 6l4 4",
"download":"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
"cup":"M6 3h12v5q0 7-6 7T6 8zM6 6H2q0 6 5 6M18 6h4q0 6-5 6M12 15v5m-5 1h10",
"LOL":"M6 4h5L10 5v14h8l-1 2H6l1-2V6zM13 5a8 8 0 0 1 6 12M5 7a8 8 0 0 0 0 11",
"VAL":"M2 5v7l6 7h7zM22 5v7l-4 4h-5z",
"brand":"M1 7l4-4h14l4 4-11 14-3-4 8-10zM1 10h10l-4 5z"
}


def icon(name, color=MUTED):
    if name == "LOL":
        color = "#efc57a"
    if name == "VAL":
        color = RED
    fill = color if name in ("VAL","brand") else "none"
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" fill="{fill}"/></svg>'
    pix = QPixmap(128, 128)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    return QIcon(pix)


def label(text, size=14, color=WHITE, weight=400, wrap=False):
    item = QLabel(str(text))
    item.setTextFormat(Qt.PlainText)
    item.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{weight};background:transparent")
    item.setWordWrap(wrap)
    return item


def glyph(name, color=BLUE, size=18):
    v = QLabel()
    v.setPixmap(icon(name, color).pixmap(size*2, size*2))
    v.setFixedSize(size, size)
    v.setScaledContents(True)
    return v


def button(text, fn=None, style="", symbol=None, tip=""):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setObjectName(style)
    if symbol:
        b.setIcon(icon(symbol, WHITE if style == "primary" else MUTED))
        b.setIconSize(QSize(18,18))
    if fn:
        b.clicked.connect(lambda checked=False: fn())
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    return b


def box(*items, horizontal=False, kind="", pad=0, gap=10):
    frame = QFrame()
    frame.setObjectName(kind)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(frame)
    layout.setSpacing(gap)
    layout.setContentsMargins(pad,pad,pad,pad)
    for item in items:
        if item is None:
            layout.addStretch()
        elif isinstance(item, tuple):
            layout.addWidget(*item)
        else:
            layout.addWidget(item)
    return frame


def row(*items, **kwargs):
    return box(*items, horizontal=True, **kwargs)


def card(*items, pad=18, gap=12):
    return box(*items, kind="card", pad=pad, gap=gap)


def signed(n):
    return f"{n:+}" if n else "0"


def tint(n):
    return BLUE if n > 0 else RED if n < 0 else WHITE


def percent(n):
    return f"{n:.1f} %" if n is not None else "—"


def sequence(s, pending=False):
    results = [m.outcome for m in s.matches if m.outcome in ("W","L")]
    if pending:
        results += ["·"] * s.remaining
    marks = []
    for result in results:
        item = QLabel(result)
        item.setAlignment(Qt.AlignCenter)
        item.setFixedSize(30 if pending else 24, 30 if pending else 24)
        color = {"W":"#2169e7","L":"#cb354f"}.get(result,"#354052")
        item.setStyleSheet(f"background:{color};color:white;border-radius:6px;font-size:13px;font-weight:700")
        marks.append(item)
    return row(*marks, gap=5)


class Banner(QFrame):
    """Selector de rango en el banner del juego elegido."""
    def __init__(self, store, game, *items):
        super().__init__()
        self.theme = THEMES[game]
        self.store = store
        self.key = "rank." + game
        saved = store.get(self.key, {})
        self.custom = saved.get("custom", "")
        self.ranks = (UNRANKED,) + RANKS[game]
        if self.custom:
            self.ranks += (CUSTOM,)
        self.rank = next((r for r in self.ranks if r.name == saved.get("name")), UNRANKED)

        content = QVBoxLayout()
        content.setSpacing(8)
        content.setContentsMargins(25, 21, 0, 21)
        for item in items:
            content.addWidget(item, 0, Qt.AlignLeft)

        self.pick = button("", self.menu, "rankPick", tip="Elegir rango o imagen")
        self.pick.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.pick.setMinimumWidth(130)
        self.pick.setStyleSheet("""
            QPushButton#rankPick {background:transparent; border:1px solid transparent; padding:0}
            QPushButton#rankPick:focus {border:1px solid rgba(255,255,255,100)}
        """)
        self.previous = self.arrow("previous", "Rango anterior", -1)
        self.next = self.arrow("next", "Rango siguiente", 1)
        self.selector = row(self.previous, (self.pick, 1), self.next, gap=2)
        self.selector.setMaximumWidth(322)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 14, 0)
        layout.setSpacing(4)
        layout.addLayout(content, 3)
        layout.addWidget(self.selector, 2)
        self.setMinimumHeight(176)
        self.show_rank()

    def arrow(self, symbol, text, step):
        arrow = button("", lambda: self.step(step), "rankArrow", tip=text)
        arrow.setFixedSize(34, 46)
        arrow.setIcon(icon(symbol, WHITE))
        arrow.setIconSize(QSize(23, 23))
        arrow.setStyleSheet("""
            QPushButton#rankArrow {background:rgba(5,8,18,55); border:1px solid rgba(255,255,255,36); padding:0}
            QPushButton#rankArrow:hover, QPushButton#rankArrow:focus {
                background:rgba(255,255,255,36); border-color:rgba(255,255,255,120)}
            QPushButton#rankArrow:pressed {background:rgba(0,0,0,80)}
        """)
        return arrow

    def step(self, delta):
        index = (self.ranks.index(self.rank) + delta) % len(self.ranks)
        self.select_rank(self.ranks[index])

    def select_rank(self, rank, image=None):
        custom = self.custom if image is None else image
        try:
            self.store.set(self.key, {"name": rank.name, "custom": custom})
        except sqlite3.Error as exc:
            QMessageBox.warning(self, "No se pudo guardar el rango", str(exc))
            return
        if custom and CUSTOM not in self.ranks:
            self.ranks += (CUSTOM,)
        self.custom = custom
        self.rank = rank
        self.show_rank()

    def show_rank(self):
        if self.rank == CUSTOM:
            self.badge = custom_emblem(self.custom)
        elif self.rank.image:
            self.badge = emblem(self.rank.image)
        else:
            self.badge = QPixmap()
        self.pick.setAccessibleName(f"Rango actual, {self.rank.name}. Elegir rango o imagen")
        self.update()

    def menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(self.theme.stylesheet("""
            QMenu {background:#101b30; color:#eef4ff; border:1px solid #334568; padding:5px}
            QMenu::item {padding:6px 26px 6px 12px; border-radius:4px}
            QMenu::item:selected {background:#264b87}
            QMenu::separator {height:1px; background:#344563; margin:4px}
        """))
        choices = {}
        for tier, ranks in groupby(self.ranks, key=lambda r: r.name.rsplit(" ", 1)[0]):
            group = list(ranks)
            parent = menu.addMenu(tier) if len(group) > 1 else menu
            for rank in group:
                action = parent.addAction(rank.name)
                if rank == self.rank:
                    action.setCheckable(True)
                    action.setChecked(True)
                choices[action] = rank
        menu.addSeparator()
        upload = menu.addAction("Usar imagen propia…")
        selected = menu.exec(self.pick.mapToGlobal(self.pick.rect().bottomLeft()))
        if selected == upload:
            path, _ = QFileDialog.getOpenFileName(self, "Imagen del rango", "", "Imágenes (*.png *.jpg *.jpeg)")
            if path:
                try:
                    self.select_rank(CUSTOM, custom_png(path))
                except ValueError as exc:
                    QMessageBox.warning(self, "Imagen del rango", str(exc))
        elif selected in choices:
            self.select_rank(choices[selected])
        menu.deleteLater()

    def draw_rank(self, p, center, width):
        p.save()
        p.translate(center)
        if not self.badge.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            size = self.badge.size().scaled(width - 6, 110, Qt.KeepAspectRatio)
            target = QRectF(-size.width()/2, -size.height()/2, size.width(), size.height())
            p.drawPixmap(target, self.badge, QRectF(self.badge.rect()))
        font = QFont("Segoe UI")
        font.setPixelSize(13)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        text = self.rank.name
        extent = p.fontMetrics().horizontalAdvance(text) + 38
        pill = QRectF(-extent/2, 59, extent, 26)
        p.setBrush(QColor(6, 10, 22, 165))
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawRoundedRect(pill, 13, 13)
        p.setPen(QColor(WHITE))
        p.drawText(pill.adjusted(0, 0, -13, 0), Qt.AlignCenter, text)
        x = pill.right()-15
        p.drawPolyline(QPolygonF([QPointF(x-3,71), QPointF(x,74), QPointF(x+3,71)]))
        p.restore()

    def paintEvent(self, event):
        shade_color = self.theme.color
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w,h = self.width(), self.height()
        rect = QRectF(0.5,0.5,w-1,h-1)
        path = QPainterPath()
        path.addRoundedRect(rect,16,16)
        p.setClipPath(path)
        g = QLinearGradient(0,0,w,h)
        for pos,c in [(0,"#101c33"),(.45,"#112548"),(.78,"#0b347b"),(1,"#101e3e")]:
            g.setColorAt(pos,shade_color(c))
        p.fillPath(path,g)
        center = QPointF(self.selector.geometry().center().x(), h/2 - 13)
        width = self.pick.width()
        if width > 0:
            p.save()
            p.translate(center)
            scale = min(1.0, width/184)
            p.scale(scale,scale)
            glow = QRadialGradient(0,0,158)
            shine = QColor(self.rank.color) if self.rank.color else shade_color("#2b84ff")
            shine.setAlpha(158)
            glow.setColorAt(0, shine)
            glow.setColorAt(1,shade_color("#002266ff"))
            p.fillRect(QRectF(-165,-165,330,330),glow)
            p.setPen(QPen(shade_color("#224888ff"),1))
            for x in range(-290,380,28):
                p.drawLine(x+80,-140,x-80,140)
            for r in (82,89,116,161):
                p.setPen(QPen(shade_color("#4256a0ff"),.9))
                p.drawEllipse(QPointF(),r,r)
            for side in (-1,1):
                p.save()
                p.scale(side,1)
                line_color = shade_color("#4f9dff")
                for i in range(11):
                    line_color.setAlpha(110-i*9)
                    p.setPen(QPen(line_color,1))
                    p.drawPolyline(QPolygonF([QPointF(10,75+i*7),QPointF(128,-19+i*6),QPointF(162,-19+i*6),QPointF(284,-114+i*6)]))
                if not self.badge.isNull():
                    p.restore()
                    continue
                p.scale(0.7, 0.7)
                def facet(coords,a,b):
                    shade = QLinearGradient(0,-65,35,65)
                    shade.setColorAt(0,shade_color(a))
                    shade.setColorAt(1,shade_color(b))
                    p.setBrush(shade)
                    p.setPen(QPen(shade_color("#806dbfff"),.75))
                    p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in coords]))
                facet([(52,-27),(116,-43),(87,-14),(45,-1)],"#9bdfff","#156af9")
                facet([(40,7),(87,-6),(62,17),(25,30)],"#348eff","#0636a5")
                facet([(0,-69),(58,-31),(49,17),(0,70)],"#89e2ff","#3078ed")
                facet([(0,-59),(49,-26),(40,14),(0,57)],"#1a65c9","#0a1c52")
                facet([(0,-42),(33,-12),(0,32)],"#e7ffff" if side==1 else "#6fbfff","#1b69ff")
                facet([(0,-42),(33,-12),(0,-4)],"#e0faff","#72baff")
                facet([(0,-4),(33,-12),(0,32)],"#4285ff","#0833b9" if side==1 else "#5bc8ff")
                p.restore()
            p.restore()
            self.draw_rank(p, center, width)
        p.setPen(QPen(shade_color("#304878"),1))
        p.drawPath(path)
        p.end()


class Plot(QWidget):
    def __init__(self, theme, data, unit, bars=False):
        super().__init__()
        self.theme = theme
        self.data, self.unit, self.bars = data, unit, bars
        self.setMouseTracking(True)
        self.setMinimumHeight(155)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.hover = None

    def mouseMoveEvent(self, event):
        if self.data:
            x = (event.position().x()-52)/max(1,self.width()-68)
            i = int(x*len(self.data)) if self.bars else round(x*(len(self.data)-1))
            self.hover = min(len(self.data)-1,max(0,i))
            title,value = self.data[self.hover]
            QToolTip.showText(event.globalPosition().toPoint(),f"{title}    {signed(value)} {self.unit}",self)
            self.update()

    def leaveEvent(self,event):
        self.hover = None
        QToolTip.hideText()
        self.update()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        font = QFont("Segoe UI")
        font.setPixelSize(12)
        p.setFont(font)
        w,h = self.width()-68,self.height()-41
        vals = [0] + [v for _,v in self.data]
        hi,lo = max(vals),min(vals)
        if hi == lo:
            hi,lo = 2,-2
        step = max(1,(hi-lo+3)//4)
        hi = lo+step*4
        def ypos(value):
            return 12+h*(hi-value)/(hi-lo)
        for n in range(5) if self.data else (0,1,3,4):
            val = lo+n*step
            y = int(ypos(val))
            p.setPen(self.theme.color("#33455f" if not val else "#222e40"))
            p.drawLine(52,y,52+w,y)
            p.setPen(QColor("#90a1bd"))
            if self.data:
                p.drawText(0,y-10,45,20,Qt.AlignRight|Qt.AlignVCenter,str(val))
        if not self.data:
            p.setPen(QColor("#9eb0ca"))
            msg = "Aún no hay series cerradas." if self.bars else "Registra una partida para ver el gráfico."
            p.drawText(self.rect(),Qt.AlignCenter,msg)
            p.end()
            return
        count = len(self.data)
        pts = []
        for i,(_,v) in enumerate(self.data):
            x = 52+w*((i+.5)/count if self.bars or count==1 else i/(count-1))
            point = QPointF(x,ypos(v))
            pts.append(point)
            if self.bars:
                bw = min(36,w/count*.58)
                base = ypos(0)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(tint(v)))
                p.drawRoundedRect(QRectF(x-bw/2,min(point.y(),base),bw,max(abs(point.y()-base),2)),3,3)
        if not self.bars:
            path = QPainterPath(pts[0])
            for point in pts[1:]:
                path.lineTo(point)
            fill = QPainterPath(path)
            fill.lineTo(pts[-1].x(),12+h)
            fill.lineTo(pts[0].x(),12+h)
            fade = QLinearGradient(0,0,0,h+12)
            fade.setColorAt(0,self.theme.color("#80377eff"))
            fade.setColorAt(1,self.theme.color("#02377eff"))
            p.fillPath(fill,fade)
            p.strokePath(path,QPen(QColor(self.theme.accent),2.5))
            p.setBrush(QColor(self.theme.accent))
            p.setPen(Qt.NoPen)
            p.drawEllipse(pts[-1],4,4)
        if self.hover is not None:
            at = pts[self.hover]
            p.setPen(QPen(QColor(MUTED),1,Qt.DashLine))
            p.drawLine(QPointF(at.x(),8),QPointF(at.x(),h+15))
            p.setBrush(QColor(WHITE))
            p.drawEllipse(at,4,4)
        p.setPen(QColor(MUTED))
        def caption(index):
            return self.data[index][0].split("  ·  ")[0]
        p.drawText(52,h+34,caption(0))
        if count>1:
            p.drawText(w-70,h+16,122,22,Qt.AlignRight|Qt.AlignVCenter,caption(-1))
        p.end()
