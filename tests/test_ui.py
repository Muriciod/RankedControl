import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QPushButton, QSpinBox, QLabel
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from test_core import Database
from app import Window

qt = QApplication.instance() or QApplication([])
from PySide6.QtGui import QFontDatabase
if not QFontDatabase.families():
    for font in ("segoeui","seguisb","segoeuib"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+font+".ttf")


class WindowTests(Database):
    def setUp(self):
        super().setUp()
        self.open()

    def open(self):
        self.win = Window(self.db)
        self.addCleanup(self.win.close)
        self.win.show()
        qt.processEvents()

    def click(self, title):
        controls = [b for b in self.win.findChildren(QPushButton) if b.isVisible() and b.text() == title]
        self.assertTrue(controls, title)
        QTest.mouseClick(controls[-1], Qt.LeftButton)
        qt.processEvents()

    def enter(self, result, n):
        self.click(result)
        next(s for s in self.win.findChildren(QSpinBox) if s.isVisible()).setValue(n)
        self.click("Registrar")

    def test_flow(self):
        self.click("Nueva serie")
        self.click("Iniciar serie")
        self.enter("Victoria", 10)
        self.win.close()
        self.open()
        self.assertEqual(self.win.active.score, "1–0")
        self.enter("Derrota", 25)
        self.enter("Victoria", 10)
        self.assertIsNone(self.win.active)
        self.assertIn("Serie ganada", [v.text() for v in self.win.findChildren(QLabel) if v.isVisible()])
        self.assertEqual(self.db.all()[0].net, -5)
        for page in ["Historial", "Estadísticas", "Configuración", "Dashboard"]:
            self.click(page)

    def test_compact(self):
        self.win.close()
        self.play("WR", 5, "VAL")
        self.open()
        self.win.toggle_compact()
        qt.processEvents()
        self.assertLess(self.win.width(), 600)
        self.enter("Derrota", 12)
        self.assertEqual(self.db.all()[0].net, -2)
        self.win.toggle_compact()
        qt.processEvents()
        self.assertGreater(self.win.width(), 700)

    def test_shortcuts_and_notes(self):
        self.click("Nueva serie")
        self.click("Iniciar serie")
        QTest.keyClick(self.win,Qt.Key_P)
        entry = self.win.entry
        self.assertEqual(entry.choice,"L")
        QTest.keyClicks(entry.points,"27")
        entry.note.setFocus()
        QTest.keyClicks(entry.note,"GG WP")
        self.click("Registrar")
        match = self.db.all()[0].matches[0]
        self.assertEqual((match.outcome,match.points,match.note),("L",-27,"GG WP"))

    def test_history_width_and_edit(self):
        self.win.close()
        self.play("WW")
        self.play("WLWLL",5,"VAL")
        self.open()
        self.win.resize(860,600)
        self.click("Historial")
        QTest.qWait(180)
        self.assertEqual(self.win.scroll.horizontalScrollBar().maximum(),0)
        from PySide6.QtWidgets import QComboBox
        game = next(b for b in self.win.findChildren(QComboBox) if b.isVisible() and b.findData("LOL")>0)
        game.setCurrentIndex(game.findData("LOL"))
        qt.processEvents()
        QTest.mouseClick(self.win.listing.layout().itemAt(1).widget(),Qt.LeftButton)
        qt.processEvents()
        self.assertEqual(self.win.detail.game,"LOL")
        edit = next(b for b in self.win.findChildren(QPushButton) if b.isVisible() and b.toolTip()=="Editar partida 2")
        edit.click()
        qt.processEvents()
        self.win.entry.points.setValue(40)
        self.click("Guardar cambios")
        self.assertEqual(self.db.all()[1].net,50)


    def test_draft_survives_compact(self):
        self.click("Nueva serie")
        self.click("Iniciar serie")
        self.click("Derrota")
        self.win.entry.points.setValue(26)
        self.win.entry.note.setText("nota")
        self.win.toggle_compact()
        qt.processEvents()
        entry = self.win.entry
        self.assertEqual((entry.choice,entry.points.value(),entry.note.text()),("L",26,"nota"))

    def test_dates_begin_at_today(self):
        from PySide6.QtWidgets import QDateEdit
        from PySide6.QtCore import QDate
        self.click("Historial")
        fields = self.win.findChildren(QDateEdit)
        self.assertEqual(len(fields),2)
        self.assertEqual(fields[0].date(),QDate.currentDate())
        self.assertFalse(self.win.filters[3])


    def test_continue_requires_explicit_choice(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QMessageBox
        self.win.close()
        self.play("LL")
        self.open()
        self.click("Nueva serie")
        def decide(role):
            question = qt.activeModalWidget()
            if isinstance(question,QMessageBox):
                next(b for b in question.buttons() if question.buttonRole(b)==role).click()
        for role,total in [(QMessageBox.RejectRole,1),(QMessageBox.AcceptRole,2)]:
            QTimer.singleShot(20,lambda:decide(role))
            self.click("Iniciar serie")
            self.assertEqual(len(self.db.all()),total)

    def test_game_settings(self):
        self.click("Configuración")
        next(b for b in self.win.findChildren(QSpinBox) if b.isVisible()).setValue(8)
        self.click("VALORANT")
        self.assertEqual(self.win.limits["cap"],5)
        self.click("League of Legends")
        self.assertEqual(self.win.limits["cap"],8)


    def test_midnight_refresh(self):
        from datetime import timedelta
        from core import clock
        self.win.rendered_date = clock().date()-timedelta(days=1)
        self.win.tick()
        self.assertEqual(self.win.rendered_date,clock().date())

    def test_game_theme_switches_and_resumes(self):
        from widgets import Banner

        def dominant(widget):
            image = widget.grab().toImage()
            color = image.pixelColor(12, image.height() // 2)
            return color.red() > color.blue()

        def check(red):
            QTest.qWait(190)
            self.assertEqual(dominant(self.win.nav[self.win.page]), red)
            banner = self.win.scroll.widget().findChild(Banner)
            if banner:
                self.assertEqual(dominant(banner), red)

        check(False)
        self.click("VALORANT")
        check(True)
        self.click("Estadísticas")
        check(True)
        self.click("League of Legends")
        check(False)
        self.click("Nueva serie")
        self.click("VALORANT")
        check(True)
        self.click("Iniciar serie")
        self.win.close()
        self.open()
        check(True)
        self.win.toggle_compact()
        qt.processEvents()
        self.click("Victoria")
        self.assertTrue(dominant(self.win.entry.send))
        self.assertFalse(dominant(self.win.entry.buttons["W"]))

    def test_rank_arrows_and_saved_games(self):
        from widgets import Banner

        def banner():
            return self.win.scroll.widget().findChild(Banner)

        def step(direction):
            arrow = next(b for b in banner().findChildren(QPushButton)
                         if b.accessibleName() == direction)
            QTest.mouseClick(arrow, Qt.LeftButton)
            qt.processEvents()

        step("Rango siguiente")
        self.assertEqual(banner().rank.name, "Hierro IV")
        step("Rango anterior")
        self.assertEqual(banner().rank.name, "Sin rango")
        step("Rango anterior")
        self.assertEqual(banner().rank.name, "Challenger")
        self.click("VALORANT")
        self.assertEqual(banner().rank.name, "Sin rango")
        step("Rango siguiente")
        self.assertEqual(banner().rank.name, "Hierro 1")
        self.click("Nueva serie")
        self.assertEqual(banner().rank.name, "Hierro 1")
        self.win.close()
        self.open()
        self.assertEqual(banner().rank.name, "Hierro 1")
        self.click("League of Legends")
        self.assertEqual(banner().rank.name, "Challenger")
        self.win.resize(860, 600)
        qt.processEvents()
        self.assertEqual(self.win.scroll.horizontalScrollBar().maximum(), 0)
        self.assertEqual(self.db.all(), [])

    def test_rank_assets(self):
        from ranks import RANKS, emblem
        for game, count, top in [("LOL", 31, "Challenger"), ("VAL", 25, "Radiante")]:
            ranks = RANKS[game]
            self.assertEqual(len(ranks), count)
            self.assertEqual(ranks[-1].name, top)
            for rank in ranks:
                self.assertFalse(emblem(rank.image).isNull(), rank.name)

    def test_custom_badge_is_local_and_persistent(self):
        from ranks import custom_png, CUSTOM
        from widgets import Banner
        from PySide6.QtGui import QImage

        source = self.root / "badge.png"
        original = QImage(800, 400, QImage.Format_ARGB32)
        original.fill(Qt.green)
        self.assertTrue(original.save(str(source)))
        banner = self.win.scroll.widget().findChild(Banner)
        banner.select_rank(CUSTOM, custom_png(str(source)))
        self.assertEqual(banner.badge.width(), 384)
        self.assertEqual(banner.badge.height(), 192)
        self.win.close()
        self.open()
        restored = self.win.scroll.widget().findChild(Banner)
        self.assertEqual(restored.rank, CUSTOM)
        self.assertFalse(restored.badge.isNull())
        self.assertNotIn(str(source), str(self.db.get("rank.LOL")))
        self.assertIsNone(self.db.get("rank.VAL"))
        with self.assertRaises(ValueError):
            custom_png(str(self.root / "missing.png"))

    def test_rank_menu_direct_selection(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QMenu
        from widgets import Banner

        def choose():
            menu = qt.activePopupWidget()
            if isinstance(menu, QMenu):
                action = next(a for a in menu.actions() if a.text() == "Challenger")
                QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(action).center())

        banner = self.win.scroll.widget().findChild(Banner)
        QTimer.singleShot(50, choose)
        QTimer.singleShot(1000, lambda: qt.activePopupWidget() and qt.activePopupWidget().close())
        banner.pick.click()
        self.assertEqual(banner.rank.name, "Challenger")

    def test_pause_in_compact_preserves_draft(self):
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 12, 12, 20, tzinfo=timezone.utc)
        self.db.now = lambda: now
        self.click("Nueva serie")
        self.click("Iniciar serie")
        now += timedelta(minutes=8)
        self.click("Victoria")
        self.win.entry.points.setValue(15)
        self.win.entry.note.setText("Borrador")
        self.click("Pausar")
        now += timedelta(minutes=20)
        self.win.tick()
        self.assertEqual(self.win.duration.text(), "00:08:00")
        self.assertEqual(self.win.entry.note.text(), "Borrador")
        self.win.toggle_compact()
        qt.processEvents()
        self.assertEqual(self.win.scroll.horizontalScrollBar().maximum(), 0)
        self.click("Reanudar")
        now += timedelta(minutes=2)
        self.win.tick()
        self.assertEqual(self.win.duration.text(), "00:10:00")
        self.click("Registrar")
        self.assertEqual(self.win.active.matches[-1].points, 15)
        self.assertEqual(self.win.active.matches[-1].note, "Borrador")
