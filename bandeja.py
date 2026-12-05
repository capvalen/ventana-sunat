# -*- coding: utf-8 -*-
"""Apertura de carpetas y de la bandeja del facturador en el navegador."""

import os
import urllib.request

import servidor

RUTA_DATOS = servidor.RUTA_DATA
URL_BANDEJA = f"http://localhost:{servidor.PUERTO_SERVIDOR}/"
_URL_ACTUALIZAR = f"http://localhost:{servidor.PUERTO_SERVIDOR}/api/ActualizarPantalla.htm"
_URL_ELIMINAR = f"http://localhost:{servidor.PUERTO_SERVIDOR}/api/EliminarBandeja.htm"


def _abrir(ruta: str) -> bool:
    """Abre una ruta con el programa predeterminado de Windows."""
    try:
        os.startfile(ruta)
        return True
    except OSError:
        return False


def abrir_carpeta_datos(carpeta_sunat: str):
    """Abre el explorador en [carpeta SUNAT]\\sunat_archivos\\sfs\\DATA."""
    base = (carpeta_sunat or "").strip()
    if not base:
        return False, "La carpeta SUNAT no está configurada."

    ruta = os.path.join(base, *RUTA_DATOS)
    if not os.path.isdir(ruta):
        return False, f"No existe la carpeta {ruta}"
    if not _abrir(ruta):
        return False, f"No se pudo abrir {ruta}"
    return True, f"Abriendo {ruta}"


def _post(url: str, timeout: int) -> bool:
    """POST vacío al endpoint del facturador: True si responde 2xx."""
    try:
        pedido = urllib.request.Request(
            url, data=b"", method="POST", headers=servidor.CABECERAS_NAVEGADOR
        )
        with urllib.request.urlopen(pedido, timeout=timeout) as respuesta:
            return 200 <= respuesta.status < 300
    except Exception:
        return False


def consultar_pantalla(timeout: int = 4) -> bool:
    """POST a /api/ActualizarPantalla.htm: True si el facturador ya responde.

    Es la prueba más fiable de que el servidor está operativo: el puerto puede
    estar abierto mientras Java todavía está inicializando.
    """
    return _post(_URL_ACTUALIZAR, timeout)


def eliminar_bandeja(timeout: int = servidor.TIEMPO_LIMITE) -> bool:
    """POST a /api/EliminarBandeja.htm: True si el facturador lo aceptó."""
    return _post(_URL_ELIMINAR, timeout)


def preparar_bandeja(timeout: int = servidor.TIEMPO_LIMITE):
    """Al quedar operativo: elimina la bandeja y luego vuelve a actualizarla.

    Se ejecuta en serie: primero `EliminarBandeja` y recién cuando termina
    (con cualquier resultado) el `ActualizarPantalla`. Devuelve (ok, mensaje).
    """
    elimino = eliminar_bandeja(timeout)
    actualizo = consultar_pantalla(timeout)
    if not elimino:
        return False, "No se pudo eliminar la bandeja (POST EliminarBandeja)."
    if not actualizo:
        return False, "Bandeja eliminada, pero falló ActualizarPantalla."
    return True, "Bandeja eliminada y pantalla actualizada."


def abrir_bandeja():
    """Vacía la bandeja, la refresca y recién ahí la abre en el navegador.

    Al hacer clic: primero `EliminarBandeja`, luego `ActualizarPantalla` y por
    último el navegador predeterminado.
    """
    ok, mensaje = preparar_bandeja()
    try:
        os.startfile(URL_BANDEJA)
    except OSError as error:
        return False, f"No se pudo abrir el navegador: {error}"
    return ok, mensaje
