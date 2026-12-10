# -*- coding: utf-8 -*-
"""Pestaña API Dnis y RUCs: consulta el saldo del token contra Infocat.

Hace GET https://dnis.infocat.workers.dev/api/saldo/<token_dni> con el token
guardado en .env y muestra cliente, saldo mensual, registros consumidos y
consultas disponibles. Un circulito verde indica que la API respondió.
"""

import json
import threading
import tkinter as tk
import urllib.error
import urllib.request
from tkinter import ttk

from comun import (
    BG,
    DANGER,
    FG,
    FG_DIM,
    OK,
    PANEL,
    BotonIcono,
    fuente_iconos,
    glifo,
)
from config_env import get_env_value

URL_SALDO = "https://dnis.infocat.workers.dev/api/saldo"

CABECERAS = {
    "Accept": "application/json",
    "User-Agent": "VentanaSUNAT/1.0",
}

TIEMPO_LIMITE = 10  # segundos


def consultar_saldo(token: str, timeout: int = TIEMPO_LIMITE):
    """GET del saldo; devuelve (status, cuerpo). El cuerpo es {} si no es JSON."""
    pedido = urllib.request.Request(f"{URL_SALDO}/{token}", headers=CABECERAS)
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as respuesta:
            status = respuesta.status
            texto = respuesta.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        status = error.code
        texto = error.read().decode("utf-8", "replace")
    try:
        return status, json.loads(texto) if texto.strip() else {}
    except ValueError:
        return status, {}


class VistaApi(ttk.Frame):
    """Saldo y estado del token de la API de Dnis y RUCs."""

    def __init__(self, padre):
        super().__init__(padre, style="TFrame", padding=(22, 18, 22, 14))
        self._crear_cabecera()
        self._crear_datos()
        self.consultar()

    # ---------- interfaz ----------
    def _crear_cabecera(self):
        cab = tk.Frame(self, bg=BG)
        cab.pack(fill="x", pady=(0, 16))

        izq = tk.Frame(cab, bg=BG)
        izq.pack(side="left", anchor="nw")
        tk.Label(
            izq, text=glifo("datos"), font=fuente_iconos(17), bg=BG, fg=FG_DIM
        ).pack(side="left", padx=(0, 8))
        tk.Label(
            izq, text="API Dnis y RUCs", bg=BG, fg=FG, font=("Segoe UI Semibold", 16)
        ).pack(side="left")

        # botoncito de estado: verde = API activa; gris/rojo = sin respuesta
        self.lbl_punto = tk.Label(cab, text="", font=fuente_iconos(14), bg=BG, fg=FG_DIM)
        self.lbl_punto.pack(side="right", padx=(6, 0))
        self.lbl_estado = tk.Label(
            cab, text="Consultando…", bg=BG, fg=FG_DIM, font=("Segoe UI", 10)
        )
        self.lbl_estado.pack(side="right")

        BotonIcono(cab, "recargar", "Refrescar", self.consultar).pack(
            side="right", anchor="ne", padx=(0, 14)
        )

    def _crear_datos(self):
        tarjeta = tk.Frame(self, bg=PANEL)
        tarjeta.pack(fill="x")

        interior = tk.Frame(tarjeta, bg=PANEL)
        interior.pack(fill="x", padx=16, pady=14)

        self.valores = {}
        self.notas = {}
        for clave, etiqueta in (
            ("nombre", "Cliente"),
            ("saldo", "Saldo mensual"),
            ("consumido", "Registros consumidos"),
            ("dispobible", "Consultas disponibles"),
        ):
            tk.Label(
                interior, text=etiqueta, bg=PANEL, fg=FG_DIM, font=("Segoe UI", 9)
            ).pack(anchor="w", pady=(8 if clave != "nombre" else 0, 2))
            valor = tk.Label(
                interior,
                text="—",
                bg=PANEL,
                fg=FG,
                font=("Segoe UI Semibold", 13),
                anchor="w",
            )
            valor.pack(anchor="w")
            self.valores[clave] = valor
            if clave == "saldo":
                self.notas[clave] = tk.Label(
                    interior,
                    text="El saldo se reinicia mensualmente",
                    bg=PANEL,
                    fg=FG_DIM,
                    font=("Segoe UI", 9),
                )
                self.notas[clave].pack(anchor="w")

        self.lbl_nota = tk.Label(
            self, text="", bg=BG, fg=FG_DIM, font=("Segoe UI", 9)
        )
        self.lbl_nota.pack(anchor="w", pady=(10, 0))

    # ---------- consulta ----------
    def consultar(self):
        token = get_env_value("token_dni").strip()
        if not token:
            self._marcar_estado(
                "Sin token", FG_DIM,
                nota="Configurá el Token DNI en Configuración (se guarda en .env).",
            )
            return

        self.lbl_estado.configure(text="Consultando…", fg=FG_DIM)
        self.lbl_punto.configure(text="", fg=FG_DIM)

        def trabajo():
            try:
                status, cuerpo = consultar_saldo(token)
            except Exception as error:
                status, cuerpo = None, {"mensaje": str(error)}
            try:
                self.after(0, lambda: self._mostrar(status, cuerpo))
            except tk.TclError:
                return  # la vista se destruyó mientras se consultaba

        threading.Thread(target=trabajo, daemon=True).start()

    def _marcar_estado(self, texto, color, nota=""):
        self.lbl_estado.configure(text=texto, fg=color)
        self.lbl_punto.configure(text=glifo("listo"), fg=color)
        self.lbl_nota.configure(text=nota)

    def _mostrar(self, status, cuerpo):
        if status == 200 and cuerpo:
            self._marcar_estado("Activo", OK)
            for clave, valor in self.valores.items():
                dato = cuerpo.get(clave, "")
                valor.configure(text=str(dato) if dato not in ("", None) else "—")
            return

        if status is None:
            self._marcar_estado(
                "Sin conexión", DANGER,
                nota=f"No se pudo contactar {URL_SALDO}: {cuerpo.get('mensaje', '')}",
            )
        else:
            self._marcar_estado(
                f"Error {status}", DANGER,
                nota=f"La API respondió {status}: {cuerpo.get('mensaje') or cuerpo}",
            )
        for valor in self.valores.values():
            valor.configure(text="—")
