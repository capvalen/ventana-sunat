# -*- coding: utf-8 -*-
"""Manejo del archivo .env del proyecto.

Centraliza la carga de variables (load_dotenv) y la escritura de valores
(set_key). Las claves que maneja hoy: llave_php y token_dni. Se leen con
get_env_value() y se actualizan con set_env_value().

Si el .env no existe (primera ejecución, o el exe recién compilado sin
archivo al lado) se crea con los valores de VALORES_DEFECTO. Lo mismo con
las claves que falten en un .env ya existente.

Ubicación del .env: junto a los fuentes en desarrollo, pero junto al
ejecutable en el build de PyInstaller (ahí __file__ apunta a la carpeta
temporal de extracción, no al lado del .exe).
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv, set_key

VALORES_DEFECTO = {
    "llave_php": "DEMO",
    "token_dni": "demo-fb2a1f6e5d4c3b2a1f6",
}


def _directorio_base() -> Path:
    """Carpeta donde debe vivir el .env según se esté en build o no."""
    if getattr(sys, "frozen", False):  # exe de PyInstaller
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = _directorio_base()
ENV_PATH = BASE_DIR / ".env"


def _asegurar_env() -> None:
    """Crea el .env (o completa claves faltantes) con los valores por defecto."""
    try:
        if not ENV_PATH.exists():
            lineas = [f"{clave}='{valor}'" for clave, valor in VALORES_DEFECTO.items()]
            ENV_PATH.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    except OSError:
        # Sin permiso de escritura (p. ej. en Archivos de Programa): los
        # valores por defecto quedan solo en el entorno de este proceso.
        for clave, valor in VALORES_DEFECTO.items():
            os.environ.setdefault(clave, valor)
        return
    # Claves que faltan en un .env ya existente: se agregan al archivo.
    for clave, valor in VALORES_DEFECTO.items():
        if clave not in os.environ:
            try:
                set_env_value(clave, valor)
            except OSError:
                os.environ.setdefault(clave, valor)


def get_env_value(clave: str) -> str:
    """Devuelve una clave guardada en .env (o la del entorno)."""
    return os.environ.get(clave, "")


def set_env_value(clave: str, valor: str) -> None:
    """Escribe una clave en .env y refresca la variable de entorno."""
    set_key(str(ENV_PATH), clave, valor)
    os.environ[clave] = valor


load_dotenv(ENV_PATH)
_asegurar_env()
