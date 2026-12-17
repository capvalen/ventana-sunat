# -*- coding: utf-8 -*-
"""Vista del servidor de un contribuyente.

Muestra los datos de la empresa y permite activar o detener su facturador.
Activar busca el «facturadorApp*.jar» en la carpeta SUNAT y lo levanta con
`java -jar <jar> server prod.yaml` en segundo plano. Como Java tarda en quedar
operativo, el estado pasa a «Levantando servidor» y una sonda hace POST a
/api/ActualizarPantalla.htm cada 5 s hasta que responde: ahí recién pasa a
«Activo». Un puerto 9000 abierto no alcanza, porque Java puede tenerlo tomado
mientras todavía inicializa.
"""

import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import bandeja
import ocurrencias
import servidor
from comun import (
    ACCENT,
    BG,
    BORDER,
    DANGER,
    FG,
    FG_DIM,
    OK,
    PANEL,
    PANEL_2,
    BotonIcono,
    fuente_iconos,
    glifo,
    icono,
)

INTERVALO_ESTADO_MS = 1500  # cada cuánto se revisa si el proceso sigue vivo
INTERVALO_SONDA_MS = 5000  # cada cuánto se prueba el POST mientras levanta
INTERVALO_SPINNER_MS = 140  # velocidad del spinner de «Levantando servidor»
ESPERA_ENVIO_MS = 5000  # pausa entre comprobante y comprobante en «Enviar todo»
ACEPTADO = "Enviado y Aceptado por SUNAT"

DETENIDO = "Detenido"
LEVANTANDO = "Levantando servidor"
ACTIVO = "Activo"

# columnas de la tabla de comprobantes: (título, x relativo, ancho relativo)
COLUMNAS_CABS = (
    ("N°", 0.00, 0.06),
    ("Documento", 0.06, 0.13),
    ("Comprobante", 0.19, 0.20),
    ("Situación", 0.39, 0.45),
    ("", 0.84, 0.16),
)
ALTO_ENCABEZADO = 30
ALTO_FILA = 52


class VistaServidor(ttk.Frame):
    """Datos del contribuyente + activar / detener su servidor."""

    def __init__(self, padre, store, al_volver=None):
        super().__init__(padre, style="TFrame", padding=(22, 18, 22, 18))
        self.store = store
        self.al_volver = al_volver
        self.registro = None
        self._vigia = None
        self._sonda = None
        self._activo = None
        self._sondando = False
        self._spinner = None
        self._giro = 0
        self._jar = None
        self._cabs = []
        self._arrancado = False
        self._avanzado = False
        self._enviando_todo = False
        self._orden_col = 0
        self._orden_desc = False
        self._crear_ui()

    # ---------- interfaz ----------
    def _crear_ui(self):
        cab = tk.Frame(self, bg=BG)
        cab.pack(fill="x", pady=(0, 16))

        if self.al_volver:
            atras = icono(
                cab, "arrow-left", tam=19, color=FG_DIM, fondo=BG, cursor="hand2", padx=8
            )
            atras.pack(side="left", padx=(0, 8))
            atras.bind("<Button-1>", lambda _e: self.al_volver())
            atras.bind("<Enter>", lambda _e: atras.configure(fg=FG, bg=PANEL_2))
            atras.bind("<Leave>", lambda _e: atras.configure(fg=FG_DIM, bg=BG))

        tk.Label(
            cab, text="Servidor", bg=BG, fg=FG, font=("Segoe UI Semibold", 16)
        ).pack(side="left")

        # muestra u oculta la columna de botones (activar, detener, etc.)
        self.btn_avanzado = BotonIcono(
            cab, "settings", "Modo avanzado", self.alternar_avanzado
        )
        self.btn_avanzado.pack(side="right")

        # ---- cuerpo: datos (60%) | botones en columna (40%) ----
        cuerpo = tk.Frame(self, bg=BG)
        cuerpo.pack(fill="x")
        self._cuerpo = cuerpo
        self._ancho_columnas = None

        # la columna de botones nace oculta (Modo avanzado la muestra).
        # pack_propagate(False) evita que crezca con el ancho de sus botones y
        # deje de respetar el ancho calculado.
        self.col_botones = tk.Frame(cuerpo, bg=BG)
        self.col_botones.pack_propagate(False)
        self._crear_botones(self.col_botones)

        izq = tk.Frame(cuerpo, bg=BG)
        izq.pack(side="left", fill="both", expand=True)
        self._izq = izq
        cuerpo.bind("<Configure>", self._repartir_columnas)

        tarjeta = tk.Frame(izq, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        tarjeta.pack(fill="x")
        cont = tk.Frame(tarjeta, bg=PANEL)
        cont.pack(fill="x", padx=24, pady=22)

        cab_emp = tk.Frame(cont, bg=PANEL)
        cab_emp.pack(fill="x")
        tk.Label(
            cab_emp, text=glifo("usuario"), font=fuente_iconos(24), bg=PANEL, fg=FG_DIM
        ).pack(side="left", padx=(0, 12))
        textos = tk.Frame(cab_emp, bg=PANEL)
        textos.pack(side="left", fill="x", expand=True)

        self.lbl_nombre = tk.Label(
            textos, text="", bg=PANEL, fg=FG, font=("Segoe UI Semibold", 18), anchor="w"
        )
        self.lbl_nombre.pack(fill="x")
        self.lbl_ruc = tk.Label(
            textos, text="", bg=PANEL, fg=FG_DIM, font=("Segoe UI", 10), anchor="w"
        )
        self.lbl_ruc.pack(fill="x", pady=(4, 0))

        self._fila_dato(cont, "razon_social", "Razón social")
        self._fila_dato(cont, "version_sfs", "Versión SFS")

        # estado del servidor, debajo de los datos del contribuyente
        fila_estado = tk.Frame(izq, bg=BG)
        fila_estado.pack(fill="x", pady=(14, 0))
        tk.Label(
            fila_estado, text=glifo("pc"), font=fuente_iconos(14), bg=BG, fg=FG_DIM
        ).pack(side="left", padx=(0, 8))
        self.lbl_bolita = tk.Label(fila_estado, text="●", bg=BG, fg=DANGER, font=("Segoe UI", 14))
        self.lbl_bolita.pack(side="left", padx=(0, 5))
        self.lbl_estado = tk.Label(
            fila_estado, text=DETENIDO, bg=BG, fg=DANGER, font=("Segoe UI Semibold", 11)
        )
        self.lbl_estado.pack(side="left")
        # spinner: solo visible mientras el servidor está levantando
        self.spinner = tk.Label(
            fila_estado, text="", bg=BG, fg=ACCENT, font=fuente_iconos(13)
        )

        self.lbl_mensaje = tk.Label(
            izq, text="", bg=BG, fg=FG_DIM, font=("Segoe UI", 9), anchor="w", justify="left"
        )
        self.lbl_mensaje.pack(fill="x", pady=(10, 0))

        # la tabla va fuera del reparto 60/40: ocupa todo el ancho de la vista
        self._crear_comprobantes(self)

    # ---------- comprobantes .cab ----------
    def _crear_comprobantes(self, padre):
        """Tabla de los .cab: Documento, Comprobante, Situación y Enviar."""
        cab = tk.Frame(padre, bg=BG)
        cab.pack(fill="x", pady=(18, 8))
        tk.Label(
            cab, text=glifo("bandeja"), font=fuente_iconos(15), bg=BG, fg=FG_DIM
        ).pack(side="left", padx=(0, 7))
        tk.Label(
            cab, text="Comprobantes", bg=BG, fg=FG, font=("Segoe UI Semibold", 13)
        ).pack(side="left")
        self.lbl_total_cabs = tk.Label(
            cab, text="", bg=BG, fg=FG_DIM, font=("Segoe UI", 9)
        )
        self.lbl_total_cabs.pack(side="left", padx=(10, 0))
        self.btn_enviar_todo = BotonIcono(
            cab, "bandeja", "Enviar todo", self.enviar_todo, variante="accent"
        )
        self.btn_enviar_todo.opciones_pack = {"side": "right", "padx": (0, 8)}
        self.btn_enviar_todo.pack(**self.btn_enviar_todo.opciones_pack)
        BotonIcono(cab, "recargar", "Refrescar", self.recargar_comprobantes).pack(
            side="right"
        )

        # el borde de 1 px da el aspecto de tabla
        marco = tk.Frame(padre, bg=BORDER)
        marco.pack(fill="both", expand=True)

        self.lienzo_cabs = tk.Canvas(marco, bg=BG, highlightthickness=0, bd=0)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.lienzo_cabs.yview)
        barra.pack(side="right", fill="y")
        self.lienzo_cabs.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        self.lienzo_cabs.configure(yscrollcommand=barra.set)

        self.lista_cabs = tk.Frame(self.lienzo_cabs, bg=BG)
        ventana = self.lienzo_cabs.create_window((0, 0), window=self.lista_cabs, anchor="nw")
        self.lista_cabs.bind(
            "<Configure>",
            lambda _e: self.lienzo_cabs.configure(scrollregion=self.lienzo_cabs.bbox("all")),
        )
        self.lienzo_cabs.bind(
            "<Configure>",
            lambda e: self.lienzo_cabs.itemconfigure(ventana, width=e.width),
        )
        self._enlazar_rueda(self.lienzo_cabs, self._rueda_cabs)
        self._crear_encabezado_tabla()

    def _rejilla(self, fondo, altura):
        """Fila de la tabla con alto fijo (las celdas se ubican con place)."""
        fila = tk.Frame(self.lista_cabs, bg=fondo, height=altura)
        fila.pack(fill="x")
        fila.pack_propagate(False)
        return fila

    def _ubicar(self, fila, indice, widget, alto):
        """Mantiene la celda en su columna, recalculando al cambiar el ancho."""
        _titulo, relx, relwidth = COLUMNAS_CABS[indice]

        def colocar(_evento=None):
            if not getattr(widget, "visible", True):
                return  # oculto a propósito: no debe volver a colocarse
            ancho = fila.winfo_width()
            if ancho < 4:
                return
            x = int(ancho * relx) + 10
            w = max(0, int(ancho * relwidth) - 20)
            widget.place(x=x, y=0, width=w, height=alto)

        fila.bind("<Configure>", colocar, add="+")
        widget.colocar = colocar  # permite recolocarlo tras ocultarlo
        widget.visible = True
        colocar()
        return widget

    def _celda(self, fila, indice, texto, fondo, fg, font, alto, anchor="w"):
        etiqueta = tk.Label(fila, text=texto, bg=fondo, fg=fg, font=font, anchor=anchor)
        return self._ubicar(fila, indice, etiqueta, alto)

    def _crear_encabezado_tabla(self):
        fila = self._rejilla(PANEL_2, ALTO_ENCABEZADO)
        for i, (titulo, _x, _a) in enumerate(COLUMNAS_CABS):
            texto = titulo
            ordenable = i < len(COLUMNAS_CABS) - 1
            if ordenable and self._orden_col == i:
                texto = f"{titulo} {'▼' if self._orden_desc else '▲'}"
            etiqueta = self._celda(
                fila, i, texto, PANEL_2, FG_DIM, ("Segoe UI Semibold", 9), ALTO_ENCABEZADO
            )
            if ordenable:
                etiqueta.configure(cursor="hand2")
                etiqueta.bind("<Button-1>", lambda _e, c=i: self._ordenar_por(c))

    def _ordenar_por(self, columna):
        """Clic en la cabecera: ordena por esa columna y alterna asc/desc."""
        if self._orden_col == columna:
            self._orden_desc = not self._orden_desc
        else:
            self._orden_col = columna
            self._orden_desc = False
        self._ordenar_cabs()
        self._dibujar_tabla()
        self.lienzo_cabs.yview_moveto(0)

    def _clave_orden(self, cab):
        columna = self._orden_col
        if columna == 0:
            return cab.get("_orden", 0)
        if columna == 1:
            return (cab.get("documento", ""), cab.get("num_docu", ""))
        if columna == 2:
            return cab.get("num_docu", "")
        return (cab.get("_sit_texto") or "").lower()

    def _ordenar_cabs(self):
        self._cabs.sort(key=self._clave_orden, reverse=self._orden_desc)

    # ---------- comprobantes: filas ----------
    def _rueda_cabs(self, evento):
        self.lienzo_cabs.yview_scroll(-int(evento.delta / 120), "units")

    def _enlazar_rueda(self, widget, accion):
        """La rueda no se propaga sola: se ata a cada hijo."""
        widget.bind("<MouseWheel>", accion)
        for hijo in widget.winfo_children():
            self._enlazar_rueda(hijo, accion)

    def recargar_comprobantes(self):
        """Escanea la carpeta y redibuja la tabla.

        La tabla sale de los archivos .cab presentes, no de la BD: solo se
        consulta la BD para saber si el comprobante escaneado ya fue enviado.
        """
        if not self.registro:
            return

        carpeta = (self.registro["carpeta_sunat"] or "").strip()
        self._cabs = servidor.leer_cabs(carpeta)
        self.lbl_total_cabs.configure(
            text=f"{len(self._cabs)} comprobante(s)" if self._cabs else "Sin comprobantes"
        )

        if self._cabs:
            enviados = self.store.comprobantes(self.registro["ruc"])
            print(
                f"[escaneo] {len(self._cabs)} en carpeta, "
                f"{len([c for c in self._cabs if c['num_docu'] in enviados])} ya en BD",
                flush=True,
            )
            for orden, cab in enumerate(self._cabs, start=1):
                cab["_orden"] = orden
                self._pintar_situacion(cab, enviados.get(cab["num_docu"]))

        self._ordenar_cabs()
        self._dibujar_tabla()

    def _dibujar_tabla(self):
        """Redibuja cabecera y filas desde `self._cabs` (respetando el orden)."""
        for hijo in self.lista_cabs.winfo_children():
            hijo.destroy()
        for cab in self._cabs:
            cab["_situacion"] = None
            cab["_boton"] = None

        self._crear_encabezado_tabla()

        if not self._cabs:
            tk.Label(
                self.lista_cabs,
                text="No hay archivos .cab en sunat_archivos\\sfs\\DATA.",
                bg=BG, fg=FG_DIM, font=("Segoe UI", 9),
            ).pack(anchor="w", padx=12, pady=10)
        else:
            for cab in self._cabs:
                cab["_fila"] = self._fila_cab(cab)

        # las filas nacen después de enlazar la rueda: hay que re-enlazarlas
        self._enlazar_rueda(self.lienzo_cabs, self._rueda_cabs)
        self._aplicar_visibilidad_botones()

    def _fila_cab(self, cab):
        """Una fila de la tabla, con su número correlativo y su botón Enviar."""
        fila = self._rejilla(PANEL, ALTO_FILA)

        self._celda(
            fila, 0, str(cab.get("_orden", "")), PANEL, FG_DIM,
            ("Segoe UI Semibold", 10), ALTO_FILA
        )
        self._celda(
            fila, 1, cab["documento"], PANEL, FG, ("Segoe UI Semibold", 10), ALTO_FILA
        )
        self._celda(fila, 2, cab["num_docu"], PANEL, FG, ("Segoe UI", 10), ALTO_FILA)
        lbl_situacion = self._celda(
            fila, 3, cab.get("_sit_texto", ""), PANEL, cab.get("_sit_fg", FG_DIM),
            ("Segoe UI", 9), ALTO_FILA
        )

        boton = BotonIcono(fila, "bandeja", "Enviar", lambda: self.enviar_cab(cab))
        self._ubicar(fila, 4, boton, ALTO_FILA - 8)
        cab["_boton"] = boton

        cab["_situacion"] = lbl_situacion

        # separador entre filas
        tk.Frame(self.lista_cabs, bg=BORDER, height=1).pack(fill="x")
        return fila

    def _pintar_situacion(self, cab, enviado):
        """Situación de la fila según la BD; si no está, queda pendiente."""
        if enviado:
            cab["_sit_texto"] = enviado["mensaje"]
            cab["_sit_fg"] = OK
            cab["_fecha_envio"] = enviado["fecha_envio"]
            # ya aceptado por SUNAT: su botón Enviar no debe mostrarse
            cab["_aceptado"] = enviado["mensaje"] == ACEPTADO
        else:
            cab["_sit_texto"] = "Pendiente de envío (no está en la BD)"
            cab["_sit_fg"] = FG_DIM
            cab["_fecha_envio"] = None
            cab["_aceptado"] = False
        self._refrescar_situacion(cab)

    def _refrescar_situacion(self, cab):
        etiqueta = cab.get("_situacion")
        if etiqueta is None or not etiqueta.winfo_exists():
            return
        etiqueta.configure(text=cab.get("_sit_texto", ""), fg=cab.get("_sit_fg", FG_DIM))

    # ---------- comprobantes: enviar ----------
    def enviar_cab(self, cab):
        """Botón Enviar de una fila: mismo flujo que `enviar_todo`."""
        self._enviar_unico(cab, cerrar=True)

    def _enviar_unico(self, cab, al_terminar=None, cerrar=False):
        """GenerarComprobante + enviarXML de un comprobante, en segundo plano.

        `al_terminar(estado, mensaje)` se llama en el hilo de Tk al finalizar.
        `cerrar=True` (envío individual) registra a ese único comprobante en el
        servidor y lo mueve a backup al ser aceptado.
        """
        if not self.registro:
            return
        if self.lbl_estado.cget("text") != ACTIVO:
            self._mensaje("El servidor debe estar activo para enviar.", DANGER)
            return
        cab["_sit_texto"] = "Enviando…"
        cab["_sit_fg"] = ACCENT
        self._refrescar_situacion(cab)

        print(
            f"[enviar] click -> documento={cab['documento']} "
            f"tip_docu={cab['tip_docu']} num_docu={cab['num_docu']} ruc={cab['ruc']}",
            flush=True,
        )

        def trabajo():
            estado, mensaje = servidor.enviar_comprobante(
                cab["ruc"], cab["tip_docu"], cab["num_docu"]
            )
            print(f"[enviar] resultado -> estado={estado!r} mensaje={mensaje!r}", flush=True)

            def al_volver():
                self._fin_envio(cab, estado, mensaje, cerrar=cerrar)
                if al_terminar:
                    al_terminar(estado, mensaje)

            try:
                self.after(0, al_volver)
            except tk.TclError:
                pass

        threading.Thread(target=trabajo, daemon=True).start()

    def _fin_envio(self, cab, estado, mensaje, cerrar=False):
        if estado == "ok":
            self.store.guardar_comprobante(
                cab["ruc"], cab["tip_docu"], cab["num_docu"], mensaje
            )
            print(f"[enviar] guardado en BD -> {cab['num_docu']}", flush=True)
            self._pintar_situacion(
                cab,
                {"mensaje": mensaje, "fecha_envio": datetime.now().isoformat(timespec="seconds")},
            )
            self._mensaje(f"{cab['num_docu']}: {mensaje}", OK)
            if mensaje == ACEPTADO:
                self._ocultar_enviar(cab)
                if cerrar:
                    threading.Thread(
                        target=self._cerrar_envio,
                        args=([cab],),
                        kwargs={"registro": dict(self.registro)},
                        daemon=True,
                    ).start()
            return

        self._registrar_ocurrencia(cab, estado, mensaje)
        if estado == "aviso":
            # GenerarComprobante dio un mensaje: se muestra y no se sigue
            print(f"[enviar] aviso de GenerarComprobante -> {cab['num_docu']}", flush=True)
            self._marcar_situacion(cab, mensaje)
            return

        print(f"[enviar] no se guardó (error) -> {cab['num_docu']}", flush=True)
        self._marcar_situacion(cab, mensaje)

    def _registrar_ocurrencia(self, cab, estado, mensaje):
        """Guarda en el .txt diario las fallas/avisos de un comprobante."""
        registro = self.registro or {}
        razon = ""
        try:
            razon = (registro["razon_social"] or "").strip()
        except (KeyError, IndexError, TypeError):
            pass
        ocurrencias.registrar(
            f"RUC {cab['ruc']} {razon} | {cab['documento']} {cab['num_docu']} | "
            f"{estado}: {mensaje}"
        )

    def _marcar_situacion(self, cab, mensaje):
        """Pinta el error en la fila sin tocar el label bajo el estado."""
        cab["_sit_texto"] = mensaje
        cab["_sit_fg"] = DANGER
        self._refrescar_situacion(cab)

    def _ocultar_enviar(self, cab):
        """Ya aceptado por SUNAT: su botón Enviar deja de mostrarse."""
        cab["_aceptado"] = True
        boton = cab.get("_boton")
        if boton is not None:
            boton.visible = False
            boton.place_forget()

    # ---------- comprobantes: enviar todo ----------
    def enviar_todo(self):
        """Envía cada comprobante pendiente, esperando ESPERA_ENVIO_MS entre uno y otro."""
        if self._enviando_todo:
            self._mensaje("Ya se está enviando todo…")
            return
        if self.lbl_estado.cget("text") != ACTIVO:
            self._mensaje("El servidor debe estar activo para enviar.", DANGER)
            return

        pendientes = [
            c for c in self._cabs
            if not c.get("_aceptado") and not c.get("_enviando")
        ]
        if not pendientes:
            self._mensaje("No hay comprobantes pendientes de envío.", FG_DIM)
            return

        self._enviando_todo = True
        self._aplicar_visibilidad_botones()  # oculta los botones de cada fila
        self._progreso_envio(len(pendientes))

        def trabajo():
            for indice, cab in enumerate(pendientes):
                cab["_enviando"] = True
                # bloques que se resuelven al terminar el envío
                espera = threading.Event()

                def al_terminar(_estado, _mensaje):
                    espera.set()

                def lanzar(c=cab, aviso=al_terminar, restantes=len(pendientes) - indice):
                    self._progreso_envio(restantes)
                    self._enviar_unico(c, al_terminar=aviso)

                try:
                    self.after(0, lanzar)
                except tk.TclError:
                    return
                espera.wait()
                cab["_enviando"] = False

                if indice < len(pendientes) - 1:
                    print(f"[enviar todo] esperando {ESPERA_ENVIO_MS // 1000}s…", flush=True)
                    time.sleep(ESPERA_ENVIO_MS / 1000)

            self._cerrar_envio(pendientes)

            try:
                self.after(0, self._fin_enviar_todo)
            except tk.TclError:
                pass

        threading.Thread(target=trabajo, daemon=True).start()

    def _progreso_envio(self, restantes):
        """«Enviando… (x restantes)» en el botón y en el mensaje."""
        sufijo = "restante" if restantes == 1 else "restantes"
        texto = f"Enviando… ({restantes} {sufijo})"
        self.btn_enviar_todo.configurar_texto(texto)
        self._mensaje(texto, ACCENT)

    def _cerrar_envio(self, pendientes, registro=None):
        """Al terminar la lista: registra las aceptadas y las mueve a backup."""
        registro = registro or self.registro
        if not registro:
            return

        aceptados = [
            c["num_docu"] for c in pendientes if c.get("_aceptado")
        ]
        print(f"[cierre] aceptados para registrar: {aceptados}", flush=True)
        if not aceptados:
            return

        link = (registro["link_servidor"] or "").strip()
        ok, mensaje = servidor.actualizar_registros_db(link, aceptados)
        print(f"[cierre] actualizarRegistrosDB -> ok={ok} mensaje={mensaje!r}", flush=True)
        if not ok:
            razon = (registro["razon_social"] or "").strip()
            ocurrencias.registrar(
                f"RUC {registro['ruc']} {razon} | cierre: {', '.join(aceptados)} | "
                f"error: {mensaje}"
            )
            return

        movidos, faltantes = servidor.mover_a_backup(
            (registro["carpeta_sunat"] or "").strip(), aceptados
        )
        if faltantes:
            print(f"[backup] sin archivos para: {faltantes}", flush=True)
        print(f"[backup] movidos={movidos}", flush=True)

    def _fin_enviar_todo(self):
        self._enviando_todo = False
        self.btn_enviar_todo.configurar_texto("Enviar todo")
        self._aplicar_visibilidad_botones()  # vuelven los botones de cada fila
        self._mensaje("Envío masivo terminado.", OK)

    def _repartir_columnas(self, evento=None):
        """Mantiene el reparto 60% datos / 40% botones (si están visibles)."""
        if not self.col_botones.winfo_manager():
            return  # columna oculta: los datos ocupan todo el ancho
        ancho = self._cuerpo.winfo_width()
        if ancho < 50:
            return
        botones = int(ancho * 0.40)
        if botones == self._ancho_columnas:
            return
        self._ancho_columnas = botones
        self.col_botones.configure(width=botones)

    def _crear_botones(self, columna):
        """Los cuatro botones, uno debajo del otro."""
        self.btn_activar = BotonIcono(
            columna, "rotar", "Activar servidor", self.activar, variante="accent"
        )
        self.btn_activar.pack(fill="x", pady=(0, 8))
        self.btn_detener = BotonIcono(
            columna, "x", "Detener servidor", self.detener, variante="danger"
        )
        self.btn_detener.pack(fill="x", pady=(0, 8))
        self.btn_datos = BotonIcono(
            columna, "datos", "Abrir carpeta de datos", self.abrir_datos
        )
        self.btn_datos.pack(fill="x", pady=(0, 8))
        self.btn_bandeja = BotonIcono(
            columna, "bandeja", "Abrir bandeja", self.abrir_bandeja
        )
        self.btn_bandeja.pack(fill="x")

    def _fila_dato(self, padre, clave, etiqueta):
        fila = tk.Frame(padre, bg=PANEL)
        fila.pack(fill="x", pady=(14, 0))
        tk.Label(
            fila, text=etiqueta, bg=PANEL, fg=FG_DIM, font=("Segoe UI", 9), width=14,
            anchor="w",
        ).pack(side="left")
        valor = tk.Label(
            fila, text="", bg=PANEL, fg=FG, font=("Segoe UI", 10), anchor="w", justify="left"
        )
        valor.pack(side="left", fill="x", expand=True)
        setattr(self, f"lbl_{clave}", valor)
        return valor

    # ---------- datos del contribuyente ----------
    def mostrar(self, registro):
        """Carga el contribuyente, revisa su carpeta y reanuda la vigilancia."""
        self.registro = registro
        razon_social = (registro["razon_social"] or "").strip()
        nombre = (registro["nombre_comun"] or "").strip() or razon_social or "(sin nombre)"

        self.lbl_nombre.configure(text=nombre)
        self.lbl_ruc.configure(text=f"RUC {registro['ruc']}")
        self.lbl_razon_social.configure(text=razon_social or "—")

        carpeta = (registro["carpeta_sunat"] or "").strip()
        self._jar = servidor.buscar_jar(carpeta)
        version = servidor.version_jar(self._jar)
        self.lbl_version_sfs.configure(
            text=version if version else f"Sin «{servidor.PREFIJO_JAR}-*.jar»"
        )
        self.lbl_mensaje.configure(text="")
        self._reanudar()
        self._actualizar_estado()
        self.recargar_comprobantes()
        # al cambiar de empresa el lienzo puede quedar con el scroll anterior:
        # se vuelve al inicio (también tras que Tk recalcule la región).
        self.lienzo_cabs.yview_moveto(0)
        self.lienzo_cabs.after_idle(lambda: self.lienzo_cabs.yview_moveto(0))
        self._aplicar_visibilidad_botones()
        self.autoarrancar()

    # ---------- modo avanzado ----------
    def alternar_avanzado(self):
        """Muestra u oculta la columna de botones."""
        self._avanzado = not self._avanzado
        if self._avanzado:
            self.col_botones.pack(side="right", fill="y", padx=(16, 0))
            self.btn_avanzado.configurar_texto("Ocultar botones")
            self._ancho_columnas = None
            self._repartir_columnas()
        else:
            self.col_botones.pack_forget()
            self.btn_avanzado.configurar_texto("Modo avanzado")

    # ---------- arranque automático ----------
    def autoarrancar(self):
        """Al entrar: libera el puerto 9000 y levanta el servidor."""
        self._arrancado = True
        self._mensaje("Preparando servidor…")

        def trabajo():
            servidor.detener_servidor()
            if self.registro:
                carpeta = (self.registro["carpeta_sunat"] or "").strip()
                resultado = servidor.activar_servidor(carpeta)
            else:
                resultado = (False, "Sin contribuyente.")
            try:
                self.after(0, lambda: self._fin_autoarranque(*resultado))
            except tk.TclError:
                pass

        threading.Thread(target=trabajo, daemon=True).start()

    def _fin_autoarranque(self, ok, mensaje):
        print(f"[autoarranque] ok={ok} mensaje={mensaje!r}", flush=True)
        self._mensaje(mensaje, OK if ok else DANGER)
        if ok:
            self._pintar_estado(LEVANTANDO)
            self._iniciar_sonda()
        else:
            self._actualizar_estado()

    # ---------- acciones ----------
    def activar(self):
        if not self.registro:
            return
        carpeta = (self.registro["carpeta_sunat"] or "").strip()
        if servidor.puerto_ocupado():
            # ya estaba levantado (quizá desde antes de abrir la app): se
            # confirma con el POST antes de darlo por activo.
            self._mensaje("El servidor ya está levantado; comprobando…")
            self._pintar_estado(LEVANTANDO)
            self._iniciar_sonda()
            return

        ok, mensaje = servidor.activar_servidor(carpeta)
        self._mensaje(mensaje, OK if ok else DANGER)
        if ok:
            self._pintar_estado(LEVANTANDO)
            self._iniciar_sonda()
        else:
            self._actualizar_estado()

    def detener(self):
        ok, mensaje = servidor.detener_servidor()
        self._mensaje(mensaje, OK if ok else FG_DIM)
        self._cancelar_sonda()
        self._activo = None  # forzar el repintado del estado
        self._actualizar_estado()

    def abrir_datos(self):
        carpeta = (self.registro["carpeta_sunat"] or "").strip() if self.registro else ""
        ok, mensaje = bandeja.abrir_carpeta_datos(carpeta)
        self._mensaje(mensaje, OK if ok else DANGER)

    def abrir_bandeja(self):
        """Vacía y refresca la bandeja y la abre en el navegador.

        Los dos POST al facturador se hacen en segundo plano para no congelar
        la ventana mientras el servidor responde.
        """
        self._mensaje("Preparando la bandeja del facturador…")

        def trabajo():
            ok, mensaje = bandeja.abrir_bandeja()
            try:
                self.after(0, lambda: self._mensaje(mensaje, OK if ok else DANGER))
            except tk.TclError:
                pass

        threading.Thread(target=trabajo, daemon=True).start()

    def _mensaje(self, texto, color=FG_DIM):
        self.lbl_mensaje.configure(text=texto, fg=color)

    # ---------- vigilancia del proceso ----------
    def _reanudar(self):
        """Al abrir el contribuyente: estado real y sonda si ya está operativo."""
        self._cancelar_sonda()
        self._actualizar_estado()

    def detener_vigia(self):
        """Frena la vigilancia, la sonda y el spinner (al cerrar la app)."""
        if self._vigia:
            self.after_cancel(self._vigia)
            self._vigia = None
        self._cancelar_sonda()
        if self._spinner is not None:
            self.after_cancel(self._spinner)
            self._spinner = None

    def _iniciar_sonda(self):
        """Prueba el POST cada INTERVALO_SONDA_MS hasta que el server responda."""
        if self._sonda:
            self.after_cancel(self._sonda)
            self._sonda = None
        if not self._sondando:
            self._sondando = True
            self._sondear()

    def _sondear(self):
        """Una vuelta de la sonda: POST en segundo plano, veredicto en el hilo Tk."""

        def trabajo():
            try:
                self.after(0, lambda: self._resultado_sonda(bandeja.consultar_pantalla()))
            except tk.TclError:
                pass  # la vista se destruyó mientras se consultaba

        threading.Thread(target=trabajo, daemon=True).start()

    def _resultado_sonda(self, operativo):
        if not self.winfo_exists() or not self._sondando:
            return  # la vista se cerró o la sonda ya terminó
        if not servidor.puerto_ocupado():
            # el proceso murió mientras levantaba: se dejó de esperar
            self._sondando = False
            self._sonda = None
            self._activo = None
            self._actualizar_estado()
            return
        if operativo:
            self._sondando = False
            self._sonda = None
            self._pintar_estado(ACTIVO)
            self._mensaje("Eliminando la bandeja del facturador…")
            self._preparar()
            return
        self._sonda = self.after(INTERVALO_SONDA_MS, self._sondear)

    def _preparar(self):
        """Al quedar operativo: EliminarBandeja y, al terminar, ActualizarPantalla."""

        def trabajo():
            resultado = bandeja.preparar_bandeja()
            try:
                self.after(0, lambda: self._fin_preparar(*resultado))
            except tk.TclError:
                pass  # la vista se destruyó mientras se consultaba

        threading.Thread(target=trabajo, daemon=True).start()

    def _fin_preparar(self, ok, mensaje):
        try:
            self._mensaje(mensaje, OK if ok else DANGER)
        except tk.TclError:
            pass

    def _cancelar_sonda(self):
        self._sondando = False
        if self._sonda:
            self.after_cancel(self._sonda)
            self._sonda = None

    def _actualizar_estado(self):
        if not self.registro or self._sondando:
            return
        activo = servidor.puerto_ocupado()
        if activo == self._activo:
            return
        self._activo = activo
        self._pintar_estado(ACTIVO if activo else DETENIDO)

    def _pintar_estado(self, texto):
        color = DANGER if texto == DETENIDO else (OK if texto == ACTIVO else ACCENT)
        self.lbl_bolita.configure(fg=color)
        self.lbl_estado.configure(text=texto, fg=color)
        self._animar_spinner(texto == LEVANTANDO)
        self._aplicar_visibilidad_botones()

    # ---------- botones Enviar ----------
    def _aplicar_visibilidad_botones(self):
        """Los botones Enviar (y «Enviar todo») solo se muestran con el servidor
        Activo; además, cada fila oculta el suyo si ya fue aceptada."""
        estado = getattr(self, "lbl_estado", None)
        if estado is None:
            return  # la UI aún se está construyendo
        activo = estado.cget("text") == ACTIVO
        # mientras corre «Enviar todo» los botones de cada fila se ocultan
        individuales = activo and not self._enviando_todo
        for cab in self._cabs:
            mostrar = individuales and not cab.get("_aceptado")
            self._mostrar_boton(cab.get("_boton"), mostrar)
        self._mostrar_boton(getattr(self, "btn_enviar_todo", None), activo)

    def _mostrar_boton(self, boton, visible):
        """Muestra u oculta un botón, sea de una celda (place) o de la cabecera (pack)."""
        if boton is None or not boton.winfo_exists():
            return
        boton.visible = visible
        if not visible:
            if getattr(boton, "colocar", None):
                boton.place_forget()
            else:
                boton.pack_forget()
            return
        if getattr(boton, "colocar", None):
            boton.colocar()  # vuelve a su celda con el ancho actual
        elif getattr(boton, "opciones_pack", None):
            boton.pack(**boton.opciones_pack)

    # ---------- spinner de "Levantando servidor" ----------
    def _animar_spinner(self, activo):
        if not activo:
            if self._spinner is not None:
                self.after_cancel(self._spinner)
                self._spinner = None
            self.spinner.pack_forget()
            self._giro = 0
            return
        if self._spinner is not None or self.spinner.winfo_ismapped():
            return
        self.spinner.pack(side="left", padx=(8, 0))
        self._girar()
        # el estado cambia antes de que la ventana esté mapeada: se fuerza el
        # layout para que el spinner aparezca de inmediato, no en el próximo ciclo
        self.update_idletasks()

    def _girar(self):
        self.spinner.configure(text=glifo(f"spinner_{self._giro}"))
        self._giro = (self._giro + 1) % 4
        self._spinner = self.after(INTERVALO_SPINNER_MS, self._girar)
