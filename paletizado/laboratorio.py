"""
Color del azúcar desde la hoja del laboratorio (Google Sheets «REPORTE PARA ENVASADO»).

La hoja la lee un Apps Script de la cuenta de Trabajo (instalacion/laboratorio_apps_script.gs)
y la entrega en un enlace con clave. Aquí se consulta ese enlace cada 5 minutos y, cuando
el laboratorio sube un color nuevo, se pone solo en las líneas que tienen «color automático».

Si no hay internet o la hoja no responde, la app sigue igual con el último color.
La dirección y la clave se guardan en Administración → Laboratorio (tabla `ajustes`).
"""

import json
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime

import db

CADA_SEGUNDOS = 300          # cada cuánto se consulta la hoja
VIEJO_MINUTOS = 120          # si no hay lectura nueva en este tiempo, se avisa

_estado = {
    "datos": None,           # lo último que respondió la hoja
    "consultado": None,      # cuándo se consultó por última vez (datetime)
    "error": "",             # último error ('' si salió bien)
    "lectura": None,         # (hora, color) de la última lectura del laboratorio
    "lectura_desde": None,   # desde cuándo vemos esa misma lectura (datetime)
}
_candado = threading.Lock()
_hilo = None


# --- Configuración --------------------------------------------------------------

def configuracion():
    with db.conectar() as con:
        filas = con.execute(
            "SELECT clave, valor FROM ajustes WHERE clave IN ('lab_url', 'lab_clave')"
        ).fetchall()
    datos = {f["clave"]: f["valor"] for f in filas}
    return {"url": datos.get("lab_url", ""), "clave": datos.get("lab_clave", "")}


def guardar_configuracion(url, clave):
    url, clave = (url or "").strip(), (clave or "").strip()
    if url and not url.startswith("https://script.google.com/"):
        raise ValueError("La dirección debe ser la «URL de la aplicación web» del Apps Script "
                         "(empieza con https://script.google.com/)")
    if url and "/home/projects/" in url:
        raise ValueError("Esa es la dirección del editor, no la de la aplicación web. En Apps Script "
                         "usa «Implementar» → «Nueva implementación» → «Aplicación web» y copia la URL "
                         "que termina en /exec")
    with db.conectar() as con:
        for nombre, valor in (("lab_url", url), ("lab_clave", clave)):
            con.execute(
                """INSERT INTO ajustes (clave, valor) VALUES (%s, %s)
                   ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor""",
                (nombre, valor),
            )


def activo():
    try:
        return bool(configuracion()["url"])
    except Exception:
        return False


# --- Lectura de la hoja ---------------------------------------------------------

def _pedir(url, clave):
    """Consulta el Apps Script. Regresa el diccionario que manda o lanza un error."""
    separador = "&" if "?" in url else "?"
    direccion = url + separador + urllib.parse.urlencode({"clave": clave})
    with urllib.request.urlopen(direccion, timeout=20) as respuesta:
        texto = respuesta.read().decode("utf-8", "replace")
    try:
        datos = json.loads(texto)
    except ValueError:
        # Google contestó con una página (casi siempre la de iniciar sesión), no con datos
        raise ValueError("Google pidió iniciar sesión. En Apps Script → Implementar → Administrar "
                         "implementaciones → editar: «Quién tiene acceso» debe ser «Cualquier persona» "
                         "(no «Cualquier persona de la empresa») y «Ejecutar como: Yo».")
    if not datos.get("ok"):
        raise ValueError(datos.get("error") or "La hoja no respondió bien")
    return datos


_ES_HORA = re.compile(r"^\d{1,2}:\d{2}")


def _numero(texto):
    texto = re.sub(r"[^0-9.]", "", str(texto or ""))
    try:
        return float(texto) if texto else None
    except ValueError:
        return None


def ultima_lectura(datos):
    """La última lectura del laboratorio con color, y lo último de la refinería."""
    if not datos:
        return None
    # Solo renglones de la tabla del laboratorio: con hora (ej. "1:00:00 AM") y color numérico.
    # Debajo de la tabla la hoja trae otras cosas (clima, temperatura de bodega…) que no son color.
    lab = [f for f in datos.get("laboratorio", [])
           if _ES_HORA.match(str(f.get("hora", "")).strip()) and _numero(f.get("color"))]
    refineria = [f for f in datos.get("refineria", []) if ":" in str(f.get("hora", ""))]
    ultimo = lab[-1] if lab else None
    produccion = [f for f in refineria if (_numero(f.get("produccion")) or 0) > 0]
    silo = [f for f in refineria if str(f.get("silo", "")).strip()]
    def hora(texto):  # "1:00:00 AM" -> "1:00 AM"
        return re.sub(r"(\d+:\d\d):\d\d", r"\1", str(texto or ""))
    return {
        "color": str(int(_numero(ultimo["color"]))) if ultimo else "",
        "hora": hora(ultimo["hora"]) if ultimo else "",
        "humedad": ultimo.get("humedad", "") if ultimo else "",
        "reactores": ultimo.get("reactores", "") if ultimo else "",
        "salida": ultimo.get("salida", "") if ultimo else "",
        "produccion": produccion[-1]["produccion"] if produccion else "",
        "produccion_hora": hora(produccion[-1]["hora"]) if produccion else "",
        "silo": silo[-1]["silo"] if silo else "",
        "silo_hora": hora(silo[-1]["hora"]) if silo else "",
        "lecturas": len(lab),
    }


def _lectura_guardada():
    with db.conectar() as con:
        fila = con.execute("SELECT valor FROM ajustes WHERE clave = 'lab_ultima'").fetchone()
    if not fila or "|" not in fila["valor"]:
        return None
    return tuple(fila["valor"].split("|", 1))


def _guardar_lectura(clave_lectura):
    with db.conectar() as con:
        con.execute(
            """INSERT INTO ajustes (clave, valor) VALUES ('lab_ultima', %s)
               ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor""",
            ("|".join(clave_lectura),),
        )


def aplicar_color(color, lectura_nueva=False):
    """Pone el color del laboratorio en las líneas con color automático.
    Con una lectura nueva se pone en todas. Si no, solo en las que siguen al laboratorio
    o no tienen color: si el operador lo cambió a mano, se respeta hasta la siguiente lectura."""
    if not color:
        return 0
    filtro = ("AND color_actual <> %(c)s" if lectura_nueva
              else "AND color_actual <> %(c)s AND (color_actual = '' OR color_origen = 'lab')")
    with db.conectar() as con:
        return con.execute(
            f"""UPDATE lineas SET color_actual = %(c)s, color_origen = 'lab'
                WHERE activa AND color_auto {filtro}""",
            {"c": color},
        ).rowcount


def actualizar():
    """Consulta la hoja una vez y aplica el color. Regresa el estado."""
    conf = configuracion()
    if not conf["url"]:
        return estado()
    ahora = datetime.now()
    try:
        datos = _pedir(conf["url"], conf["clave"])
        lectura = ultima_lectura(datos)
        clave_lectura = (lectura["hora"], lectura["color"]) if lectura else None
        with _candado:
            _estado.update(datos=datos, consultado=ahora, error="")
            anterior = _estado["lectura"]
        if anterior is None:  # recién arrancó la app: la última lectura quedó guardada
            anterior = _lectura_guardada()
        nueva = clave_lectura != anterior
        with _candado:
            if clave_lectura != _estado["lectura"]:
                _estado.update(lectura=clave_lectura, lectura_desde=ahora)
        if nueva and clave_lectura:
            _guardar_lectura(clave_lectura)
        if lectura and lectura["color"]:
            aplicar_color(lectura["color"], lectura_nueva=nueva)
    except Exception as error:  # sin internet, clave mala, hoja movida…
        with _candado:
            _estado.update(consultado=ahora, error=str(error)[:300])
    return estado()


def olvidar_lectura():
    """Después de reiniciar los datos: la siguiente lectura se toma como nueva."""
    with _candado:
        _estado.update(lectura=None, lectura_desde=None)


def estado():
    """Lo que se muestra en pantalla: última lectura y si está al día."""
    with _candado:
        datos, consultado, error = _estado["datos"], _estado["consultado"], _estado["error"]
        desde = _estado["lectura_desde"]
    lectura = ultima_lectura(datos)
    minutos_sin_cambio = int((datetime.now() - desde).total_seconds() // 60) if desde else None
    return {
        "activo": True,
        "lectura": lectura,
        "consultado": consultado.strftime("%H:%M") if consultado else "",
        "error": error,
        "viejo": minutos_sin_cambio is not None and minutos_sin_cambio >= VIEJO_MINUTOS,
        "minutos_sin_cambio": minutos_sin_cambio,
    }


def iniciar(cada_segundos=CADA_SEGUNDOS):
    """Hilo que consulta la hoja cada 5 minutos (si hay dirección configurada)."""
    global _hilo
    if _hilo is not None:
        return

    def ciclo():
        while True:
            try:
                if activo():
                    actualizar()
            except Exception:
                pass
            time.sleep(cada_segundos)

    _hilo = threading.Thread(target=ciclo, daemon=True, name="laboratorio")
    _hilo.start()
