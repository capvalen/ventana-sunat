# -*- coding: utf-8 -*-
"""Ventana principal: saludo, listado de contribuyentes y acceso a configuración.

La tuerca abre la vista de configuración (ventana_configuracion.py) y la flecha
de vuelta al inicio. Las vistas se muestran y ocultan directamente, sin
animaciones.
"""

import datetime
import threading
import tkinter as tk
from tkinter import ttk

import servidor
from almacen import DB_PATH, Store
from comun import (
    ACCENT,
    BG,
    BORDER,
    FG,
    FG_DIM,
    OK,
    PANEL,
    PANEL_2,
    BotonIcono,
    VentanaBase,
    fuente_iconos,
    glifo,
    icono,
)
from ventana_api import VistaApi
from ventana_configuracion import VistaConfig
from ventana_local import VistaServidor
from version import VERSION

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def fecha_larga(fecha: datetime.date = None) -> str:
    """Ej.: lunes 30 de noviembre del 2026"""
    fecha = fecha or datetime.date.today()
    return f"{DIAS[fecha.weekday()]} {fecha.day} de {MESES[fecha.month - 1]} del {fecha.year}"


class VistaInicio(ttk.Frame):
    """Saludo, fecha y lista de contribuyentes guardados."""

    def __init__(self, padre, store: Store, al_abrir_config, al_abrir_registro):
        super().__init__(padre, style="TFrame", padding=(22, 18, 22, 14))
        self.store = store
        self.al_abrir_config = al_abrir_config
        self.al_abrir_registro = al_abrir_registro
        # links ya descargados: evita volver a bajar el zip en cada recarga
        self._descargados = set()
        # aviso de descarga ya mostrado por link, para conservarlo al volver
        self._descargas = {}

        self._crear_cabecera()
        self._crear_lista()
        self._crear_pie()
        self.recargar()

    # ---------- cabecera ----------
    def _crear_cabecera(self):
        cab = tk.Frame(self, bg=BG)
        cab.pack(fill="x", pady=(0, 16))

        saludo = tk.Frame(cab, bg=BG)
        saludo.pack(side="left", anchor="nw")
        tk.Label(saludo, text="Hola", bg=BG, fg=FG, font=("Segoe UI Semibold", 27)).pack(
            anchor="w"
        )
        tk.Label(
            saludo, text=f"Hoy: {fecha_larga()}", bg=BG, fg=FG_DIM, font=("Segoe UI", 12)
        ).pack(anchor="w", pady=(3, 0))

        # botón de configuración (tuerca de Tabler Icons)
        engranaje = icono(
            cab, "settings", tam=21, color=FG_DIM, fondo=BG, cursor="hand2", padx=9, pady=7
        )
        engranaje.pack(side="right", anchor="ne")
        engranaje.bind("<Button-1>", lambda _e: self.al_abrir_config())
        engranaje.bind("<Enter>", lambda _e: engranaje.configure(fg=ACCENT, bg=PANEL_2))
        engranaje.bind("<Leave>", lambda _e: engranaje.configure(fg=FG_DIM, bg=BG))

        # botón para volver a pedir los pendientes a cada servidor
        BotonIcono(cab, "recargar", "Refrescar", self._refrescar_todo).pack(
            side="right", anchor="ne", padx=(0, 12)
        )

    def _refrescar_todo(self):
        """Refrescar manual: permite volver a descargar de cada servidor."""
        self._descargados.clear()
        self._descargas.clear()
        self.recargar()

    # ---------- lista ----------
    def _crear_lista(self):
        encabezado = tk.Frame(self, bg=BG)
        encabezado.pack(anchor="w", fill="x")
        tk.Label(
            encabezado, text=glifo("usuario"), font=fuente_iconos(16), bg=BG, fg=FG_DIM
        ).pack(side="left", padx=(0, 7))
        tk.Label(
            encabezado, text="Contribuyentes", bg=BG, fg=FG, font=("Segoe UI Semibold", 13)
        ).pack(side="left")

        contenedor = tk.Frame(self, bg=BG)
        contenedor.pack(fill="both", expand=True)

        self.lienzo = tk.Canvas(contenedor, bg=BG, highlightthickness=0, bd=0)
        barra = ttk.Scrollbar(contenedor, orient="vertical", command=self.lienzo.yview)
        barra.pack(side="right", fill="y")
        self.lienzo.pack(side="left", fill="both", expand=True)
        self.lienzo.configure(yscrollcommand=barra.set)

        self.lista = tk.Frame(self.lienzo, bg=BG)
        self._ventana = self.lienzo.create_window((0, 0), window=self.lista, anchor="nw")
        self.lista.bind(
            "<Configure>",
            lambda _e: self.lienzo.configure(scrollregion=self.lienzo.bbox("all")),
        )
        self.lienzo.bind(
            "<Configure>", lambda e: self.lienzo.itemconfigure(self._ventana, width=e.width)
        )
        self.lienzo.bind("<MouseWheel>", self._rueda)

    def _rueda(self, evento):
        self.lienzo.yview_scroll(-int(evento.delta / 120), "units")

    # ---------- contenido ----------
    def _crear_pie(self):
        """Versión al final de la vista, debajo de la lista."""
        tk.Label(
            self, text=f"Versión {VERSION}", bg=BG, fg=FG_DIM, font=("Segoe UI", 9)
        ).pack(anchor="e", pady=(8, 0))

    def recargar(self):
        """Vuelve a dibujar la lista desde la base de datos."""
        for hijo in self.lista.winfo_children():
            hijo.destroy()

        filas = self.store.listar()
        total = len(filas)

        if not total:
            aviso = tk.Frame(self.lista, bg=BG)
            aviso.pack(fill="x", pady=(6, 0))
            tk.Label(
                aviso,
                text="Todavía no hay registros. Entrá a la configuración con la tuerca.",
                bg=BG,
                fg=FG_DIM,
                font=("Segoe UI", 10),
            ).pack(anchor="w")
            return

        for fila in filas:
            tarjeta = self._tarjeta(fila)
            self._pedir_contadores(fila, tarjeta)

    # ---------- comprobantes pendientes del servidor ----------
    def _pedir_contadores(self, fila, tarjeta):
        """Consulta en segundo plano los pendientes y actualiza la tarjeta.

        Si hay alguna factura o boleta pendiente, encadena la descarga del zip
        de comprobantes desde SUNAT y, al terminar, avisa cuántos .cab quedaron
        en la carpeta donde se descomprimió.
        """
        link_servidor = (fila["link_servidor"] or "").strip()
        if not link_servidor:
            return

        def trabajo():
            datos = servidor.listar_comprobantes_pendientes(link_servidor)
            try:
                self.after(0, lambda: self._mostrar_contadores(tarjeta, datos))
            except tk.TclError:
                return  # la vista se destruyó mientras se consultaba

            facturas = (datos or {}).get("facturas") or {}
            boletas = (datos or {}).get("boletas") or {}
            if not (
                (facturas.get("contador") or 0) > 0 or (boletas.get("contador") or 0) > 0
            ):
                return
            if link_servidor in self._descargados:
                return  # ya se bajó en esta sesión de la vista

            self._descargados.add(link_servidor)
            print(f"[descarga] {link_servidor} tiene pendientes, bajando zip…", flush=True)
            ok, mensaje = servidor.descargar_zip_comprobantes(
                link_servidor, fila["carpeta_sunat"]
            )
            print(f"[descarga] {link_servidor} -> ok={ok} mensaje={mensaje!r}", flush=True)
            if not ok:
                return  # sin zip nuevo no hay nada que avisar

            cantidad = len(servidor.leer_cabs(fila["carpeta_sunat"]))
            try:
                self.after(0, lambda: self._mostrar_descarga(tarjeta, link_servidor, cantidad))
                self.after(0, lambda: self._pedir_contadores(fila, tarjeta))
            except tk.TclError:
                pass

        threading.Thread(target=trabajo, daemon=True).start()

    def _mostrar_contadores(self, tarjeta, datos):
        etiqueta = tarjeta["contadores"]
        if not etiqueta.winfo_exists() or not datos:
            return
        facturas = (datos.get("facturas") or {}).get("contador", 0)
        boletas = (datos.get("boletas") or {}).get("contador", 0)
        etiqueta.configure(text=f"{facturas} Facturas, {boletas} Boletas")

    def _mostrar_descarga(self, tarjeta, link_servidor, cantidad):
        """Avisa en la tarjeta cuántos comprobantes .cab dejó la descompresión."""
        self._descargas[link_servidor] = cantidad
        aviso = tarjeta["aviso"]
        if not aviso.winfo_exists():
            return
        tarjeta["texto_aviso"].configure(text=f"Descargado {cantidad} comprobantes")
        aviso.pack(anchor="e", pady=(3, 0))

    def _tarjeta(self, fila):
        nombre_comun = (fila["nombre_comun"] or "").strip()
        razon_social = (fila["razon_social"] or "").strip()
        titulo = nombre_comun or razon_social or "(sin nombre)"

        tarjeta = tk.Frame(self.lista, bg=PANEL, cursor="hand2")
        tarjeta.pack(fill="x", pady=(0, 8))

        interior = tk.Frame(tarjeta, bg=PANEL)
        interior.pack(fill="x", padx=14, pady=11)

        ico_persona = tk.Label(
            interior, text=glifo("usuario"), font=fuente_iconos(20), bg=PANEL, fg=FG_DIM
        )
        ico_persona.pack(side="left", padx=(0, 12))

        texto = tk.Frame(interior, bg=PANEL)
        texto.pack(side="left", fill="x", expand=True)

        chevron = tk.Label(
            interior, text=glifo("flecha"), font=fuente_iconos(20), bg=PANEL, fg=FG_DIM
        )
        chevron.pack(side="right", padx=(8, 0))

        # bloque derecho (a la izquierda del chevron): los contadores de
        # pendientes y, justo debajo, el aviso de descarga.
        bloque = tk.Frame(interior, bg=PANEL)
        bloque.pack(side="right")

        # contadores de pendientes: al inicio van vacíos; se llenan cuando
        # responde el servidor.
        lbl_contadores = tk.Label(
            bloque, text="", bg=PANEL, fg=FG_DIM, font=("Segoe UI", 9), anchor="e"
        )
        lbl_contadores.pack(anchor="e")

        # aviso de descarga: icono + «Descargado N comprobantes» en verde. No se
        # empaqueta hasta que el zip terminó de bajar y descomprimirse.
        aviso = tk.Frame(bloque, bg=PANEL)
        ico_descarga = tk.Label(
            aviso, text=glifo("descarga"), font=fuente_iconos(15), bg=PANEL, fg=OK
        )
        ico_descarga.pack(side="left", padx=(0, 5))
        lbl_aviso = tk.Label(aviso, text="", bg=PANEL, fg=OK, font=("Segoe UI", 9))
        lbl_aviso.pack(side="left")

        link_servidor = (fila["link_servidor"] or "").strip()
        if link_servidor in self._descargas:
            lbl_aviso.configure(
                text=f"Descargado {self._descargas[link_servidor]} comprobantes"
            )
            aviso.pack(anchor="e", pady=(3, 0))

        lbl_titulo = tk.Label(
            texto, text=titulo, bg=PANEL, fg=FG, font=("Segoe UI Semibold", 12), anchor="w"
        )
        lbl_titulo.pack(fill="x")
        lbl_ruc = tk.Label(
            texto,
            text=f"RUC {fila['ruc']}",
            bg=PANEL,
            fg=FG_DIM,
            font=("Segoe UI", 10),
            anchor="w",
        )
        lbl_ruc.pack(fill="x", pady=(4, 0))
        lbl_razon = tk.Label(
            texto, text=razon_social, bg=PANEL, fg=FG_DIM, font=("Segoe UI", 10), anchor="w"
        )
        lbl_razon.pack(fill="x")

        widgets = (
            tarjeta,
            interior,
            texto,
            ico_persona,
            bloque,
            lbl_contadores,
            aviso,
            ico_descarga,
            lbl_aviso,
            chevron,
            lbl_titulo,
            lbl_ruc,
            lbl_razon,
        )
        for widget in widgets:
            widget.bind("<Button-1>", lambda _e, i=fila["id"]: self.al_abrir_registro(i))
            widget.bind("<MouseWheel>", self._rueda)
            widget.bind(
                "<Enter>",
                lambda _e, ws=widgets, c=chevron: (
                    [w.configure(bg=PANEL_2) for w in ws],
                    c.configure(fg=FG),
                ),
            )
            widget.bind(
                "<Leave>",
                lambda _e, ws=widgets, c=chevron: (
                    [w.configure(bg=PANEL) for w in ws],
                    c.configure(fg=FG_DIM),
                ),
            )
        return {"contadores": lbl_contadores, "aviso": aviso, "texto_aviso": lbl_aviso}


class Pestana(tk.Frame):
    """Pestaña propia: fondo suave, chevron y subrayado de acento al estar activa."""

    def __init__(self, padre, titulo, al_elegir):
        super().__init__(padre, bg=BG, cursor="hand2")
        self.al_elegir = al_elegir
        self.activa = False

        self._fila = tk.Frame(self, bg=BG, cursor="hand2")
        self._fila.pack(padx=14, pady=(8, 7))
        self._flecha = tk.Label(
            self._fila,
            text=glifo("flecha"),
            font=fuente_iconos(12),
            bg=BG,
            fg=BG,
            cursor="hand2",
        )
        self._flecha.pack(side="left", padx=(0, 7))
        self._texto = tk.Label(
            self._fila,
            text=titulo,
            bg=BG,
            fg=FG_DIM,
            font=("Segoe UI Semibold", 10),
            cursor="hand2",
        )
        self._texto.pack(side="left")
        self._subrayado = tk.Frame(self, bg=BG, height=2)
        self._subrayado.pack(fill="x")

        for widget in (self, self._fila, self._flecha, self._texto):
            widget.bind("<Button-1>", lambda _e: self.al_elegir())
            widget.bind("<Enter>", self._entrar)
            widget.bind("<Leave>", self._salir)

    def marcar(self, activa: bool):
        self.activa = activa
        fondo = PANEL if activa else BG
        self.configure(bg=fondo)
        self._fila.configure(bg=fondo)
        self._texto.configure(bg=fondo, fg=FG if activa else FG_DIM)
        self._flecha.configure(bg=fondo, fg=ACCENT if activa else fondo)
        self._subrayado.configure(bg=ACCENT if activa else BG)

    def _entrar(self, _evento=None):
        if self.activa:
            return
        self.configure(bg=PANEL)
        self._fila.configure(bg=PANEL)
        self._texto.configure(bg=PANEL, fg=FG)
        self._flecha.configure(bg=PANEL, fg=PANEL)

    def _salir(self, evento=None):
        if self.activa:
            return
        # el <Leave> también llega al pasar de un hijo a otro: se ignora si el
        # puntero sigue dentro de la pestaña.
        if evento is not None:
            bajo = self.winfo_containing(evento.x_root, evento.y_root)
            if bajo is not None and (
                bajo is self or str(bajo).startswith(str(self) + ".")
            ):
                return
        self.marcar(False)


class App(VentanaBase):
    """Ventana principal con las vistas de inicio, configuración y servidor."""

    def __init__(self):
        super().__init__(
            titulo="Ventana SUNAT",
            ancho=1060,
            alto=700,
            min_ancho=900,
            min_alto=560,
        )
        self.store = Store(DB_PATH)

        # pestañas principales: Contribuyentes y API Dnis y RUCs
        self.area_pestanas = tk.Frame(self.cuerpo, bg=BG)
        barra = tk.Frame(self.area_pestanas, bg=BG)
        barra.pack(fill="x", padx=22, pady=(14, 0))
        tk.Frame(self.area_pestanas, bg=BORDER, height=1).pack(fill="x")
        self.contenido_pestanas = tk.Frame(self.area_pestanas, bg=BG)
        self.contenido_pestanas.pack(fill="both", expand=True)

        self.vista_inicio = VistaInicio(
            self.contenido_pestanas,
            self.store,
            al_abrir_config=self.mostrar_config,
            al_abrir_registro=self.abrir_registro,
        )
        self.vista_api = VistaApi(self.contenido_pestanas)

        self._pestanas = {
            "inicio": (
                Pestana(barra, "Contribuyentes", lambda: self._elegir_pestana("inicio")),
                self.vista_inicio,
            ),
            "api": (
                Pestana(barra, "API Dnis y RUCs", lambda: self._elegir_pestana("api")),
                self.vista_api,
            ),
        }
        for pestana, _vista in self._pestanas.values():
            pestana.pack(side="left", padx=(0, 4))

        self._pestana_actual = None
        self._elegir_pestana("inicio")

        self.vista_config = VistaConfig(
            self.cuerpo, self.store, al_volver=self.mostrar_inicio
        )
        self.vista_servidor = VistaServidor(
            self.cuerpo, self.store, al_volver=self.mostrar_inicio
        )

        self._vista_actual = None
        self._mostrar(self.area_pestanas)

    # ---------- navegación ----------
    def _elegir_pestana(self, nombre):
        if self._pestana_actual == nombre:
            return
        anterior = self._pestanas.get(self._pestana_actual)
        if anterior:
            anterior[1].pack_forget()
        self._pestanas[nombre][1].pack(fill="both", expand=True)
        for clave, (pestana, _vista) in self._pestanas.items():
            pestana.marcar(clave == nombre)
        self._pestana_actual = nombre

    def _mostrar(self, vista):
        if self._vista_actual is vista:
            return
        if self._vista_actual is not None:
            self._vista_actual.pack_forget()
        vista.pack(fill="both", expand=True)
        self._vista_actual = vista

    def mostrar_config(self):
        self.vista_config.recargar()
        self.poner_titulo("Ventana SUNAT — Configuración")
        self._mostrar(self.vista_config)

    def mostrar_inicio(self):
        self.vista_inicio.recargar()
        self.vista_api.consultar()
        self.poner_titulo("Ventana SUNAT")
        self._mostrar(self.area_pestanas)

    def abrir_registro(self, id_):
        """Al elegir un contribuyente: abre su vista de servidor."""
        registro = self.store.obtener(id_)
        if not registro:
            return
        self.vista_servidor.mostrar(registro)
        self.poner_titulo("Ventana SUNAT — Servidor")
        self._mostrar(self.vista_servidor)

    def cerrar(self):
        """Cierra la app matando todo lo que haya quedado escuchando en el 9000."""
        self.vista_servidor.detener_vigia()
        servidor.detener_servidor()
        self.store.cerrar()
        super().cerrar()


if __name__ == "__main__":
    App().mainloop()
