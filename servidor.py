# -*- coding: utf-8 -*-
"""Servidor de cada contribuyente: peticiones HTTP y control del facturador.

El servidor se levanta con `java -jar <facturadorApp*.jar> server prod.yaml`
dentro de la carpeta SUNAT y queda en segundo plano, sin ventana de consola.
`detener_servidor` mata todo lo que esté escuchando en el puerto 9000.
"""

import io
import json
import locale
import os
import re
import signal
import subprocess
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

# Cabeceras de un navegador real (Chrome en Windows).
CABECERAS_NAVEGADOR = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "es-PE,es;q=0.9,en;q=0.8",
    "X-Requested-With": "XMLHttpRequest",
    "Connection": "keep-alive",
}

TIEMPO_LIMITE = 10  # segundos
PREFIJO_JAR = "facturadorapp"
NOMBRE_CONFIG = "prod.yaml"
PUERTO_SERVIDOR = 9000  # puerto donde escucha el facturador

# procesos levantados por esta app, por carpeta SUNAT
_procesos = {}


# ---------------- peticiones HTTP ----------------
def url_base(link_servidor: str):
    """Normaliza el link guardado: agrega el esquema si falta y quita la barra final."""
    link = (link_servidor or "").strip()
    if not link:
        return None
    if not link.startswith(("http://", "https://")):
        link = "http://" + link
    return link.rstrip("/")


def pedir_json(url: str, timeout: int = TIEMPO_LIMITE):
    """GET a la url con cabeceras de navegador y devuelve el JSON (o None si falla)."""
    pedido = urllib.request.Request(url, headers=CABECERAS_NAVEGADOR)
    with urllib.request.urlopen(pedido, timeout=timeout) as respuesta:
        texto = respuesta.read().decode("utf-8", "replace")
    return json.loads(texto)


def post_json(url: str, carga: dict = None, timeout: int = TIEMPO_LIMITE):
    """POST al facturador y devuelve (status, json). El json es {} si no hay cuerpo."""
    datos = json.dumps(carga).encode("utf-8") if carga is not None else b""
    texto_json = json.dumps(carga) if carga is not None else "(sin cuerpo)"
    # depuración: URL, JSON enviado, cabeceras y respuesta
    print(f"[POST] url={url}", flush=True)
    print(f"[POST] json={texto_json}", flush=True)
    cabeceras = dict(CABECERAS_NAVEGADOR)
    cabeceras["Content-Type"] = "application/json"
    pedido = urllib.request.Request(url, data=datos, method="POST", headers=cabeceras)
    print(f"[POST] headers={cabeceras}", flush=True)
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as respuesta:
            texto = respuesta.read().decode("utf-8", "replace")
            status = respuesta.status
    except Exception as error:
        print(f"[POST] respuesta=ERROR {error!r}", flush=True)
        raise
    print(f"[POST] status={status} respuesta={texto}", flush=True)
    try:
        cuerpo = json.loads(texto) if texto.strip() else {}
    except ValueError:
        cuerpo = {}
    return status, cuerpo


def patch_json(url: str, carga: dict = None, timeout: int = TIEMPO_LIMITE):
    """PATCH a la url y devuelve (status, json). El json es {} si no hay cuerpo.

    Para códigos de error (400/403/500...) urllib lanza HTTPError, pero la
    respuesta se puede leer igual: se devuelve (status, cuerpo) en vez de raise.
    """
    datos = json.dumps(carga).encode("utf-8") if carga is not None else b""
    print(f"[PATCH] url={url}", flush=True)
    print(f"[PATCH] json={json.dumps(carga) if carga is not None else '(sin cuerpo)'}", flush=True)
    cabeceras = dict(CABECERAS_NAVEGADOR)
    cabeceras["Content-Type"] = "application/json"
    pedido = urllib.request.Request(url, data=datos, method="PATCH", headers=cabeceras)
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as respuesta:
            status = respuesta.status
            texto = respuesta.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        status = error.code
        texto = error.read().decode("utf-8", "replace")
    print(f"[PATCH] status={status} respuesta={texto!r}", flush=True)
    try:
        cuerpo = json.loads(texto) if texto.strip() else {}
    except ValueError:
        cuerpo = {}
    return status, cuerpo


def listar_comprobantes_pendientes(link_servidor: str, timeout: int = TIEMPO_LIMITE):
    """Consulta /php/listarComprobantesPendientes.php del servidor del contribuyente."""
    base = url_base(link_servidor)
    if not base:
        return None
    try:
        return pedir_json(f"{base}/php/listarComprobantesPendientes.php", timeout)
    except Exception:
        return None


# ---------------- descarga de comprobantes desde SUNAT ----------------
def pedir(url: str, timeout: int = TIEMPO_LIMITE):
    """GET a la url y devuelve (status, cuerpo en texto)."""
    print(f"[GET] url={url}", flush=True)
    pedido = urllib.request.Request(url, headers=CABECERAS_NAVEGADOR)
    with urllib.request.urlopen(pedido, timeout=timeout) as respuesta:
        texto = respuesta.read().decode("utf-8", "replace")
        status = respuesta.status
    print(f"[GET] status={status} respuesta={texto[:400]}", flush=True)
    return status, texto


def descargar_zip_comprobantes(link_servidor: str, carpeta_sunat: str):
    """Baja los comprobantes pendientes de SUNAT y los descomprime en DATA.

    Pasos, cada uno solo si el anterior respondió 200:
      1. GET  /php/limpiarServidorSunat.php
      2. GET  /php/listarComprobantesRestantesSUNAT.php  (ids de comprobante)
      3. POST /php/crearArchivosFacturacion.php  {"comprobantes": [ids]}
      4. GET  <base>/comprobantes/datosSunat_<nombre>.zip y descomprimir en
         [carpeta SUNAT]/sunat_archivos/sfs/DATA

    Devuelve (ok, mensaje).
    """
    base = url_base(link_servidor)
    if not base:
        return False, "El contribuyente no tiene link de servidor."

    destino = (carpeta_sunat or "").strip()
    if not destino or not os.path.isdir(destino):
        return False, "La carpeta SUNAT no existe o no está configurada."
    datos = os.path.join(destino, *RUTA_DATA)
    if not os.path.isdir(datos):
        return False, f"No existe la carpeta {datos}"

    try:
        status, _texto = pedir(f"{base}/php/limpiarServidorSunat.php")
        if status != 200:
            return False, f"limpiarServidorSunat respondió {status}"

        status, texto = pedir(f"{base}/php/listarComprobantesRestantesSUNAT.php")
        if status != 200:
            return False, f"listarComprobantesRestantesSUNAT respondió {status}"

        try:
            restantes = json.loads(texto) or []
        except ValueError:
            return False, "listarComprobantesRestantesSUNAT no devolvió JSON."
        ids = [
            str(elemento.get("idComprobante"))
            for elemento in restantes
            if isinstance(elemento, dict) and elemento.get("idComprobante") is not None
        ]
        if not ids:
            return False, "No hay comprobantes restantes para descargar."
        print(f"[descarga] idComprobante={ids}", flush=True)

        status, cuerpo = post_json(
            f"{base}/php/crearArchivosFacturacion.php", {"comprobantes": ids}
        )
        if status != 200:
            return False, f"crearArchivosFacturacion respondió {status}"

        nombre = None
        if isinstance(cuerpo, list) and cuerpo:
            nombre = str(cuerpo[-1]).strip()
        if not nombre:
            return False, "crearArchivosFacturacion no devolvió el nombre del zip."

        url_zip = f"{base}/comprobantes/datosSunat_{nombre}.zip"
        print(f"[descarga] zip={url_zip}", flush=True)
        pedido = urllib.request.Request(url_zip, headers=CABECERAS_NAVEGADOR)
        with urllib.request.urlopen(pedido, timeout=TIEMPO_LIMITE) as respuesta:
            if respuesta.status != 200:
                return False, f"La descarga del zip respondió {respuesta.status}"
            contenido = respuesta.read()

        archivos = _descomprimir_en(contenido, datos)
    except Exception as error:
        return False, f"No se pudo descargar: {error}"

    return True, f"{len(archivos)} archivo(s) extraído(s) en {datos}"


def _descomprimir_en(contenido: bytes, destino: str):
    """Extrae el zip en `destino` (los archivos vienen siempre en el primer nivel)."""
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        z.extractall(destino)
        return z.namelist()


# ---------------- cierre del envío: BD del servidor y backup ----------------
EXTENSIONES_BACKUP = (".cab", ".det", ".ley", ".tri")
CARPETA_BACKUP = "enviados_backup"


def actualizar_registros_db(link_servidor: str, comprobantes, completo=True):
    """POST /php/actualizarRegistrosDB.php con las series enviadas.

    `comprobantes` es la lista de series en formato comprobante, por ejemplo
    ["BE01-00000563", "BE01-00000564"]. `completo` es un booleano: indica si el
    lote se envió entero. Devuelve (ok, mensaje).
    """
    base = url_base(link_servidor)
    if not base:
        return False, "El contribuyente no tiene link de servidor."
    if not comprobantes:
        return False, "No hay comprobantes aceptados para registrar."

    carga = {"completo": bool(completo), "comprobantes": comprobantes}
    try:
        status, cuerpo = post_json(f"{base}/php/actualizarRegistrosDB.php", carga)
    except Exception as error:
        return False, f"No se pudo actualizar los registros: {error}"

    datos = cuerpo if isinstance(cuerpo, dict) else {}
    mensaje = (datos.get("mensaje") or "").strip()
    validacion = (datos.get("validacion") or "").strip().upper()
    if validacion:
        if validacion != "EXITO":
            return False, mensaje or f"validación {validacion}"
    elif not 200 <= status < 300:
        return False, mensaje or f"HTTP {status}"
    return True, mensaje or f"{len(comprobantes)} registro(s) actualizado(s)."


def _serie_de_archivo(nombre: str):
    """«10425580481-03-BE01-00000563.CAB» -> «BE01-00000563».

    El nombre es <ruc>-<tip_docu>-<serie>.<ext>; se devuelve la serie (lo que
    va después del segundo guion) o None si el nombre no tiene esa forma.
    """
    base = nombre
    for extension in EXTENSIONES_BACKUP:
        if base.lower().endswith(extension):
            base = base[: -len(extension)]
            break
    partes = base.split("-", 2)
    return partes[2] if len(partes) == 3 else None


def archivos_por_serie(carpeta_sunat: str, series):
    """Empareja cada serie enviada con sus archivos .cab/.det/.ley/.tri en DATA.

    Devuelve (archivos, faltantes): `archivos` es la lista de rutas a mover y
    `faltantes` las series de las que no se encontró ningún archivo.
    """
    base = (carpeta_sunat or "").strip()
    datos = os.path.join(base, *RUTA_DATA)
    if not base or not os.path.isdir(datos):
        return [], list(series)

    por_serie = {s: [] for s in series}
    for nombre in os.listdir(datos):
        ruta = os.path.join(datos, nombre)
        if not os.path.isfile(ruta):
            continue
        if not nombre.lower().endswith(EXTENSIONES_BACKUP):
            continue
        rutas = por_serie.get(_serie_de_archivo(nombre))
        if rutas is not None:
            rutas.append(ruta)

    archivos = [ruta for rutas in por_serie.values() for ruta in rutas]
    faltantes = [s for s, rutas in por_serie.items() if not rutas]
    return archivos, faltantes


def mover_a_backup(carpeta_sunat: str, series):
    """Mueve los archivos de esas series a DATA/enviados_backup (creándola).

    Devuelve (movidos, faltantes): cantidad de archivos movidos y las series de
    las que no se encontró ningún archivo.
    """
    archivos, faltantes = archivos_por_serie(carpeta_sunat, series)
    if not archivos:
        return 0, faltantes

    destino = os.path.join((carpeta_sunat or "").strip(), *RUTA_DATA, CARPETA_BACKUP)
    os.makedirs(destino, exist_ok=True)

    movidos = 0
    for ruta in archivos:
        try:
            os.replace(ruta, os.path.join(destino, os.path.basename(ruta)))
            movidos += 1
        except OSError as error:
            print(f"[backup] no se pudo mover {ruta}: {error!r}", flush=True)
    print(f"[backup] {movidos} archivo(s) movidos a {destino}", flush=True)
    return movidos, faltantes


# ---------------- facturador (java) ----------------
def buscar_jar(carpeta_sunat: str):
    """Devuelve el «facturadorApp…jar» de la carpeta SUNAT (o None si no hay).

    La versión puede cambiar (facturadorApp-2.5.jar, facturadorApp-3.1.jar, …),
    así que se buscan todos los que empiecen con "facturadorApp" y terminan en
    ".jar" y se elige el de número de versión más alto.
    """
    carpeta = (carpeta_sunat or "").strip()
    if not carpeta or not os.path.isdir(carpeta):
        return None

    candidatos = []
    for entrada in os.listdir(carpeta):
        minuscula = entrada.lower()
        if not (minuscula.startswith(PREFIJO_JAR) and minuscula.endswith(".jar")):
            continue
        numeros = re.findall(r"\d+", entrada)
        version = tuple(int(n) for n in numeros) if numeros else (0,)
        candidatos.append((version, entrada))
    if not candidatos:
        return None
    return Path(carpeta) / max(candidatos)[1]


def version_jar(jar):
    """Número de versión del jar: «facturadorApp-2.5.jar» -> «2.5»."""
    if jar is None:
        return None
    numeros = re.findall(r"\d+", Path(jar).name)
    return ".".join(numeros) if numeros else None


# ---------------- comprobantes (.cab) ----------------
RUTA_DATA = ("sunat_archivos", "sfs", "DATA")
_BOCETOS = {"01": "Factura", "03": "Boleta"}


def documento(tip_docu: str) -> str:
    """«01» -> «Factura», «03» -> «Boleta»."""
    return _BOCETOS.get(tip_docu, tip_docu)


def leer_cabs(carpeta_sunat: str):
    """Comprobantes .cab de [carpeta SUNAT]/sunat_archivos/sfs/DATA.

    El nombre es «<ruc>-<tip_docu>-<num_docu>.cab», por ejemplo
    «20601862329-03-BE01-00001802.CAB». Devuelve una lista de dicts ordenada
    por tipo de documento (primero las facturas 01, luego las boletas 03) y
    dentro de cada tipo por número de comprobante.
    """
    base = (carpeta_sunat or "").strip()
    if not base or not os.path.isdir(base):
        return []
    ruta = os.path.join(base, *RUTA_DATA)
    if not os.path.isdir(ruta):
        return []

    encontrados = []
    for raiz, dirs, archivos in os.walk(ruta):
        # los ya enviados quedaron en enviados_backup: no se vuelven a listar
        dirs[:] = [d for d in dirs if d != CARPETA_BACKUP]
        for nombre in archivos:
            if not nombre.lower().endswith(".cab"):
                continue
            partes = nombre.split("-")
            if len(partes) < 3:
                continue
            ruc, tip_docu = partes[0], partes[1]
            resto = "-".join(partes[2:])
            num_docu = resto[: -len(".cab")] if resto.lower().endswith(".cab") else resto
            encontrados.append(
                {
                    "ruc": ruc,
                    "tip_docu": tip_docu,
                    "num_docu": num_docu,
                    "documento": documento(tip_docu),
                    "archivo": os.path.join(raiz, nombre),
                }
            )
    encontrados.sort(key=lambda c: (c["tip_docu"] != "01", c["tip_docu"], c["num_docu"]))
    return encontrados


def _evaluar(status, cuerpo, prefijo):
    """(valido, mensaje) de una respuesta del facturador.

    Manda «validacion» si viene (EXITO es lo único válido); si no viene, se
    acepta un 2xx. El mensaje se devuelve tal cual, sin recortar ni interpretar.
    """
    validacion = (cuerpo.get("validacion") or "").strip().upper()
    mensaje = (cuerpo.get("mensaje") or "").strip()
    if validacion:
        if validacion != "EXITO":
            return False, mensaje or f"{prefijo}validación {validacion}"
    elif not 200 <= status < 300:
        return False, mensaje or f"{prefijo}HTTP {status}"
    return True, mensaje


def enviar_comprobante(ruc: str, tip_docu: str, num_docu: str):
    """Genera el comprobante y, solo si no hubo mensaje, envía su XML.

    Devuelve (estado, mensaje):
      "ok"    -> enviarXML aceptado; el comprobante se guarda en la BD
      "aviso" -> GenerarComprobante devolvió un mensaje: se muestra en la
                 situación y NO se llama a enviarXML
      "error" -> no se pudo completar; el mensaje explica el motivo
    """
    base = f"http://localhost:{PUERTO_SERVIDOR}/api"
    carga = {"num_ruc": ruc, "tip_docu": tip_docu, "num_docu": num_docu}

    try:
        status, cuerpo = post_json(f"{base}/GenerarComprobante.htm", carga)
    except Exception as error:
        return "error", f"No se pudo generar el comprobante: {error}"

    valido, mensaje = _evaluar(status, cuerpo, "GenerarComprobante: ")
    if not valido:
        return "error", mensaje
    # con mensaje propio, ese texto es el resultado: no se sigue con enviarXML
    if mensaje:
        return "aviso", mensaje

    # mismo cuerpo que GenerarComprobante
    try:
        status, cuerpo = post_json(f"{base}/enviarXML.htm", carga)
    except Exception as error:
        return "error", f"No se pudo enviar el XML: {error}"

    valido, mensaje_xml = _evaluar(status, cuerpo, "enviarXML: ")
    if not valido:
        return "error", mensaje_xml

    return "ok", mensaje_xml or "Enviado y Aceptado por SUNAT"


def _clave(carpeta_sunat: str) -> str:
    return os.path.normcase(os.path.abspath((carpeta_sunat or "").strip()))


def _flags_segundo_plano() -> int:
    if os.name != "nt":
        return 0
    # sin consola visible y en su propio grupo de procesos
    return subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP


def servidor_activo(carpeta_sunat: str) -> bool:
    """True si el facturador escucha en el puerto 9000."""
    return puerto_ocupado(PUERTO_SERVIDOR)


def activar_servidor(carpeta_sunat: str):
    """Levanta el facturador en segundo plano y devuelve (ok, mensaje)."""
    carpeta = (carpeta_sunat or "").strip()
    if not carpeta or not os.path.isdir(carpeta):
        return False, "La carpeta SUNAT no existe o no está configurada."

    jar = buscar_jar(carpeta)
    if jar is None:
        return False, f"No se encontró un «{PREFIJO_JAR}*.jar» en la carpeta SUNAT."

    if servidor_activo(carpeta):
        return False, f"El servidor ya está en ejecución ({jar.name})."

    comando = ["java", "-jar", jar.name, "server", NOMBRE_CONFIG]
    try:
        proceso = subprocess.Popen(
            comando, cwd=carpeta, creationflags=_flags_segundo_plano()
        )
    except OSError as error:
        return False, f"No se pudo ejecutar java: {error}"

    proceso.nombre_jar = jar.name
    _procesos[_clave(carpeta)] = proceso
    return True, "Solicitando conexión con SUNAT."


def pids_en_puerto(puerto: int = PUERTO_SERVIDOR):
    """PIDs de todos los procesos que están escuchando en el puerto (Windows)."""
    if os.name != "nt":
        return []
    try:
        salida = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            capture_output=True,
        ).stdout
    except OSError:
        return []

    # netstat escribe en la página de códigos OEM de Windows, no en UTF-8
    texto = salida.decode(locale.getpreferredencoding(), "replace")

    pids = []
    for linea in texto.splitlines():
        partes = linea.split()
        if len(partes) < 5 or "LISTEN" not in partes[3].upper():
            continue
        # columnas: Proto  Local  Remoto  Estado  PID
        local, pid = partes[1], partes[4]
        if not local.endswith(f":{puerto}") or not pid.isdigit():
            continue
        if int(pid) not in pids:
            pids.append(int(pid))
    return pids


def puerto_ocupado(puerto: int = PUERTO_SERVIDOR) -> bool:
    """True si alguien está escuchando en el puerto."""
    return bool(pids_en_puerto(puerto))


def detener_servidor(carpeta_sunat: str = ""):
    """Mata todo lo que esté escuchando en el puerto 9000 (ok, mensaje).

    No depende de qué proceso haya levantado la app: busca los PIDs reales con
    `netstat` y los mata junto con sus hijos, aunque se hayan arrancado a mano.
    """
    matados = set()

    proceso = _procesos.pop(_clave(carpeta_sunat), None)
    if proceso is not None and proceso.poll() is None:
        if _terminar(proceso):
            matados.add(proceso.pid)

    for pid in pids_en_puerto(PUERTO_SERVIDOR):
        if _matar_pid(pid):
            matados.add(pid)

    if not matados:
        return False, "El servidor no está en ejecución (puerto 9000 libre)."
    lista = ", ".join(str(pid) for pid in sorted(matados))
    return True, f"Servidor detenido (PID {lista})."


def _matar_pid(pid: int) -> bool:
    """Mata un PID y sus hijos con taskkill (Windows) o terminate (otros)."""
    if os.name == "nt":
        resultado = subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            creationflags=subprocess.CREATE_NO_WINDOW,
            capture_output=True,
        )
        return resultado.returncode == 0
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False


def _terminar(proceso) -> bool:
    """Mata el proceso (en Windows también sus hijos) sin dejar nada colgado."""
    if os.name == "nt":
        resultado = subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proceso.pid)],
            creationflags=subprocess.CREATE_NO_WINDOW,
            capture_output=True,
        )
        vivo = resultado.returncode == 0
    else:
        proceso.terminate()
        vivo = True
    try:
        proceso.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proceso.kill()
    return vivo
