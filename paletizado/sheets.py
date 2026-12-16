"""
Envía las tarimas al Control de Producción en Google Sheets.

Las tarimas nuevas, las correcciones y las anulaciones se dejan en la tabla
`sheets_pendientes` en la misma transacción que la tarima. Este módulo las va
mandando en orden al Apps Script de la hoja (instalacion/control_produccion_apps_script.gs).
Si no hay internet, se quedan en la tabla y se reintentan cada minuto.
Nunca se pierde un envío ni se detiene la impresión.

La dirección y la clave se guardan en Administración → Control de producción
(tabla `ajustes`). Así se puede probar con una copia de la hoja y después
cambiar a la hoja real sin reinstalar.
"""

import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

import config
import db

# Último resultado, para mostrarlo en Administración
_estado = {"ultimo_ok": None, "ultimo_error": "", "error_en": None, "enviadas": 0}
_hilo = None


# --- Configuración --------------------------------------------------------------

def configuracion():
    try:
        with db.conectar() as con:
            filas = con.execute(
                "SELECT clave, valor FROM ajustes WHERE clave IN ('sheets_url', 'sheets_clave')"
            ).fetchall()
    except Exception:
        filas = []
    datos = {f["clave"]: f["valor"] for f in filas}
    # Lo guardado en Administración manda; si no hay nada, lo de config.py (versiones anteriores)
    url = datos.get("sheets_url") if "sheets_url" in datos else (config.SHEETS_URL or "")
    clave = datos.get("sheets_clave") if "sheets_clave" in datos else config.SHEETS_CLAVE
    return {"url": url or "", "clave": clave or ""}


def guardar_configuracion(url, clave):
    url, clave = (url or "").strip(), (clave or "").strip()
    if url and not url.startswith("https://script.google.com/"):
        raise ValueError("La dirección debe ser la «URL de la aplicación web» del Apps Script "
                         "(empieza con https://script.google.com/)")
    if url and ("/home/projects/" in url or not url.rstrip("/").endswith("/exec")):
        raise ValueError("Esa no es la dirección de la aplicación web. En Apps Script usa «Implementar» → "
                         "«Nueva implementación» → «Aplicación web» y copia la URL que termina en /exec")
    if url and not clave:
        raise ValueError("Falta la clave (la misma que pusiste en CLAVE dentro del script).")
    with db.conectar() as con:
        for nombre, valor in (("sheets_url", url), ("sheets_clave", clave)):
            con.execute(
                """INSERT INTO ajustes (clave, valor) VALUES (%s, %s)
                   ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor""",
                (nombre, valor),
            )
    _estado.update(ultimo_error="", error_en=None)


def activo():
    return bool(configuracion()["url"])


def estado():
    return dict(_estado)


# --- Envío ----------------------------------------------------------------------

def explicar_html(texto):
    """Google contestó con una página web en lugar de datos. Dice por qué, en español."""
    import html as _html
    import re as _re
    minus = texto.lower()
    if "servicelogin" in minus or "accounts.google.com/v3/signin" in minus or "<title>sign in" in minus \
            or "iniciar sesión - cuentas de google" in minus:
        return ("Google pidió iniciar sesión. En Apps Script, en la implementación, "
                "«Usuarios con acceso» debe ser «Cualquiera». Si ya lo está, puede que la empresa "
                "no permita apps web públicas: pregúntale a Sistemas.")
    # Página de error del propio script (por ejemplo, una falla en una línea del código)
    limpio = _re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", texto)
    limpio = _html.unescape(_re.sub(r"<[^>]+>", " ", limpio))
    limpio = _re.sub(r"\s+", " ", limpio).strip()
    for patron in (r"((?:Error|Excepción|Exception|TypeError|ReferenceError|SyntaxError)[^.]{0,200}\.?[^.]{0,120})",):
        m = _re.search(patron, limpio)
        if m:
            return "El script de la hoja falló: " + m.group(1).strip()[:300]
    return "Google respondió con una página en lugar de datos: " + (limpio[:250] or "(vacía)")


def _pedir(mensaje, timeout=30):
    """Manda un mensaje al Apps Script y regresa su respuesta (diccionario).
    Lanza RuntimeError con una explicación en español si algo sale mal."""
    conf = configuracion()
    if not conf["url"]:
        raise RuntimeError("No está configurado.")
    datos = json.dumps({**mensaje, "clave": conf["clave"]}, default=str).encode("utf-8")
    peticion = urllib.request.Request(conf["url"], data=datos, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            texto = respuesta.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Google respondió con error {e.code}. Revisa que la implementación esté publicada.") from e
    except TimeoutError as e:
        raise RuntimeError(f"La hoja tardó más de {timeout} segundos en contestar. Vuelve a intentar: "
                           "la primera vez Google tarda más.") from e
    except OSError as e:
        if "timed out" in str(e):
            raise RuntimeError(f"La hoja tardó más de {timeout} segundos en contestar. Vuelve a intentar: "
                               "la primera vez Google tarda más.") from e
        raise RuntimeError(f"Sin conexión con Google ({e}).") from e
    if texto.lstrip().startswith("<"):
        raise RuntimeError(explicar_html(texto))
    try:
        resultado = json.loads(texto)
    except ValueError as e:
        raise RuntimeError("La respuesta del script no se entiende. ¿Es el script del Control de producción?") from e
    if not resultado.get("ok"):
        raise RuntimeError(resultado.get("error") or "El script no aceptó el envío.")
    return resultado


def vaciar_cola():
    """Manda todo lo pendiente, en orden. Se detiene al primer fallo."""
    if not activo():
        return
    while True:
        with db.conectar() as con:
            # SKIP LOCKED: si otro proceso ya está mandando ese registro, no se repite.
            pendiente = con.execute(
                """SELECT id, mensaje FROM sheets_pendientes
                   ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"""
            ).fetchone()
            if pendiente is None:
                return
            try:
                _pedir(pendiente["mensaje"])
            except RuntimeError as error:
                _estado.update(ultimo_error=str(error), error_en=datetime.now())
                con.execute(
                    "UPDATE sheets_pendientes SET intentos = intentos + 1 WHERE id = %s",
                    (pendiente["id"],),
                )
                return
            con.execute("DELETE FROM sheets_pendientes WHERE id = %s", (pendiente["id"],))
            _estado.update(ultimo_ok=datetime.now(), ultimo_error="", error_en=None,
                           enviadas=_estado["enviadas"] + 1)


def avisar():
    """Se llama después de registrar, corregir o anular: manda en segundo plano."""
    if activo():
        threading.Thread(target=vaciar_cola, daemon=True).start()


def pendientes():
    try:
        with db.conectar() as con:
            return con.execute("SELECT count(*) AS n FROM sheets_pendientes").fetchone()["n"]
    except Exception:
        return 0


def iniciar_reintentos(cada_segundos=60):
    """Revisa la cola cada minuto (por si regresó el internet o se configuró después)."""
    global _hilo
    if _hilo is not None:
        return

    def ciclo():
        while True:
            try:
                vaciar_cola()
            except Exception as error:  # la base de datos podría reiniciarse
                print("Sheets: error al reintentar:", error)
            time.sleep(cada_segundos)

    _hilo = threading.Thread(target=ciclo, daemon=True)
    _hilo.start()


# --- Pruebas desde Administración -------------------------------------------------

def probar(productos):
    """Pregunta al script en qué pestaña caería cada producto y qué columnas llenaría.
    productos: lista de {"sap", "nombre", "linea"}."""
    return _pedir({"accion": "probar", "productos": productos}, timeout=180)
