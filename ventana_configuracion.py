# -*- coding: utf-8 -*-
"""Ventana SUNAT: vista de configuración de contribuyentes.

VistaConfig se puede embeber en la ventana principal (que la abre deslizándose)
o abrirse sola al ejecutar este archivo directamente.
"""

import os
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from almacen import DB_PATH, Store
from comun import (
    BG,
    DANGER_HI,
    FG,
    FG_DIM,
    HOVER,
    OK,
    PANEL,
    PANEL_2,
    BotonIcono,
    VentanaBase,
    fuente_iconos,
    glifo,
    icono,
    solo_digitos,
)
from config_env import get_env_value, set_env_value
from servidor import patch_json, url_base


class VistaConfig(ttk.Frame):
    """Formulario + listado de contribuyentes (vista de configuración)."""

    def __init__(self, padre, store: Store, al_volver=None):
        super().__init__(padre, style="TFrame", padding=(16, 12, 16, 12))
        self.store = store
        self.al_volver = al_volver
        self.id_actual = None  # None = registro nuevo
        self._ancho_panel = 0

        self._crear_cabecera()
        self._crear_layout()
        self.recargar()

        self.bind("<Configure>", self._ajustar_panel)
        tope = self.winfo_toplevel()
        tope.bind("<Control-s>", lambda _e: self.guardar())
        tope.bind("<Escape>", lambda _e: self.limpiar())

    # ---------- cabecera ----------
    def _crear_cabecera(self):
        cab = ttk.Frame(self)
        cab.pack(fill="x", pady=(0, 12))

        if self.al_volver:
            atras = icono(cab, "arrow-left", tam=19, color=FG_DIM, fondo=BG, cursor="hand2", padx=8)
            atras.pack(side="left", padx=(0, 8))
            atras.bind("<Button-1>", lambda _e: self.al_volver())
            atras.bind("<Enter>", lambda _e: atras.configure(fg=FG, bg=HOVER))
            atras.bind("<Leave>", lambda _e: atras.configure(fg=FG_DIM, bg=BG))

        engranaje = icono(cab, "settings", tam=18, color=FG_DIM, fondo=BG)
        engranaje.pack(side="left", padx=(0, 8))
        ttk.Label(cab, text="Configuración", style="Titulo.TLabel").pack(side="left")
        ttk.Label(cab, text="Ventana SUNAT", style="Estado.TLabel").pack(
            side="left", padx=(10, 0), pady=(4, 0)
        )

    # ---------- layout ----------
    def _crear_layout(self):
        raiz = self

        # barra de busqueda
        barra = ttk.Frame(raiz)
        barra.pack(fill="x", pady=(0, 10))
        lupa = icono(barra, "buscar", tam=16, color=FG_DIM, fondo=BG)
        lupa.pack(side="left", padx=(0, 6))
        ttk.Label(barra, text="Buscar", style="Estado.TLabel").pack(side="left", padx=(0, 8))
        self.var_buscar = tk.StringVar()
        self.var_buscar.trace_add("write", lambda *_: self.recargar())
        ttk.Entry(barra, textvariable=self.var_buscar, width=42).pack(side="left")
        BotonIcono(barra, "x", "Limpiar", lambda: self.var_buscar.set("")).pack(
            side="left", padx=8
        )

        cuerpo = ttk.Frame(raiz)
        cuerpo.pack(fill="both", expand=True)

        # --- formulario (derecha) ---
        # Se empaqueta ANTES que la lista a propósito: así reserva su ancho y la
        # lista ocupa lo que sobra. Si se empaqueta después, el Treeview (que pide
        # mucho ancho por sus columnas) se come el espacio y deja el panel fino.
        der = ttk.Frame(cuerpo, style="Panel.TFrame", padding=16)
        der.pack(side="right", fill="y", padx=(16, 0))
        der.pack_propagate(False)
        self.panel_datos = der

        # --- lista (izquierda) ---
        izq = ttk.Frame(cuerpo)
        izq.pack(side="left", fill="both", expand=True)

        contenedor_tabla = ttk.Frame(izq)
        contenedor_tabla.pack(fill="both", expand=True)

        cols = (
            "id",
            "ruc",
            "razon_social",
            "nombre_comun",
            "direccion",
            "carpeta_sunat",
            "link_servidor",
        )
        encabezados = {
            "id": ("#", 40, "center"),
            "ruc": ("RUC", 92, "w"),
            "razon_social": ("Razón social", 175, "w"),
            "nombre_comun": ("Nombre común", 150, "w"),
            "direccion": ("Dirección", 160, "w"),
            "carpeta_sunat": ("Carpeta SUNAT", 175, "w"),
            "link_servidor": ("Link servidor", 150, "w"),
        }
        self.tabla = ttk.Treeview(
            contenedor_tabla, columns=cols, show="headings", selectmode="browse"
        )
        for c in cols:
            texto, ancho, alin = encabezados[c]
            self.tabla.heading(c, text=texto)
            self.tabla.column(c, width=ancho, anchor=alin, stretch=(c != "id"))
        self.tabla.pack(side="left", fill="both", expand=True)

        vsb = ttk.Scrollbar(contenedor_tabla, orient="vertical", command=self.tabla.yview)
        vsb.pack(side="right", fill="y")
        hsb = ttk.Scrollbar(izq, orient="horizontal", command=self.tabla.xview)
        hsb.pack(fill="x")
        self.tabla.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tabla.bind("<<TreeviewSelect>>", self._al_seleccionar)
        self.tabla.bind("<Double-1>", lambda _e: self.abrir_carpeta())

        ttk.Label(
            izq,
            text="Seleccioná una fila para editar  ·  doble clic para abrir la carpeta",
            style="Estado.TLabel",
        ).pack(anchor="w", pady=(6, 0))

        # --- formulario (derecha): contenido desplazable ---
        # El panel no siempre entra entero (sobre todo sin maximizar), así que se
        # envuelve en un canvas con barra vertical para poder desplazarlo.
        self.lienzo_form = tk.Canvas(der, bg=PANEL, highlightthickness=0, bd=0)
        barra_form = ttk.Scrollbar(der, orient="vertical", command=self.lienzo_form.yview)
        barra_form.pack(side="right", fill="y")
        self.lienzo_form.pack(side="left", fill="both", expand=True)
        self.lienzo_form.configure(yscrollcommand=barra_form.set)

        form = ttk.Frame(self.lienzo_form, style="Panel.TFrame")
        self._ventana_form = self.lienzo_form.create_window((0, 0), window=form, anchor="nw")
        form.bind(
            "<Configure>",
            lambda _e: self.lienzo_form.configure(scrollregion=self.lienzo_form.bbox("all")),
        )
        self.lienzo_form.bind(
            "<Configure>",
            lambda e: self.lienzo_form.itemconfigure(self._ventana_form, width=e.width),
        )

        ttk.Label(
            form,
            text="Datos del contribuyente",
            style="Panel.TLabel",
            font=("Segoe UI Semibold", 12),
        ).pack(anchor="w", pady=(0, 14))

        self.campos = {}
        self._campo(form, "ruc", "RUC", solo_numeros=True)
        self._campo(form, "razon_social", "Razón social")
        self._campo(form, "nombre_comun", "Nombre común")
        self._campo(form, "direccion", "Dirección")
        self._campo(form, "carpeta_sunat", "Carpeta SUNAT", con_boton=True)
        self._campo(form, "link_servidor", "Link servidor")

        acciones = ttk.Frame(form, style="Panel.TFrame")
        acciones.pack(fill="x", pady=(18, 0))
        BotonIcono(acciones, "guardar", "Guardar", self.guardar, variante="accent").pack(
            fill="x", pady=4
        )
        BotonIcono(acciones, "nuevo", "Nuevo / Limpiar", self.limpiar).pack(fill="x", pady=4)
        BotonIcono(acciones, "papelera", "Eliminar", self.eliminar, variante="danger").pack(
            fill="x", pady=4
        )

        # --- claves de acceso (se guardan en .env, no en la base) ---
        ttk.Separator(form, orient="horizontal").pack(fill="x", pady=(18, 12))
        ttk.Label(
            form,
            text="Claves de acceso",
            style="Panel.TLabel",
            font=("Segoe UI Semibold", 12),
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(
            form,
            text="Se guardan en el archivo .env del proyecto.",
            style="Estado.TLabel",
        ).pack(anchor="w", pady=(0, 6))

        self.entradas_env = {}
        for clave, etiqueta in (("llave_php", "Llave PHP"), ("token_dni", "Token DNI")):
            ttk.Label(form, text=etiqueta, style="Field.TLabel").pack(anchor="w", pady=(6, 3))
            entrada = ttk.Entry(form)
            entrada.pack(fill="x")
            entrada.insert(0, get_env_value(clave))
            self.entradas_env[clave] = entrada

        BotonIcono(form, "guardar", "Guardar claves", self.guardar_claves, variante="accent").pack(
            fill="x", pady=(10, 4)
        )
        self._enlazar_rueda(form)

        self.lbl_estado = ttk.Label(raiz, text="", style="Estado.TLabel")
        self.lbl_estado.pack(anchor="w", pady=(10, 0))
        self._estado(f"Base de datos: {DB_PATH}")

    # ---------- helpers ----------
    def _ajustar_panel(self, _evento=None):
        """El panel de datos acompaña el ancho de la vista (nunca queda corto)."""
        ancho = max(380, min(520, int(self.winfo_width() * 0.32)))
        if ancho != self._ancho_panel:
            self._ancho_panel = ancho
            self.panel_datos.configure(width=ancho)

    def _rueda_form(self, evento):
        self.lienzo_form.yview_scroll(-int(evento.delta / 120), "units")

    def _enlazar_rueda(self, widget):
        """La rueda debe estar atada a cada hijo: Tk no la propaga al contenedor."""
        widget.bind("<MouseWheel>", self._rueda_form)
        for hijo in widget.winfo_children():
            self._enlazar_rueda(hijo)

    def _campo(self, padre, clave, etiqueta, con_boton=False, solo_numeros=False):
        ttk.Label(padre, text=etiqueta, style="Field.TLabel").pack(anchor="w", pady=(8, 3))
        if con_boton:
            fila = ttk.Frame(padre, style="Panel.TFrame")
            fila.pack(fill="x")
            entrada = ttk.Entry(fila)
            entrada.pack(side="left", fill="x", expand=True)
            carpeta = tk.Label(
                fila,
                text=glifo("carpeta"),
                font=fuente_iconos(15),
                bg=PANEL_2,
                fg=FG_DIM,
                padx=6,
                pady=7,
                cursor="hand2",
            )
            carpeta.pack(side="left", padx=(6, 0))
            carpeta.bind("<Button-1>", lambda _e: self.elegir_carpeta())
            carpeta.bind("<Enter>", lambda _e: carpeta.configure(bg=HOVER, fg=FG))
            carpeta.bind("<Leave>", lambda _e: carpeta.configure(bg=PANEL_2, fg=FG_DIM))
        else:
            entrada = ttk.Entry(padre)
            entrada.pack(fill="x")
        if solo_numeros:
            entrada.configure(
                validate="key",
                validatecommand=(self.register(solo_digitos), "%P"),
            )
        self.campos[clave] = entrada
        return entrada

    # ---------- datos ----------
    def _datos_formulario(self):
        return {k: e.get().strip() for k, e in self.campos.items()}

    def _estado(self, texto, color=FG_DIM):
        self.lbl_estado.configure(text=texto, foreground=color)

    def recargar(self):
        seleccion = self.id_actual
        self.tabla.delete(*self.tabla.get_children())
        for fila in self.store.listar(self.var_buscar.get().strip()):
            self.tabla.insert(
                "",
                "end",
                iid=str(fila["id"]),
                values=(
                    fila["id"],
                    fila["ruc"],
                    fila["razon_social"],
                    fila["nombre_comun"],
                    fila["direccion"],
                    fila["carpeta_sunat"],
                    fila["link_servidor"],
                ),
            )
        if seleccion is not None and self.tabla.exists(str(seleccion)):
            self.tabla.selection_set(str(seleccion))
        total = len(self.tabla.get_children())
        self._estado(f"{total} registro(s)  ·  Base de datos: {DB_PATH}")

    def seleccionar(self, id_: int):
        """Carga un registro en el formulario (usado por la ventana principal)."""
        self.id_actual = int(id_)
        fila = self.store.obtener(self.id_actual)
        if fila is None:
            return
        for clave in self.campos:
            entrada = self.campos[clave]
            entrada.delete(0, "end")
            entrada.insert(0, fila[clave] or "")
        if self.tabla.exists(str(self.id_actual)):
            self.tabla.selection_set(str(self.id_actual))
            self.tabla.see(str(self.id_actual))
        self._estado(f"Editando registro #{self.id_actual}")

    def _al_seleccionar(self, _evento=None):
        sel = self.tabla.selection()
        if not sel:
            return
        self.id_actual = int(sel[0])
        valores = self.tabla.item(sel[0], "values")
        for clave, valor in zip(
            ("ruc", "razon_social", "nombre_comun", "direccion", "carpeta_sunat", "link_servidor"),
            valores[1:],
        ):
            self.campos[clave].delete(0, "end")
            self.campos[clave].insert(0, valor)
        self._estado(f"Editando registro #{self.id_actual}")

    # ---------- acciones ----------
    def guardar(self):
        datos = self._datos_formulario()
        if not datos["ruc"]:
            messagebox.showwarning("Datos incompletos", "El RUC es obligatorio.")
            self.campos["ruc"].focus_set()
            return
        if not datos["razon_social"]:
            messagebox.showwarning("Datos incompletos", "La razón social es obligatoria.")
            self.campos["razon_social"].focus_set()
            return

        if self.id_actual is None:
            nuevo = self.store.agregar(datos)
            self.id_actual = nuevo
            self.recargar()
            self.tabla.selection_set(str(nuevo))
            self._estado(f"Registro #{nuevo} guardado.", OK)
        else:
            self.store.actualizar(self.id_actual, datos)
            self.recargar()
            self._estado(f"Registro #{self.id_actual} actualizado.", OK)

    def eliminar(self):
        if self.id_actual is None:
            messagebox.showinfo("Sin selección", "Seleccioná un registro de la lista.")
            return
        if not messagebox.askyesno("Confirmar", f"¿Eliminar el registro #{self.id_actual}?"):
            return
        self.store.eliminar(self.id_actual)
        self.limpiar()
        self._estado("Registro eliminado.", DANGER_HI)

    def guardar_claves(self):
        valores = {c: e.get().strip() for c, e in self.entradas_env.items()}
        if not all(valores.values()):
            messagebox.showwarning("Claves incompletas", "Llave PHP y Token DNI son obligatorios.")
            return
        try:
            for clave, valor in valores.items():
                set_env_value(clave, valor)
        except OSError as e:
            messagebox.showerror("Error", f"No se pudieron guardar las claves en .env:\n{e}")
            return

        # El PATCH va al servidor del contribuyente cargado en el formulario.
        base = url_base(self.campos["link_servidor"].get())
        if not base:
            messagebox.showwarning(
                "Sin Link servidor",
                "Claves guardadas en .env, pero no hay Link servidor cargado en el "
                "formulario para sincronizarlas con el PHP.",
            )
            return

        try:
            status, cuerpo = patch_json(
                f"{base}/php/actualizar_env.php",
                {"llave": valores["llave_php"], "token": valores["token_dni"]},
            )
        except Exception as e:
            messagebox.showerror(
                "Error de conexión",
                f"Claves guardadas en .env, pero no se pudo contactar {base}:\n{e}",
            )
            return

        mensaje = (cuerpo or {}).get("mensaje") or f"El servidor respondió {status}."
        if status == 200 and (cuerpo or {}).get("ok", True):
            self._estado(f"Claves guardadas y sincronizadas: {mensaje}", OK)
        else:
            messagebox.showerror("El servidor rechazó las claves", mensaje)
            self._estado(f"Claves guardadas en .env, pero el servidor respondió {status}.", DANGER_HI)

    def limpiar(self, _evento=None):
        for entrada in self.campos.values():
            entrada.delete(0, "end")
        self.id_actual = None
        for item in self.tabla.selection():
            self.tabla.selection_remove(item)
        self.campos["ruc"].focus_set()
        self._estado("Formulario listo para un registro nuevo.")

    def elegir_carpeta(self):
        inicial = self.campos["carpeta_sunat"].get().strip() or str(Path.home())
        ruta = filedialog.askdirectory(title="Seleccionar carpeta SUNAT", initialdir=inicial)
        if ruta:
            entrada = self.campos["carpeta_sunat"]
            entrada.delete(0, "end")
            entrada.insert(0, os.path.normpath(ruta))

    def abrir_carpeta(self):
        ruta = self.campos["carpeta_sunat"].get().strip()
        if not ruta or not os.path.isdir(ruta):
            return
        if os.name == "nt":
            os.startfile(ruta)
        else:
            subprocess.Popen(["xdg-open", ruta])


class VentanaConfig(VentanaBase):
    """Ventana de configuración sola (modo independiente)."""

    def __init__(self):
        super().__init__(
            titulo="Ventana SUNAT — Configuración",
            ancho=1300,
            alto=720,
            min_ancho=1040,
            min_alto=600,
        )
        self.store = Store(DB_PATH)
        self.vista = VistaConfig(self.cuerpo, self.store)
        self.vista.pack(fill="both", expand=True)

    def cerrar(self):
        self.store.cerrar()
        super().cerrar()


if __name__ == "__main__":
    VentanaConfig().mainloop()
