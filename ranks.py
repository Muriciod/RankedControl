"""Catálogo offline. Un identificador estable por juego y división."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QImageReader, QPixmap, QRegion


@dataclass(frozen=True)
class Rank:
    name: str
    image: str = ""
    color: str = ""


UNRANKED = Rank("Sin rango")
CUSTOM = Rank("Personalizado")
COMMON = [
    ("iron", "Hierro", "#abb4ce"),
    ("bronze", "Bronce", "#f59d69"),
    ("silver", "Plata", "#daefff"),
    ("gold", "Oro", "#ffc248"),
    ("platinum", "Platino", "#37d9e8"),
]
DIAMOND = ("diamond", "Diamante", "#b888ff")
LEAGUE = COMMON + [
    ("emerald", "Esmeralda", "#36e6a0"),
    DIAMOND,
    ("master", "Maestro", "#e66aff"),
    ("grandmaster", "Gran Maestro", "#ff674e"),
    ("challenger", "Challenger", "#ffcf77"),
]
VALORANT = COMMON + [
    DIAMOND,
    ("ascendant", "Ascendente", "#47e298"),
    ("immortal", "Inmortal", "#ff5079"),
    ("radiant", "Radiante", "#ffe397"),
]


def catalog():
    league, valorant = [], []
    for tier, name, color in LEAGUE:
        divisions = (" IV", " III", " II", " I") if tier not in {"master", "grandmaster", "challenger"} else ("",)
        for suffix in divisions:
            league.append(Rank(name + suffix, f"lol/{tier}.png", color))
    for tier, name, color in VALORANT:
        for suffix in (("",) if tier == "radiant" else (" 1", " 2", " 3")):
            code = 3 + len(valorant)
            valorant.append(Rank(name + suffix, f"val/{code}.png", color))
    return {"LOL": tuple(league), "VAL": tuple(valorant)}


RANKS = catalog()


@lru_cache(maxsize=5)
def emblem(image):
    pixmap = QPixmap(str(Path(__file__).parent / "assets" / "ranks" / image))
    if image.startswith("lol/") and not pixmap.isNull():
        # Los emblemas de LoL están centrados en un lienzo transparente 16:9.
        bounds = QRegion(pixmap.mask()).boundingRect()
        pixmap = pixmap.copy(bounds.adjusted(-6, -6, 6, 6))
    return pixmap


def custom_png(path):
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 24_000_000:
        raise ValueError("Elige una imagen PNG o JPG válida de hasta 24 megapíxeles.")
    if max(size.width(), size.height()) > 384:
        reader.setScaledSize(size.scaled(QSize(384, 384), Qt.KeepAspectRatio))
    image = reader.read()
    data = QBuffer()
    data.open(QIODevice.WriteOnly)
    if image.isNull() or not image.save(data, "PNG"):
        raise ValueError("No se pudo cargar la imagen.")
    return bytes(data.data().toBase64()).decode("ascii")


def custom_emblem(encoded):
    pixmap = QPixmap()
    pixmap.loadFromData(QByteArray.fromBase64(encoded.encode("ascii")), "PNG")
    return pixmap
