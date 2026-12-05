# -*- coding: utf-8 -*-
"""Piezas compartidas por las ventanas: paleta oscura, marco propio e íconos Tabler.

La ventana no usa el marco clásico de Windows: dibuja su propio borde de 1 px,
su barra de título con los botones minimizar / maximizar / cerrar y esquinas
redondeadas de 9 px.
"""

import ctypes
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

APP_DIR = Path(__file__).resolve().parent

# ---------------- paleta (tema oscuro) ----------------
BG = "#1b1b1f"
PANEL = "#232329"
PANEL_2 = "#2b2b33"
FIELD = "#1f1f25"
FG = "#e6e6ea"
FG_DIM = "#9a9aa5"
ACCENT = "#4c8dff"
ACCENT_HI = "#6ba1ff"
DANGER = "#e05561"
DANGER_HI = "#f0717c"
OK = "#7ddc9a"
BORDER = "#3a3a44"
SEL = "#2f4f7f"
HOVER = "#3a3a45"

ALTO_BARRA = 40  # alto de la barra de título propia
BORDE = 1  # grosor del borde visible de la ventana
RADIO_ESQUINA = 9  # radio de las esquinas redondeadas
GROSOR_AGARRE = 5  # zona invisible en los bordes para redimensionar

# ---------------- íconos (Tabler Icons) ----------------
FUENTE_ICONOS = "tabler-icons"
ARCHIVO_ICONOS = APP_DIR / "assets" / "tabler-icons.ttf"
ARCHIVO_ICONO = APP_DIR / "assets" / "robot2.ico"  # ícono de la app
GLIFOS = {
    "settings": "\ueb20",
    "arrow-left": "\uea19",
    "x": "\ueb55",
    "minus": "\ueaf2",
    "square": "\ueb2c",
    "restaurar": "\uea7a",
    "buscar": "\ueb1c",
    "papelera": "\ueb41",
    "guardar": "\ueb62",
    "carpeta": "\ueaad",
    "usuario": "\ueb4d",
    "nuevo": "\ueb0b",
    "actualizar": "\ueb13",
    "flecha": "\uea61",
    "editar": "\ueb04",
    "listo": "\uea5e",
    "rotar": "\ueb16",
    "recargar": "\uf3ae",
    "datos": "\uea88",
    "descarga": "\uea96",
    "bandeja": "\ueac4",
    "enlace": "\ueade",
    "pc": "\uea89",
    "spinner_0": "\ueca3",
    "spinner_1": "\ueca2",
    "spinner_2": "\uf226",
    "spinner_3": "\uf513",
}
# si la fuente no está disponible se usan estos reemplazos
GLIFOS_ALT = {
    "settings": "\u2699",
    "arrow-left": "\u2190",
    "x": "\u2715",
    "minus": "\u2014",
    "square": "\u25a1",
    "restaurar": "\u2750",
    "buscar": "\u2315",
    "papelera": "\u232b",
    "guardar": "\u2338",
    "carpeta": "\U0001f4c1",
    "usuario": "\u25cf",
    "nuevo": "+",
    "actualizar": "\u21bb",
    "flecha": "\u203a",
    "editar": "\u270e",
    "listo": "\u2713",
    "rotar": "\u21bb",
    "recargar": "\u21bb",
    "datos": "\U0001f5c4",
    "descarga": "\u2b07",
    "bandeja": "\U0001f4e5",
    "enlace": "\u2197",
    "pc": "\U0001f5a5",
    "spinner_0": "\u25dc",
    "spinner_1": "\u25dd",
    "spinner_2": "\u25de",
    "spinner_3": "\u25df",
}

IS_WINDOWS = sys.platform == "win32"
HAY_ICONOS = False
if IS_WINDOWS and ARCHIVO_ICONOS.exists():
    try:
        ctypes.windll.gdi32.AddFontResourceExW(str(ARCHIVO_ICONOS), 0x10, 0)
        HAY_ICONOS = True
    except Exception:
        HAY_ICONOS = False


def glifo(nombre: str) -> str:
    """Carácter de la fuente de íconos (o su reemplazo si la fuente falta)."""
    return GLIFOS[nombre] if HAY_ICONOS else GLIFOS_ALT[nombre]


def fuente_iconos(tam: int = 14):
    familia = FUENTE_ICONOS if HAY_ICONOS else "Segoe UI Symbol"
    return (familia, tam)


def icono(padre, nombre, tam=14, color=FG_DIM, fondo=BG, **extra):
    """Etiqueta con un glifo de Tabler Icons."""
    return tk.Label(
        padre,
        text=glifo(nombre),
        font=fuente_iconos(tam),
        bg=fondo,
        fg=color,
        bd=0,
        highlightthickness=0,
        **extra,
    )


# colores por variante: (fondo, texto, fondo hover, texto hover)
VARIANTES_BOTON = {
    "normal": (PANEL_2, FG, HOVER, FG),
    "accent": (ACCENT, "#ffffff", ACCENT_HI, "#ffffff"),
    "danger": (PANEL_2, DANGER, "#3a2b2f", DANGER_HI),
}


class BotonIcono(tk.Frame):
    """Botón con ícono Tabler + texto.

    Tk no mezcla dos fuentes en un mismo widget, así que el glifo va en su
    propia etiqueta y el conjunto se comporta como un botón (hover y clic).
    """

    def __init__(self, padre, nombre_icono, texto, comando, variante="normal"):
        fondo, color, fondo_hover, color_hover = VARIANTES_BOTON[variante]
        super().__init__(padre, bg=fondo, cursor="hand2")
        self._comando = comando
        self._fondo, self._fondo_hover = fondo, fondo_hover
        self._color, self._color_hover = color, color_hover

        centro = tk.Frame(self, bg=fondo)
        centro.pack(expand=True, padx=16, pady=8)
        self.lbl_icono = tk.Label(
            centro,
            text=glifo(nombre_icono),
            font=fuente_iconos(15),
            bg=fondo,
            fg=color,
            bd=0,
            highlightthickness=0,
        )
        self.lbl_icono.pack(side="left")
        self.lbl_texto = tk.Label(
            centro,
            text=texto,
            font=("Segoe UI", 10),
            bg=fondo,
            fg=color,
            bd=0,
            highlightthickness=0,
        )
        self.lbl_texto.pack(side="left", padx=(8, 0))

        for widget in (self, centro, self.lbl_icono, self.lbl_texto):
            widget.bind("<Enter>", self._entrar)
            widget.bind("<Leave>", self._salir)
            widget.bind("<Button-1>", self._clic)

    def _pintar(self, fondo, color):
        for widget in (self, self.lbl_icono.master, self.lbl_icono, self.lbl_texto):
            widget.configure(bg=fondo)
        self.lbl_icono.configure(fg=color)
        self.lbl_texto.configure(fg=color)

    def _entrar(self, _evento=None):
        self._pintar(self._fondo_hover, self._color_hover)

    def _salir(self, _evento=None):
        self._pintar(self._fondo, self._color)

    def _clic(self, _evento=None):
        if self._comando:
            self._comando()

    def configurar_texto(self, texto):
        self.lbl_texto.configure(text=texto)


def solo_digitos(texto: str) -> bool:
    """Permite únicamente números (y borrar el campo)."""
    return texto.isdigit() or texto == ""


# ---------------- utilidades de Windows ----------------
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020
SPI_GETWORKAREA = 0x0030

# Identificador propio del proceso (AppUserModelID). Si no se fija, al lanzar
# desde Git Bash / cmd el proceso hereda el AUMID del shell y la barra de
# tareas muestra el ícono de la consola en vez del de la app.
AUMID = "Karl.VentanaSunat.App"

if IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32
    _shell32 = ctypes.windll.shell32

    # se fija una sola vez, al importar el módulo (antes de crear la ventana)
    _shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
    _shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
    _shell32.SetCurrentProcessExplicitAppUserModelID(AUMID)
    _get_long = getattr(_user32, "GetWindowLongPtrW", _user32.GetWindowLongW)
    _set_long = getattr(_user32, "SetWindowLongPtrW", _user32.SetWindowLongW)

    _user32.GetParent.argtypes = [ctypes.c_void_p]
    _user32.GetParent.restype = ctypes.c_void_p
    _user32.SystemParametersInfoW.argtypes = [
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.c_uint,
    ]
    _get_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _get_long.restype = ctypes.c_ssize_t
    _set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    _set_long.restype = ctypes.c_ssize_t
    _gdi32.CreateRectRgn.argtypes = [ctypes.c_int] * 4
    _gdi32.CreateRectRgn.restype = ctypes.c_void_p
    _gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
    _gdi32.CreateRoundRectRgn.restype = ctypes.c_void_p
    _user32.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL]
    _user32.SetWindowRgn.restype = ctypes.c_int
    _user32.SetWindowPos.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]


def hwnd(ventana) -> int:
    """Handle real de la ventana (el marco que Tk pone por encima del widget)."""
    if not IS_WINDOWS:
        return 0
    return _user32.GetParent(ventana.winfo_id()) or ventana.winfo_id()


def area_trabajo(ventana):
    """Rectángulo de pantalla libre de la barra de tareas."""
    if IS_WINDOWS:
        rect = wintypes.RECT()
        _user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, ventana.winfo_screenwidth(), ventana.winfo_screenheight()


# ---------------- estilos ttk ----------------
def crear_estilos():
    st = ttk.Style()
    st.theme_use("clam")

    st.configure(".", background=BG, foreground=FG, font=("Segoe UI", 10))
    st.configure("TFrame", background=BG)
    st.configure("Panel.TFrame", background=PANEL)
    st.configure("Tarjeta.TFrame", background=PANEL)

    st.configure("TLabel", background=BG, foreground=FG)
    st.configure("Panel.TLabel", background=PANEL, foreground=FG)
    st.configure("Field.TLabel", background=PANEL, foreground=FG_DIM, font=("Segoe UI", 9))
    st.configure("Estado.TLabel", background=BG, foreground=FG_DIM, font=("Segoe UI", 9))
    st.configure("Titulo.TLabel", background=BG, foreground=FG, font=("Segoe UI Semibold", 15))

    st.configure(
        "TEntry",
        fieldbackground=FIELD,
        background=FIELD,
        foreground=FG,
        insertcolor=FG,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        selectbackground=SEL,
        selectforeground=FG,
        padding=6,
    )
    st.map(
        "TEntry",
        bordercolor=[("focus", ACCENT)],
        lightcolor=[("focus", ACCENT)],
        darkcolor=[("focus", ACCENT)],
    )

    st.configure(
        "TButton",
        background=PANEL_2,
        foreground=FG,
        bordercolor=BORDER,
        focuscolor=PANEL_2,
        padding=(12, 7),
        relief="flat",
    )
    st.map(
        "TButton",
        background=[("active", HOVER), ("disabled", PANEL)],
        foreground=[("disabled", FG_DIM)],
    )

    st.configure("Accent.TButton", background=ACCENT, foreground="#ffffff")
    st.map(
        "Accent.TButton",
        background=[("active", ACCENT_HI), ("disabled", PANEL_2)],
        foreground=[("disabled", FG_DIM)],
    )

    st.configure("Danger.TButton", background=PANEL_2, foreground=DANGER)
    st.map(
        "Danger.TButton",
        background=[("active", "#3a2b2f")],
        foreground=[("active", DANGER_HI)],
    )

    st.configure(
        "Treeview",
        background=PANEL,
        fieldbackground=PANEL,
        foreground=FG,
        bordercolor=BORDER,
        rowheight=28,
        borderwidth=0,
    )
    st.map(
        "Treeview",
        background=[("selected", SEL)],
        foreground=[("selected", "#ffffff")],
    )
    st.configure(
        "Treeview.Heading",
        background=PANEL_2,
        foreground=FG_DIM,
        relief="flat",
        padding=(8, 6),
        font=("Segoe UI Semibold", 9),
    )
    st.map(
        "Treeview.Heading",
        background=[("active", "#34343d")],
        foreground=[("active", FG)],
    )
    # barras de scroll: más finas, sin bordes, oscuras (estilo propio de ttk).
    # En el tema "clam" el grosor sale de arrowsize: 12 -> barra de 13 px.
    for orientacion in ("Vertical", "Horizontal"):
        st.configure(
            f"{orientacion}.TScrollbar",
            background=PANEL_2,  # el pulgar
            troughcolor=BG,  # el canal
            bordercolor=BG,
            darkcolor=PANEL_2,
            lightcolor=PANEL_2,
            arrowcolor=FG_DIM,
            relief="flat",
            borderwidth=0,
            arrowsize=12,
        )
        st.map(
            f"{orientacion}.TScrollbar",
            background=[("pressed", ACCENT), ("active", "#45454f")],
            arrowcolor=[("pressed", "#ffffff"), ("active", FG)],
        )


# ---------------- ventana con marco propio ----------------
class VentanaBase(tk.Tk):
    """Ventana sin la barra de Windows: borde propio y botones de control."""

    def __init__(self, titulo="Ventana", ancho=1100, alto=700, min_ancho=900, min_alto=540):
        super().__init__()
        self._maximizado = False
        self._geo_previa = None
        self._redondeo = None
        self._region_actual = None
        self._resize_borde = None
        self._restaurando = False
        self._nudge_barra = True  # empujón único a la barra de tareas al arrancar
        self._off_x = self._off_y = 0

        self.title(titulo)
        self.minsize(min_ancho + 2 * BORDE, min_alto + 2 * BORDE)
        self.configure(bg=BORDER)  # el borde visible de 1 px
        self._centrar(ancho, alto)
        self._poner_icono()

        crear_estilos()
        self.marco = tk.Frame(self, bg=BG)
        self.marco.pack(fill="both", expand=True, padx=BORDE, pady=BORDE)
        self._crear_barra_titulo(titulo)

        self.cuerpo = tk.Frame(self.marco, bg=BG)
        self.cuerpo.pack(fill="both", expand=True)
        self._crear_agarres()

        self.bind("<Configure>", self._programar_redondeo)
        self.bind("<Map>", self._al_mapear)
        self.protocol("WM_DELETE_WINDOW", self.cerrar)

        self.overrideredirect(True)  # sin la barra de título de Windows
        self.after(80, self._aplicar_estilo_ventana)
        self.after(200, self._activar)

    # ---------- barra de título propia ----------
    def _crear_barra_titulo(self, titulo):
        barra = tk.Frame(self.marco, bg=PANEL_2, height=ALTO_BARRA)
        barra.pack(fill="x")
        barra.pack_propagate(False)
        self.barra_titulo = barra

        zona = tk.Frame(barra, bg=PANEL_2)
        zona.pack(side="left", fill="y", padx=(14, 0))
        punto = tk.Label(zona, text="●", bg=PANEL_2, fg=ACCENT, font=("Segoe UI", 10))
        punto.pack(side="left")
        self.lbl_titulo = tk.Label(
            zona, text=titulo, bg=PANEL_2, fg=FG, font=("Segoe UI Semibold", 10)
        )
        self.lbl_titulo.pack(side="left", padx=(8, 0))

        # se empaquetan a la derecha: cerrar, maximizar, minimizar
        self.btn_cerrar = self._boton_barra("x", self.cerrar, DANGER, "#ffffff", DANGER_HI)
        self.btn_max = self._boton_barra("square", self._alternar_maximizar)
        self.btn_min = self._boton_barra("minus", self._minimizar)

        for widget in (barra, zona, punto, self.lbl_titulo):
            widget.bind("<Button-1>", self._iniciar_arrastre)
            widget.bind("<B1-Motion>", self._arrastrar)
            widget.bind("<Double-Button-1>", lambda _e: self._alternar_maximizar())

    def _boton_barra(self, nombre_icono, comando, fondo=PANEL_2, color=FG_DIM, hover=HOVER):
        boton = icono(self.barra_titulo, nombre_icono, tam=14, color=color, fondo=fondo, padx=14)
        boton.pack(side="right", fill="y")
        boton.configure(cursor="hand2")
        boton.bind("<Enter>", lambda _e: boton.configure(bg=hover))
        boton.bind("<Leave>", lambda _e: boton.configure(bg=fondo))
        boton.bind("<Button-1>", lambda _e: comando())
        return boton

    def poner_titulo(self, texto):
        self.lbl_titulo.configure(text=texto)

    def _poner_icono(self):
        """Ícono de la app (barra de tareas y Alt+Tab) desde assets/robot.ico.

        Se reaplica al restaurar porque alternar overrideredirect al minimizar
        vuelve a reescribir los estilos de la ventana.
        """
        if not ARCHIVO_ICONO.exists():
            return
        try:
            self.iconbitmap(str(ARCHIVO_ICONO))
        except tk.TclError:
            pass

    # ---------- mover / redimensionar ----------
    def _iniciar_arrastre(self, evento):
        self._off_x = evento.x_root - self.winfo_x()
        self._off_y = evento.y_root - self.winfo_y()

    def _arrastrar(self, evento):
        if self._maximizado:
            return
        self.geometry(f"+{evento.x_root - self._off_x}+{evento.y_root - self._off_y}")

    def _crear_agarres(self):
        """Zonas invisibles en los bordes para redimensionar la ventana.

        Cada franja se pinta del color del contenido que tapa para que no se
        note: la de arriba va sobre la barra de título (PANEL_2) y las demás
        sobre el fondo del cuerpo (BG). No se usan agarres en las esquinas: se
        verían como cuadrados y romperían el redondeado.
        """
        self._agarres = {}
        for nombre, cursor in (
            ("n", "size_ns"),
            ("s", "size_ns"),
            ("w", "size_we"),
            ("e", "size_we"),
        ):
            color = PANEL_2 if nombre == "n" else BG
            agarre = tk.Frame(self, bg=color, cursor=cursor, bd=0, highlightthickness=0)
            agarre.bind("<Button-1>", lambda _e, b=nombre: self._iniciar_resize(_e, b))
            agarre.bind("<B1-Motion>", self._redimensionar)
            self._agarres[nombre] = agarre

    def _acomodar_agarres(self):
        a, alto = self.winfo_width(), self.winfo_height()
        if a < 10 or alto < 10:
            return
        g = GROSOR_AGARRE
        # la franja de arriba termina antes de los tres botones de control
        ancho_botones = sum(b.winfo_width() for b in (self.btn_min, self.btn_max, self.btn_cerrar))
        y_barra = ALTO_BARRA + BORDE
        alto_resto = max(0, alto - y_barra - g)

        self._agarres["n"].place(
            x=BORDE, y=0, width=max(0, a - 2 * BORDE - ancho_botones), height=g
        )
        self._agarres["s"].place(x=0, y=alto - g, width=a, height=g)
        self._agarres["w"].place(x=0, y=y_barra, width=g, height=alto_resto)
        self._agarres["e"].place(x=a - g, y=y_barra, width=g, height=alto_resto)
        for agarre in self._agarres.values():
            agarre.lift()

    def _iniciar_resize(self, evento, borde):
        self._resize_borde = borde
        self._resize_inicio = (
            evento.x_root,
            evento.y_root,
            self.winfo_width(),
            self.winfo_height(),
            self.winfo_x(),
            self.winfo_y(),
        )

    def _redimensionar(self, evento):
        if not self._resize_borde or self._maximizado:
            return
        x0, y0, w0, h0, vx, vy = self._resize_inicio
        dx, dy = evento.x_root - x0, evento.y_root - y0
        min_w, min_h = self.minsize()
        ancho, alto, x, y = w0, h0, vx, vy

        if "e" in self._resize_borde:
            ancho = max(min_w, w0 + dx)
        if "s" in self._resize_borde:
            alto = max(min_h, h0 + dy)
        if "w" in self._resize_borde:
            ancho = max(min_w, w0 - dx)
            x = vx + (w0 - ancho)
        if "n" in self._resize_borde:
            alto = max(min_h, h0 - dy)
            y = vy + (h0 - alto)

        self.geometry(f"{ancho}x{alto}+{x}+{y}")

    # ---------- controles de ventana ----------
    def _minimizar(self):
        if not IS_WINDOWS:
            self.iconify()
            return
        self._geo_previa = self.geometry()
        self._restaurando = True
        self.overrideredirect(False)  # Windows necesita un marco real para minimizar
        self.iconify()

    def _al_mapear(self, evento=None):
        """Al (re)mapearse la ventana se reafirma el estilo de la barra de tareas.

        Tk reescribe los estilos extendidos al alternar overrideredirect (lo que
        hace minimizar/restaurar): le quita WS_EX_APPWINDOW y la deja como
        TOOLWINDOW, o sea sin botón en la barra de tareas ni en Alt+Tab, y la
        ventana queda "perdida" detrás de todo. Por eso se reaplica el estilo un
        par de veces para ganarle a la reescritura de Tk.
        """
        if evento is not None and evento.widget is not self:
            return  # eventos <Map> de los hijos: se propagan hasta acá, se ignoran
        if self._restaurando:
            self._restaurando = False
            self.overrideredirect(True)
            if self._geo_previa:
                self.geometry(self._geo_previa)
            self.after(80, self._activar)
        self._poner_icono()
        self.after(30, self._aplicar_estilo_ventana)
        self.after(220, self._aplicar_estilo_ventana)

    def _alternar_maximizar(self):
        if self._maximizado:
            if self._geo_previa:
                self.geometry(self._geo_previa)
            self._maximizado = False
            self.btn_max.configure(text=glifo("square"))
        else:
            self._geo_previa = self.geometry()
            izq, arr, der, aba = area_trabajo(self)
            self.geometry(f"{der - izq}x{aba - arr}+{izq}+{arr}")
            self._maximizado = True
            self.btn_max.configure(text=glifo("restaurar"))
        self.after(60, self._recortar_esquinas)

    def _activar(self):
        self.lift()
        self.focus_force()

    def _aplicar_estilo_ventana(self):
        """Botón propio en la barra de tareas + esquinas redondeadas."""
        if not IS_WINDOWS:
            return
        h = hwnd(self)
        if not h:
            return
        ex = _get_long(h, GWL_EXSTYLE)
        ex = (ex & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
        _set_long(h, GWL_EXSTYLE, ex)
        _user32.SetWindowPos(
            h, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED
        )
        if self._nudge_barra:
            # Con overrideredirect la barra de tareas no crea el botón hasta que
            # la ventana se vuelve a mostrar, aunque ya tenga WS_EX_APPWINDOW.
            # Un único ocultar/volver a mostrar al arrancar la «empuja» a
            # registrarlo (si se hiciera en cada <Map> la ventana parpadearía).
            self._nudge_barra = False
            self.withdraw()
            self.after(20, self.deiconify)
        self._region_actual = None  # cambió el frame: hay que rehacer la región
        self._recortar_esquinas()

    def _recortar_esquinas(self):
        self._redondeo = None
        if not IS_WINDOWS:
            return
        h = hwnd(self)
        if not h:
            return
        ancho, alto = self.winfo_width(), self.winfo_height()
        # Si Tk todavía no tiene el tamaño real (1x1), aplicar la región dejaría
        # la ventana de 1 px y se vería vacía. Se espera a un tamaño válido.
        if ancho < 120 or alto < 120:
            return
        # SetWindowRgn dispara un <Configure> en la propia ventana, que vuelve a
        # pedir el recorte: sin este control el ciclo se repite sin fin y la
        # ventana se repinta entera cada pocos milisegundos (se ve como un
        # «refresco» constante). Solo se rehace la región si el tamaño cambió.
        if (ancho, alto) == self._region_actual:
            return
        self._region_actual = (ancho, alto)
        if self._maximizado:
            region = _gdi32.CreateRectRgn(0, 0, ancho + 1, alto + 1)
        else:
            region = _gdi32.CreateRoundRectRgn(
                0, 0, ancho + 1, alto + 1, RADIO_ESQUINA * 2, RADIO_ESQUINA * 2
            )
        _user32.SetWindowRgn(h, region, True)

    def _programar_redondeo(self, evento=None):
        # los <Configure> de los hijos también llegan hasta acá (Tk mete el
        # toplevel en los bindtags): solo interesa el tamaño de la ventana.
        if evento is not None and evento.widget is not self:
            return
        self._acomodar_agarres()
        if self._redondeo:
            self.after_cancel(self._redondeo)
        self._redondeo = self.after(80, self._recortar_esquinas)

    # ---------- helpers ----------
    def _centrar(self, ancho, alto):
        """Abre la ventana centrada y acotada al tamaño de la pantalla."""
        ancho = min(ancho, self.winfo_screenwidth() - 80)
        alto = min(alto, self.winfo_screenheight() - 80)
        x = (self.winfo_screenwidth() - ancho) // 2
        y = max(0, (self.winfo_screenheight() - alto) // 2 - 20)
        self.geometry(f"{ancho}x{alto}+{x}+{y}")

    def cerrar(self):
        self.destroy()
