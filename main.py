import os
import sqlite3
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QLocale
from PySide6.QtWidgets import QApplication, QMessageBox

from app import Window
from store import Store


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Ranked Control")
    app.setStyle("Fusion")
    QLocale.setDefault(QLocale(QLocale.Spanish, QLocale.Paraguay))
    folder = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "RankedControl"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(folder / "app.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(None, "Ranked Control", "Ya hay otra instancia abierta o no se puede acceder a la carpeta de datos.")
            return 1
        store = Store(folder / "ranked.sqlite3")
        try:
            window = Window(store)
            area = app.primaryScreen().availableGeometry()
            window.resize(min(1140, area.width()-20), min(780, area.height()-50))
            window.show()
            return app.exec()
        finally:
            store.close()
    except (OSError, sqlite3.Error, ValueError, KeyError) as exc:
        QMessageBox.critical(None, "Ranked Control", f"No se pudo abrir el historial en {folder}.\n{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
