# -*- coding: utf-8 -*-
"""Almacenamiento local persistente (SQLite) de los contribuyentes."""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):
    # empaquetado con PyInstaller: la base se guarda junto al .exe, no en el
    # directorio temporal (que se borra al cerrar la app).
    DB_PATH = Path(sys.executable).resolve().parent / "datos_sunat.db"
else:
    DB_PATH = APP_DIR / "datos_sunat.db"


class Store:
    """Persistencia simple en SQLite (estilo localStorage pero con registros)."""

    def __init__(self, path: Path = DB_PATH):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS registros (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                ruc           TEXT NOT NULL,
                razon_social  TEXT NOT NULL DEFAULT '',
                nombre_comun  TEXT NOT NULL DEFAULT '',
                direccion     TEXT NOT NULL DEFAULT '',
                carpeta_sunat TEXT NOT NULL DEFAULT '',
                link_servidor TEXT NOT NULL DEFAULT ''
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS comprobantes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ruc         TEXT NOT NULL,
                tip_docu    TEXT NOT NULL,
                comprobante TEXT NOT NULL,
                mensaje     TEXT NOT NULL DEFAULT '',
                fecha_envio TEXT NOT NULL,
                UNIQUE (ruc, comprobante)
            )
            """
        )
        self.conn.commit()
        self._migrar()

    def _migrar(self):
        """Agrega columnas nuevas a bases ya existentes sin perder datos."""
        columnas = {f["name"] for f in self.conn.execute("PRAGMA table_info(registros)")}
        if "nombre_comun" not in columnas:
            self.conn.execute(
                "ALTER TABLE registros ADD COLUMN nombre_comun TEXT NOT NULL DEFAULT ''"
            )
            self.conn.commit()

    def listar(self, filtro: str = ""):
        sql = "SELECT * FROM registros"
        args = ()
        if filtro:
            like = f"%{filtro}%"
            sql += (
                " WHERE ruc LIKE ? OR razon_social LIKE ? OR nombre_comun LIKE ?"
                " OR direccion LIKE ? OR carpeta_sunat LIKE ? OR link_servidor LIKE ?"
            )
            args = (like,) * 6
        sql += " ORDER BY id ASC"
        return self.conn.execute(sql, args).fetchall()

    def obtener(self, id_: int):
        return self.conn.execute("SELECT * FROM registros WHERE id = ?", (id_,)).fetchone()

    def agregar(self, datos: dict) -> int:
        cur = self.conn.execute(
            "INSERT INTO registros"
            " (ruc, razon_social, nombre_comun, direccion, carpeta_sunat, link_servidor)"
            " VALUES (:ruc, :razon_social, :nombre_comun, :direccion, :carpeta_sunat, :link_servidor)",
            datos,
        )
        self.conn.commit()
        return cur.lastrowid

    def actualizar(self, id_: int, datos: dict) -> None:
        datos = dict(datos)
        datos["id"] = id_
        self.conn.execute(
            "UPDATE registros SET ruc = :ruc, razon_social = :razon_social,"
            " nombre_comun = :nombre_comun, direccion = :direccion,"
            " carpeta_sunat = :carpeta_sunat, link_servidor = :link_servidor WHERE id = :id",
            datos,
        )
        self.conn.commit()

    def eliminar(self, id_: int) -> None:
        self.conn.execute("DELETE FROM registros WHERE id = ?", (id_,))
        self.conn.commit()

    # ---------- comprobantes enviados ----------
    def guardar_comprobante(self, ruc: str, tip_docu: str, comprobante: str, mensaje: str) -> None:
        """Registra un comprobante enviado (o actualiza su mensaje si ya estaba)."""
        self.conn.execute(
            "INSERT INTO comprobantes (ruc, tip_docu, comprobante, mensaje, fecha_envio)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(ruc, comprobante) DO UPDATE SET"
            " mensaje = excluded.mensaje, fecha_envio = excluded.fecha_envio",
            (ruc, tip_docu, comprobante, mensaje, datetime.now().isoformat(timespec="seconds")),
        )
        self.conn.commit()

    def comprobantes(self, ruc: str) -> dict:
        """Comprobantes ya enviados de un RUC: {comprobante: fila}."""
        filas = self.conn.execute(
            "SELECT * FROM comprobantes WHERE ruc = ?", (ruc,)
        ).fetchall()
        return {f["comprobante"]: f for f in filas}

    def cerrar(self) -> None:
        self.conn.close()
