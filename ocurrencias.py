# -*- coding: utf-8 -*-
"""Registro diario de ocurrencias (fallas de envío) en un .txt.

El archivo se llama «ocurrencia_DD-MM-YYYY.txt» y vive junto al ejecutable
(o junto a los fuentes en desarrollo). Si ya existe se agrega al final; si no,
se crea.
"""

import sys
from datetime import datetime
from pathlib import Path


def _directorio_base() -> Path:
    if getattr(sys, "frozen", False):  # exe de PyInstaller
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def registrar(texto: str) -> None:
    """Agrega una línea con hora al archivo de ocurrencias de hoy."""
    ahora = datetime.now()
    archivo = _directorio_base() / f"ocurrencia_{ahora.strftime('%d-%m-%Y')}.txt"
    linea = f"[{ahora.strftime('%H:%M:%S')}] {texto}\n"
    try:
        with open(archivo, "a", encoding="utf-8") as f:
            f.write(linea)
    except OSError:
        pass
