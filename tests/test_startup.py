import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class StartupTests(unittest.TestCase):
    def test_full_startup(self):
        with TemporaryDirectory() as tmp:
            code = """
import main
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
class TestApp(QApplication):
    def exec(self):
        assert any(w.isVisible() and w.windowTitle() == "Ranked Control" for w in self.topLevelWidgets())
        QTimer.singleShot(100, self.quit)
        return super().exec()
main.QApplication = TestApp
raise SystemExit(main.main())
"""
            result = subprocess.run([sys.executable,"-B","-c",code],
                                    env=dict(os.environ,LOCALAPPDATA=tmp,QT_QPA_PLATFORM="offscreen"),
                                    timeout=15,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
            folder = Path(tmp)/"RankedControl"
            self.assertTrue((folder/"ranked.sqlite3").exists())
            self.assertFalse((folder/"app.lock").exists())
