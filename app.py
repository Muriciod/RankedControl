from functools import partial
from pathlib import Path
import sqlite3

from PySide6.QtCore import Qt, QTimer, QDate, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (QWidget, QScrollArea, QVBoxLayout, QHBoxLayout, QButtonGroup,
                               QSpinBox, QLineEdit, QComboBox, QDateEdit, QMessageBox,
                               QFileDialog, QGraphicsOpacityEffect, QApplication, QProgressBar, QCheckBox)

from core import GAMES, UNITS, RESULTS, STATES, clock
from stats import report, warnings, LIMITS, DEFAULTS, PERIODS
from widgets import (THEMES, BLUE, RED, MUTED, WHITE, COLORS, Banner, Plot, button, label,
                     glyph, icon, box, row, card, signed, tint, percent, sequence)

PAGES = ("Dashboard", "Nueva serie", "Historial", "Estadísticas", "Configuración")


def metric(theme, title, value, symbol, color=WHITE, detail=""):
    content = [row(label(title,13,MUTED,600), None, glyph(symbol, theme.accent)), label(value,25,color,650)]
    if detail:
        content.append(label(detail,12,MUTED))
    return card(*content, pad=16, gap=6)


def segment(options, selected, callback, symbols=False):
    holder = row(gap=6)
    group = QButtonGroup(holder)
    for key,name in options.items():
        b = button(name,partial(callback,key),symbol=key if symbols else None)
        b.setCheckable(True)
        b.setChecked(key==selected)
        group.addButton(b)
        holder.layout().addWidget(b)
    return holder


def elapsed(s, now):
    sec = s.elapsed_seconds(now)
    return f"{sec//3600:02}:{sec//60%60:02}:{sec%60:02}"


def ask(parent, title, message, accept):
    dialog = QMessageBox(parent)
    dialog.setWindowTitle(title)
    dialog.setTextFormat(Qt.PlainText)
    dialog.setText(message)
    cancel = dialog.addButton("Cancelar", QMessageBox.RejectRole)
    yes = dialog.addButton(accept, QMessageBox.AcceptRole)
    dialog.setDefaultButton(cancel)
    dialog.setEscapeButton(cancel)
    dialog.exec()
    return dialog.clickedButton() == yes


class Entry(QWidget):
    def __init__(self, unit, submit, compact=False, match=None, cancel=None):
        super().__init__()
        self.choice = None
        self.submit = submit
        self.unit = unit
        self.group = QButtonGroup(self)
        self.buttons = {}
        for key,title in RESULTS.items():
            b = button(title, partial(self.choose,key), {"W":"win","L":"loss"}.get(key,""))
            b.setCheckable(True)
            if key in "WL":
                b.setToolTip("G · Ganada" if key == "W" else "P · Perdida")
            self.group.addButton(b)
            self.buttons[key] = b
        self.points = QSpinBox()
        self.points.setRange(0,9999)
        self.points.setSuffix(" "+unit)
        self.points.setMinimumWidth(108)
        self.points.setAccessibleName("Puntos")
        self.note = QLineEdit()
        self.note.setMaxLength(1000)
        self.note.setPlaceholderText("Observaciones opcionales")
        self.send = button("Guardar cambios" if match else "Registrar", self.save, "primary")
        self.send.setEnabled(False)
        self.note.returnPressed.connect(self.send.click)
        self.points.lineEdit().returnPressed.connect(self.send.click)
        buttons = [(b,1) for b in self.buttons.values()]
        fields = [self.points, (self.note,1), self.send]
        if cancel:
            fields.append(button("Cancelar",cancel))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(10)
        if compact:
            layout.addWidget(row(*buttons[:2]))
            layout.addWidget(row(*buttons[2:]))
            layout.addWidget(self.note)
            layout.addWidget(row(self.points,(self.send,1)))
        else:
            layout.addWidget(row(*buttons))
            layout.addWidget(row(*fields))
        if match:
            self.choose(match.outcome)
            self.points.setValue(abs(match.points) if match.outcome=="L" else match.points)
            self.note.setText(match.note)

    def choose(self, key):
        self.choice = key
        self.buttons[key].setChecked(True)
        self.send.setEnabled(True)
        self.points.setRange(0 if key in "WL" else -9999,9999)
        self.points.setPrefix({"W":"+","L":"−"}.get(key,""))
        if key in "DR":
            self.points.setValue(0)
        self.points.setFocus()
        self.points.selectAll()

    def save(self):
        if self.choice and self.send.isEnabled():
            self.points.interpretText()
            value = self.points.value()
            self.send.setEnabled(False)
            try:
                self.submit(self.choice, -value if self.choice=="L" else value, self.note.text().strip())
            finally:
                if self.isVisible():
                    self.send.setEnabled(True)


class Window(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.setObjectName("root")
        self.setWindowTitle("Ranked Control")
        self.theme = None
        self.resize(1140,780)
        self.setMinimumSize(860,545)
        self.rows = store.all()
        self.active = next((s for s in self.rows if s.state=="active"), None)
        self.game = self.active.game if self.active else store.get("game","LOL")
        self.size_bo = store.get("size",3)
        self.page = 1 if self.active else 0
        self.detail = self.editing = None
        self.period = "Total"
        self.filters = ["", "", "", "", ""]
        self.offset = 0
        self.compact = False
        self.pinned = store.get("pin",False)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.pinned)
        self.nav = []
        for i,name in enumerate(PAGES):
            b = button(name,partial(self.go,i),"nav",name)
            b.setCheckable(True)
            self.nav.append(b)
        self.pin = button("Siempre visible",self.toggle_pin,"nav","pin")
        self.pin.setCheckable(True)
        self.pin.setChecked(self.pinned)
        self.brand = glyph("brand", BLUE, 31)
        self.brand_text = label("Control", 19, BLUE, 700)
        self.rail = box(row(self.brand, label("Ranked",19,WHITE,700),
                            self.brand_text,None,gap=4),
                        label(""),*self.nav,None,self.pin,
                        button("Modo compacto",self.toggle_compact,"nav","compact"),
                        row(glyph("guard","#51c7a8",16),label("Guardado local",12,MUTED),None),
                        kind="rail",pad=14,gap=7)
        self.rail.setFixedWidth(207)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        layout.addWidget(self.rail)
        layout.addWidget(self.scroll,1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        for key,outcome in [("G","W"),("P","L")]:
            shortcut = QShortcut(QKeySequence(key),self)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.activated.connect(partial(self.quick,outcome))
            setattr(self,"key_"+key,shortcut)
        QApplication.instance().focusChanged.connect(self.focus_changed)
        self.render()

    def focus_changed(self, old, new):
        enabled = not isinstance(new, QLineEdit)
        self.key_G.setEnabled(enabled)
        self.key_P.setEnabled(enabled)

    def quick(self, outcome):
        if self.entry:
            self.entry.choose(outcome)

    def tick(self):
        if self.duration:
            self.duration.setText(elapsed(self.active, self.store.now()))
        elif self.rendered_date != clock().date() or (
                self.page == 1 and self.alerts != warnings(self.rows,self.game,self.limits)):
            self.render()

    def toggle_pin(self):
        self.pinned = not self.pinned
        self.store.set("pin",self.pinned)
        self.pin.setChecked(self.pinned)
        self.setWindowFlag(Qt.WindowStaysOnTopHint,self.pinned)
        self.show()

    def toggle_compact(self):
        draft = None
        if self.entry and (not self.active or not self.detail):
            draft = (self.entry.choice,self.entry.points.value(),self.entry.note.text())
        self.compact = not self.compact
        self.rail.setVisible(not self.compact)
        if self.compact:
            self.normal_rect = self.geometry()
            self.setMinimumSize(380,360)
            self.resize(425,540)
            self.page = 1
            if self.active:
                if self.detail:
                    self.editing = None
                self.detail = None
                self.game = self.active.game
        else:
            self.setMinimumSize(860,545)
            self.setGeometry(self.normal_rect)
        self.render()
        if draft and self.entry:
            result, points, note = draft
            if result:
                self.entry.choose(result)
            self.entry.points.setValue(points)
            self.entry.note.setText(note)

    def go(self, index, detail=None):
        self.page, self.detail, self.editing = index,detail,None
        if index==1 and self.active:
            self.game = self.active.game
        self.render(True)

    def select(self, game):
        self.game = game
        self.store.set("game",game)
        self.render()

    def render(self, animate=False):
        self.timer.stop()
        self.rendered_date = clock().date()
        self.duration = self.entry = None
        theme = THEMES[self.detail.game if self.detail else self.game]
        if self.theme is not theme:
            self.theme = theme
            self.setStyleSheet(theme.style)
            logo = icon("brand", theme.accent)
            self.setWindowIcon(logo)
            self.brand.setPixmap(logo.pixmap(62, 62))
            self.brand_text.setStyleSheet(f"color:{theme.accent};font-size:19px;font-weight:700")
        for i,b in enumerate(self.nav):
            b.setChecked(i==self.page)
            b.setIcon(icon(PAGES[i], theme.accent if i==self.page else MUTED))
        self.nav[1].setText("Serie activa" if self.active else "Nueva serie")
        self.unit = UNITS[self.game]
        self.limits = self.store.get("limits."+self.game, DEFAULTS.copy())
        title = self.nav[self.page].text()
        if self.detail:
            title = "Detalle de serie" if self.page==2 else "Resumen"
        header = [label(title,26,WHITE,650),None]
        if self.page in (0,3,4):
            header.append(segment(GAMES,self.game,self.select,True))
        if self.compact:
            header = [glyph("brand", theme.accent,23),label("Ranked Control",16,WHITE,700),None,
                      button("",self.toggle_pin,"","pin","Siempre visible"),
                      button("",self.toggle_compact,"","expand","Vista completa")]
            header[-2].setCheckable(True)
            header[-2].setChecked(self.pinned)
        page = box(row(*header),pad=13 if self.compact else 24,gap=12 if self.compact else 18)
        content = page.layout()
        if self.detail:
            self.series_view(content,self.detail)
        elif self.page == 1 and self.active:
            self.series_view(content,self.active)
        else:
            [self.dashboard,self.setup,self.history,self.statistics,self.settings][self.page](content)
        content.addStretch()
        old = self.scroll.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        self.scroll.setWidget(page)
        self.scroll.verticalScrollBar().setValue(0)
        if animate and not self.compact:
            effect = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(effect)
            animation = QPropertyAnimation(effect,b"opacity",page)
            animation.setDuration(160)
            animation.setStartValue(.65)
            animation.setEndValue(1.)
            animation.setEasingCurve(QEasingCurve.OutCubic)
            animation.finished.connect(lambda: page.setGraphicsEffect(None))
            animation.start()
            self.animation = animation
        if self.duration:
            if self.active.paused_at is None:
                self.timer.start(1000)
        elif not self.detail and self.page in (0,1,3):
            self.timer.start(30000)

    def refresh(self, s):
        self.rows = self.store.all()
        self.active = next((r for r in self.rows if r.state=="active"), None)
        self.game = s.game
        if self.page==2 and s.state!="active":
            self.go(2,s)
        else:
            self.go(1,None if s.state=="active" else s)

    def change(self, method, *args):
        try:
            self.refresh(method(*args))
        except (ValueError,sqlite3.Error) as exc:
            QMessageBox.warning(self,"No se guardó el cambio",str(exc))

    def toggle_pause(self):
        try:
            self.active = self.store.toggle_pause(self.active)
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "No se guardó el cambio", str(exc))
            return
        self.rows = [self.active if s.id == self.active.id else s for s in self.rows]
        self.update_pause_button()
        self.tick()
        if self.active.paused_at is None:
            self.timer.start(1000)
        else:
            self.timer.stop()

    def update_pause_button(self):
        paused = self.active.paused_at is not None
        self.pause_button.setText("Reanudar" if paused else "Pausar")
        self.pause_button.setToolTip("Cronómetro en pausa" if paused else "Pausar el cronómetro durante el descanso")

    def dashboard(self, layout):
        today = report(self.rows,self.game,"Hoy")
        total = report(self.rows,self.game)
        if self.active and self.active.game != self.game:
            hero = Banner(self.store, self.game,
                          label("RANGO ACTUAL", 12, self.theme.accent, 700),
                          label(GAMES[self.game], 26, WHITE, 700),
                          label(f"Tienes una serie en curso en {GAMES[self.active.game]}.", 14, WHITE),
                          button("Retomar serie", lambda: self.go(1), "primary", "arrow"))
        elif self.active:
            s = self.active
            status = "SERIE EN PAUSA" if s.paused_at is not None else "SERIE EN PROGRESO"
            hero = Banner(self.store, self.game, label(f"{status}    /    BO{s.size}",12,self.theme.accent,700),
                          label(f"{GAMES[s.game]}    {s.score}",26,WHITE,700),
                          sequence(s,True),button("Retomar serie",lambda:self.go(1),"primary","arrow"))
        else:
            hero = Banner(self.store, self.game, label("SESIÓN COMPETITIVA",12,self.theme.color("#83b6ff").name(),700),
                          label("Juega con un límite.",29,WHITE,700),
                          label("Elige un BO3 o BO5 y revisa tu balance al terminar.",14,self.theme.color("#b6c8e5").name()),
                          button("Nueva serie",lambda:self.go(1),"primary","plus"))
        layout.addWidget(hero)
        layout.addWidget(row(label("Hoy",18,WHITE,650),None,
                             label(clock().strftime("%d / %m / %Y"),13,MUTED)))
        layout.addWidget(row((metric(self.theme, "Partidas",today.total,"Dashboard",detail=f"Victorias {today.wins}   ·   Derrotas {today.losses}"),1),
                             (metric(self.theme, "Win rate",percent(today.rate),"target",detail="Partidas decisivas"),1),
                             (metric(self.theme, "Balance",f"{signed(today.net)} {self.unit}","chart",tint(today.net),
                                     f"Series   {today.won} G   ·   {today.lost} P"),1),gap=14))
        curve = card(row(label("Evolución de puntos",16,WHITE,650),None,
                         label(f"Total  ·  {self.unit}",12,MUTED)),Plot(self.theme, total.curve,self.unit))
        goals = [row(glyph("guard", self.theme.accent),label("Disciplina",16,WHITE,650),None,
                     button("",lambda:self.go(4),"ghost","Configuración","Configurar límites"))]
        for key,value in [("cap",today.total),("loss",max(0,-today.net)),("goal",max(0,today.net))]:
            n = self.limits[key]
            progress = QProgressBar()
            progress.setFixedHeight(5)
            progress.setTextVisible(False)
            progress.setRange(0,n or 1)
            progress.setValue(min(value,n))
            suffix = "" if key=="cap" else " "+self.unit
            goals.append(box(row(label(LIMITS[key],13,MUTED),None,
                                 label(f"{value} / {n}{suffix}" if n else "Sin límite",13,WHITE,600)),progress,gap=6))
        layout.addWidget(row((curve,3),(card(*goals),2),gap=14))
        layout.addWidget(row(label("Series recientes",18,WHITE,650),None,
                             button("Ver historial",lambda:self.go(2),"ghost","arrow")))
        recent = [s for s in self.rows if s.game==self.game][:4]
        if not recent:
            layout.addWidget(card(label("Tus series aparecerán aquí cuando empieces a jugar.",14,MUTED)))
        for s in recent:
            layout.addWidget(self.history_row(s))

    def setup(self, layout):
        def choose_size(n):
            self.size_bo = n
            self.store.set("size",n)
            self.render()
        if not self.compact:
            layout.addWidget(Banner(self.store, self.game, label("FORMATO COMPETITIVO",12,self.theme.accent,700),
                                    label("Define tu serie",27,WHITE,700),
                                    label("Elige el juego y el número de partidas decisivas.",14,self.theme.color("#b6c8e5").name())))
        games = segment(GAMES,self.game,self.select,True)
        sizes = segment({3:"BO3",5:"BO5"},self.size_bo,choose_size)
        n = self.size_bo//2+1
        layout.addWidget(card(label("Juego",15,WHITE,600),games,label("Formato",15,WHITE,600),sizes,
                              label(f"Primero en llegar a {n} victorias o {n} derrotas.",13,MUTED,wrap=True),
                              pad=12 if self.compact else 20))
        messages = warnings(self.rows,self.game,self.limits)
        self.alerts = messages
        if messages:
            layout.addWidget(card(label("Pausa recomendada",16,"#f5bb70",650),
                                  label("\n".join(messages),14,MUTED,wrap=True)))
        else:
            info = "   ·   ".join(f"{LIMITS[k]}  {self.limits[k]}" for k in ("cap","loss") if self.limits[k])
            if info:
                layout.addWidget(label(info,13,MUTED,wrap=True))
        layout.addWidget(button("Iniciar serie",self.start,"primary","arrow"))

    def start(self):
        messages = warnings(self.rows,self.game,self.limits)
        if messages and not ask(self,"Pausa recomendada","\n".join(messages)+"\n\nTe recomendamos descansar. ¿Quieres iniciar otra serie?", "Continuar de todos modos"):
            return
        self.change(self.store.start,self.game,self.size_bo)

    def series_view(self, layout, s):
        live = s.state=="active"
        unit = UNITS[s.game]
        pad = 12 if self.compact else 18
        if self.page==2:
            layout.addWidget(row(button("Volver al historial",lambda:self.go(2),"ghost","undo"),None))
        heading = {"won":"Serie ganada","lost":"Serie perdida","abandoned":"Serie abandonada","active":"En progreso"}
        gain = sum(max(0,m.points) for m in s.matches)
        loss = s.net-gain
        duration = label(elapsed(s, self.store.now()),14,MUTED,600)
        name = row(glyph(s.game), label(f"{GAMES[s.game]}   /   BO{s.size}",14,WHITE,600), gap=6)
        clock_items = [glyph("time",MUTED,16), duration]
        if live:
            self.duration = duration
            self.pause_button = button("", self.toggle_pause, "ghost")
            self.update_pause_button()
            clock_items.append(self.pause_button)
        if live and self.compact:
            head = box(row(name, None), row(*clock_items, None, gap=6), gap=4)
        else:
            head = row(name, None, *clock_items, gap=6)
        score = row(label(s.score,31,WHITE,700),sequence(s,live),None,
                    label(f"{signed(s.net)} {unit}",22,tint(s.net),650))
        top = [head,score]
        if live:
            top.append(row(label("Última partida" if s.remaining==1 else f"Hasta {s.remaining} más",13,MUTED),None,
                           label(f"{signed(gain)}  /  {signed(loss)} {unit}",13,MUTED),
                           None,label(f"WR  {percent(s.rate)}",13,MUTED)))
        else:
            top.insert(0,label(heading[s.state],22,COLORS[s.state],700))
            top.append(label(f"{s.started:%d/%m/%Y  ·  %H:%M}     {signed(gain)} / {signed(loss)} {unit}     WR  {percent(s.rate)}",13,MUTED,wrap=True))
        layout.addWidget(card(*top,pad=pad,gap=8))
        if not live and self.page!=2:
            layout.addWidget(card(label("Es un buen momento para parar.",16,WHITE,650),
                                  label("Cierra la sesión competitiva y tómate un descanso.",14,MUTED,wrap=True),
                                  row(button("Finalizar",self.finish,"primary"),
                                      button("Nueva serie",lambda:self.go(1))),pad=pad))
        if self.editing is not None:
            i = self.editing
            def submit(result,points,note):
                self.change(self.store.edit, self.active if live else s, i, result, points, note)
            self.entry = Entry(unit,submit,self.compact,s.matches[i],lambda:self.edit(None))
            parts = [label(f"Editar partida {i+1}",15,WHITE,650),self.entry]
            if self.compact:
                parts.append(button("Cancelar",lambda:self.edit(None)))
            if not live:
                info = ("Si deja de haber mayoría, la serie volverá a estar activa."
                        if s.id==self.rows[0].id and s.state!="abandoned"
                        else "Si no hay mayoría, la serie quedará como abandonada.")
                parts.append(label(info,13,MUTED,wrap=True))
            layout.addWidget(card(*parts,pad=pad))
        elif live:
            def submit(result, points, note):
                self.change(self.store.add, self.active, result, points, note)
            self.entry = Entry(unit, submit, self.compact)
            title = row(label(f"Partida {len(s.matches)+1}",16,WHITE,650),None,
                        label("G  Victoria    P  Derrota",12,MUTED))
            layout.addWidget(card(title,self.entry,pad=pad))
        actions = []
        if s.matches and self.editing is None:
            actions.append(button("Deshacer", lambda: self.undo(self.active if live else s),
                                  "ghost", "undo", "Deshacer la última partida"))
        if live:
            actions.extend([None, button("Abandonar", lambda: self.abandon(self.active), "danger")])
        if actions:
            layout.addWidget(row(*actions))
        for i,m in reversed(list(enumerate(s.matches))):
            parts = [row(label(f"#{i+1}",12,MUTED),label(RESULTS[m.outcome],14,COLORS[m.outcome],650),
                         label(f"{m.played:%H:%M}" if self.compact else f"{m.played:%d/%m/%Y   %H:%M}",12,MUTED),
                         None,label(f"{signed(m.points)} {unit}",14,tint(m.points),600),
                         button("",partial(self.edit,i),"ghost","edit",f"Editar partida {i+1}"),gap=7)]
            if m.note:
                parts.append(label(m.note,13,MUTED,wrap=True))
            layout.addWidget(card(*parts,pad=10,gap=4))

    def finish(self):
        if self.compact:
            self.toggle_compact()
        self.go(0)

    def edit(self,index):
        self.editing = index
        self.render()

    def abandon(self,s):
        if ask(self,"Abandonar serie","Se conservarán las partidas y la serie figurará como abandonada.", "Abandonar"):
            self.change(self.store.abandon,s)

    def undo(self,s):
        msg = "Se eliminará la última partida de esta serie."
        if s.state in ("won","lost"):
            msg += " La serie volverá a estar activa." if s.id==self.rows[0].id else " La serie quedará como abandonada."
        if ask(self,"Deshacer",msg,"Deshacer"):
            self.change(self.store.undo,s)

    def history_row(self,s):
        def open_series():
            self.go(1) if s.state=="active" else self.go(2,s)
        def cell(text,width,color=MUTED):
            v = label(text,13,color,600)
            v.setFixedWidth(width)
            return v
        item = row(cell(f"{s.started:%d/%m/%y}",62),glyph(s.game),
                   cell("LoL" if s.game=="LOL" else "VALORANT",70,WHITE),
                   cell(f"BO{s.size}",31),cell(STATES[s.state],82,COLORS[s.state]),
                   sequence(s),None,cell(s.score,38,WHITE),
                   label(f"{signed(s.net)} {UNITS[s.game]}",15,tint(s.net),650),
                   kind="card",pad=12,gap=6)
        item.setStyleSheet(self.theme.stylesheet("QFrame#card:hover{background:#19253a;border-color:#34517b}"))
        item.setCursor(Qt.PointingHandCursor)
        item.setFocusPolicy(Qt.StrongFocus)
        item.setAccessibleName(f"Abrir serie {s.id}, {STATES[s.state]}")
        item.mouseReleaseEvent = lambda e: open_series() if e.button()==Qt.LeftButton and item.rect().contains(e.position().toPoint()) else None
        item.keyPressEvent = lambda e: open_series() if e.key() in (Qt.Key_Return, Qt.Key_Space) else None
        return item

    def history(self, layout):
        filters = []
        def apply(i,value):
            self.filters[i] = value
            self.offset = 0
            self.populate_history()
        for i,(title,options) in enumerate([("Juego",{"LOL":"LoL","VAL":"VALORANT"}),
                                            ("Formato",{3:"BO3",5:"BO5"}),("Resultado",STATES)]):
            combo = QComboBox()
            combo.addItem(title,"")
            for key,text in options.items():
                combo.addItem(text,key)
            combo.setCurrentIndex(combo.findData(self.filters[i]))
            combo.currentIndexChanged.connect(lambda _,c=combo,k=i:apply(k,c.currentData()))
            filters.append(combo)
        for i,prompt in [(3,"Desde"),(4,"Hasta")]:
            enabled = QCheckBox(prompt)
            enabled.setChecked(bool(self.filters[i]))
            date = QDateEdit()
            date.setCalendarPopup(True)
            date.setDisplayFormat("dd/MM/yyyy")
            date.setDate(QDate.fromString(self.filters[i],"yyyy-MM-dd") if self.filters[i] else QDate.currentDate())
            date.setEnabled(enabled.isChecked())
            date.setAccessibleName(prompt)
            date.setToolTip(prompt+" · Fecha de inicio")
            enabled.toggled.connect(date.setEnabled)
            enabled.toggled.connect(lambda on,k=i,f=date:apply(k,f.date().toString("yyyy-MM-dd") if on else ""))
            date.dateChanged.connect(lambda d,k=i:apply(k,d.toString("yyyy-MM-dd")))
            filters.append(row(enabled,date))
        def reset():
            self.filters = [""]*5
            self.offset = 0
            self.render()
        layout.addWidget(row(*filters[:3],button("Limpiar filtros",reset,"ghost")))
        layout.addWidget(row(filters[3],filters[4],None,gap=22))
        self.listing = box()
        layout.addWidget(self.listing)
        self.populate_history()

    def populate_history(self):
        game,size,state,start,end = self.filters
        results = [s for s in self.rows if (not game or game==s.game) and (not size or size==s.size)
                   and (not state or s.state==state) and start<=s.started.date().isoformat()
                   and (not end or s.started.date().isoformat()<=end)]
        layout = self.listing.layout()
        while layout.count():
            child = layout.takeAt(0).widget()
            child.hide()
            child.deleteLater()
        if not results:
            message = "Revisa el intervalo de fechas." if end and start>end else "No hay series para mostrar."
            layout.addWidget(card(label(message,14,MUTED)))
            return
        def move(n):
            self.offset += n
            self.populate_history()
            self.scroll.verticalScrollBar().setValue(0)
        if self.offset>=len(results):
            self.offset = 0
        prev = button("Anterior",lambda:move(-25),"ghost")
        nxt = button("Siguiente",lambda:move(25),"ghost")
        prev.setEnabled(self.offset>0)
        nxt.setEnabled(self.offset+25<len(results))
        count = "1 serie" if len(results)==1 else f"{self.offset+1}–{min(self.offset+25,len(results))} de {len(results)} series"
        layout.addWidget(row(label(count,13,MUTED),
                             None,prev,nxt))
        for s in results[self.offset:self.offset+25]:
            layout.addWidget(self.history_row(s))

    def statistics(self, layout):
        def select(key):
            self.period = key
            self.render()
        layout.addWidget(row(segment({key:key for key in PERIODS},self.period,select),None))
        a = report(self.rows,self.game,self.period)
        def avg(n):
            return f"{n:+.1f} {self.unit}" if n is not None else "—"
        layout.addWidget(row((metric(self.theme, "Partidas",a.total,"Dashboard",detail=f"Victorias {a.wins}  ·  Derrotas {a.losses}"),1),
                              (metric(self.theme, "Win rate",percent(a.rate),"target",detail=f"Empates y remakes  {a.total-a.wins-a.losses}"),1),
                              (metric(self.theme, "Balance",f"{signed(a.net)} {self.unit}","chart",tint(a.net),self.period),1)))
        def group(title,values):
            return card(label(title,16,WHITE,650),
                        *[row(label(key,14,MUTED),None,label(val,14,color,650)) for key,val,color in values])
        layout.addWidget(row((group("Series completadas",[
            ("Ganadas",a.won,BLUE),("Perdidas",a.lost,RED),
            ("Win rate BO3",percent(a.bo3),WHITE),("Win rate BO5",percent(a.bo5),WHITE)]),1),
            (group("Por partida",[
            ("Media por victoria",avg(a.avg_win),BLUE),("Media por derrota",avg(a.avg_loss),RED),
            ("Mejor racha de victorias",a.best,WHITE),("Mayor racha de derrotas",a.worst,WHITE)]),1)))
        layout.addWidget(card(row(label("Evolución acumulada",16,WHITE,650),None,label(self.unit,13,MUTED)),Plot(self.theme, a.curve,self.unit)))
        layout.addWidget(card(row(label("Balance por serie",16,WHITE,650),None,label("Últimas 12 cerradas",13,MUTED)),Plot(self.theme, a.recent,self.unit,True)))

    def settings(self, layout):
        def save(key,n):
            self.limits[key] = n
            self.store.set("limits."+self.game,self.limits)
        parts = [row(glyph("guard", self.theme.accent),label("Límites y descansos",17,WHITE,650),None,label("Guardado automático",12,MUTED)),
                 label("Usa 0 para desactivar un aviso. Siempre podrás continuar después de una advertencia.",13,MUTED,wrap=True)]
        for key,title in LIMITS.items():
            spin = QSpinBox()
            spin.setRange(0,9999)
            spin.setSuffix(" "+self.unit if key in ("goal","loss") else " min" if key=="rest" else "")
            spin.setSpecialValueText("Desactivado")
            spin.setFixedWidth(150)
            spin.setAccessibleName(title)
            spin.setValue(self.limits[key])
            spin.valueChanged.connect(partial(save,key))
            parts.append(row(label(title),None,spin))
        layout.addWidget(card(*parts,gap=8))
        layout.addWidget(card(label("Datos locales",17,WHITE,650),
                              label(str(self.store.path),13,MUTED,wrap=True),
                              row(button("Exportar CSV",lambda:self.write("csv"),"","download"),
                                  button("Exportar JSON",lambda:self.write("json"),"","download"),
                                  button("Copia de seguridad",lambda:self.write("sqlite3"),"primary","guard"),None)))
        layout.addWidget(label("Ranked Control   /   1.0.0     ·     Sin conexión",12,MUTED))

    def write(self, ext):
        name = f"RankedControl-{clock():%Y%m%d-%H%M%S}.{ext}"
        name,_ = QFileDialog.getSaveFileName(self,"Guardar historial",str(Path.home()/name),f"{ext.upper()} (*.{ext})")
        if not name:
            return
        try:
            if Path(name).suffix.lower() != "."+ext:
                raise ValueError(f"El archivo debe terminar en .{ext}")
            if ext=="sqlite3":
                self.store.backup(name)
            else:
                self.store.export(name)
            QMessageBox.information(self,"Archivo guardado",name)
        except (ValueError,OSError,sqlite3.Error) as exc:
            QMessageBox.warning(self,"Error al guardar",str(exc))
