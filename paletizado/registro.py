"""
Toda la lógica de tarimas, líneas, presentaciones y personal sobre PostgreSQL.
"""

import hashlib
import io
from datetime import datetime, timedelta
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from psycopg.types.json import Jsonb

import config
import db
import sheets

# Columnas que se exportan a Excel y se mandan a Google Sheets, en este orden.
# Las primeras son las mismas del formulario de Google que usaban antes.
ENCABEZADOS = [
    ("fecha", "Fecha"),
    ("turno", "Shift"),
    ("producto", "Product"),
    ("color", "Color"),
    ("lote", "Lot No."),
    ("numero_pallet", "Finished Pallet No."),
    ("fardos", "Count of bales per Pallet"),
    ("libras", "Weight (Lb)"),
    ("lote_film", "Lot Packaging Material / Bag film"),
    ("lote_bale", "Lot Packaging Material / Bale"),
    ("lote_caja", "Lot Packaging Material / Box"),
    ("sello", "Seal No."),
    ("operador_produccion", "Production Operator"),
    ("montacarguista", "Forklift Operator"),
    ("supervisor", "Shift Supervisor"),
    ("operador_fin_linea", "End line operator"),
    ("estibadores", "Auxiliares"),
    ("comentarios", "Comentarios"),
    ("correcciones", "Correcciones"),
    ("hora", "Hora"),
    ("linea", "Línea"),
    ("folio", "Folio"),
    ("bolsas", "Bolsas"),
    ("completa", "Completa"),
    ("estado", "Estado"),
]
COLUMNAS = [clave for clave, _ in ENCABEZADOS]
# Lo que se manda al Control de producción (Google Sheets) de cada tarima
CAMPOS_HOJA = COLUMNAS + ["codigo_sap", "descripcion", "presentacion", "unidad", "fecha_turno", "linea_codigo"]


def _para_hoja(tarima):
    datos = {c: tarima.get(c, "") for c in CAMPOS_HOJA}
    # Cantidad de piezas como la piden las pestañas: fardos, cajas o bolsas por tarima;
    # en los bins, bolsas por bin.
    datos["piezas"] = tarima.get("bolsas") if tarima.get("unidad") == "bin" else tarima.get("fardos")
    return datos

ROLES = {
    "montacargas": "Montacargas (Forklift Operator)",
    "operador": "Operador de producción",
    "supervisor": "Supervisor de turno",
    "estibador": "Auxiliar",
}
# Si alguien tiene varios puestos, el principal (para ordenar la lista) es el más alto
ORDEN_PUESTOS = ("supervisor", "operador", "montacargas", "estibador")


def puesto_principal(puestos):
    return next((p for p in ORDEN_PUESTOS if p in puestos), "estibador")


def limpiar_puestos(puestos):
    """Puestos válidos, sin repetir, en el orden de ORDEN_PUESTOS."""
    return [p for p in ORDEN_PUESTOS if p in set(puestos or [])]


# --- Turnos y lote ------------------------------------------------------------

def turno_actual(momento):
    hora = momento.hour
    for numero, inicio, fin in config.TURNOS:
        if inicio < fin and inicio <= hora < fin:
            return numero
        if inicio > fin and (hora >= inicio or hora < fin):
            return numero
    return 0


def inicio_turno(momento):
    """Fecha y hora en que empezó el turno que está corriendo."""
    numero = turno_actual(momento)
    for n, inicio, _fin in config.TURNOS:
        if n == numero:
            comienzo = momento.replace(hour=inicio, minute=0, second=0, microsecond=0)
            if comienzo > momento:  # turno que empezó ayer (cruza medianoche)
                comienzo -= timedelta(days=1)
            return comienzo
    return momento.replace(hour=0, minute=0, second=0, microsecond=0)


def dia_produccion(momento):
    """Día de producción: empieza cuando arranca el turno 1 y dura hasta que arranca
    el turno 1 del día siguiente (los turnos 2 y 3 pertenecen al día del turno 1)."""
    inicio_t1 = next((inicio for n, inicio, _fin in config.TURNOS if n == 1), 0)
    dia = momento.date()
    return dia - timedelta(days=1) if momento.hour < inicio_t1 else dia


def lote_automatico(momento):
    """Planta + día juliano + año. 16/nov/2026 -> 0232026."""
    if config.LOTE_CAMBIA == "medianoche":
        dia = momento.date()
    elif config.LOTE_CAMBIA == "inicio_turno":
        dia = inicio_turno(momento).date()
    else:
        dia = dia_produccion(momento)
    return f"{config.CODIGO_PLANTA}{dia.timetuple().tm_yday:03d}{dia:%y}"


def lote_manual_vigente(linea, momento=None):
    """El lote que escribió el operador solo vale el mismo día de producción en que
    lo escribió; al arrancar el turno 1 del día siguiente se vuelve al automático."""
    momento = momento or datetime.now()
    if linea["lote_actual"] and linea.get("lote_manual_dia") == dia_produccion(momento).isoformat():
        return linea["lote_actual"]
    return ""


def lote_de_linea(linea, momento=None):
    """El lote manual de la línea si lo capturaron hoy; si no, el automático."""
    momento = momento or datetime.now()
    return lote_manual_vigente(linea, momento) or lote_automatico(momento)


# --- Utilidades ---------------------------------------------------------------

def numero_limpio(valor):
    """Decimal('2240.000') -> 2240 ; Decimal('2.500') -> 2.5"""
    if isinstance(valor, Decimal):
        return int(valor) if valor == valor.to_integral() else float(valor.normalize())
    return valor


def _formatear(fila):
    """Convierte una fila de la base de datos al formato de etiqueta/Excel/Sheets."""
    t = dict(fila)
    momento = t.pop("fecha_hora")
    t["fecha"] = momento.strftime("%Y-%m-%d")
    t["hora"] = momento.strftime("%H:%M:%S")
    t["libras"] = numero_limpio(t["libras"])
    t["completa"] = "SI" if t["completa"] else "NO"
    t["numero_pallet"] = t["numero_pallet"] if t["numero_pallet"] is not None else ""
    t["producto"] = f"{t['codigo_sap']} {t['descripcion']}".strip()
    t["fecha_turno"] = t["fecha_turno"].isoformat() if t.get("fecha_turno") else ""
    return t


_SELECT_TARIMA = """
    SELECT t.folio, t.fecha_hora, t.fecha_turno, t.turno, l.nombre AS linea, l.codigo AS linea_codigo,
           t.presentacion, t.descripcion, t.codigo_sap, t.lote, t.numero_pallet,
           t.fardos, t.bolsas, t.libras, t.completa, t.estado, t.color,
           t.lote_film, t.lote_bale, t.lote_caja, t.sello, t.operador_fin_linea, pr.unidad, t.operador_produccion, t.montacarguista,
           t.supervisor, t.estibadores, t.comentarios, t.correcciones, t.registro_por
    FROM tarimas t JOIN lineas l ON l.id = t.linea_id
    JOIN presentaciones pr ON pr.id = t.presentacion_id
"""


# --- Líneas y corrida -----------------------------------------------------------

def lineas(solo_activas=True):
    with db.conectar() as con:
        filtro = "WHERE activa" if solo_activas else ""
        return con.execute(f"SELECT * FROM lineas {filtro} ORDER BY codigo").fetchall()


def linea_por_codigo(codigo):
    with db.conectar() as con:
        return con.execute(
            "SELECT * FROM lineas WHERE codigo = %s", (codigo,)
        ).fetchone()


def guardar_corrida(codigo, datos):
    """Lo que cambia el operador durante el turno: color y lotes (de producto y de
    material). El producto, el operador y los auxiliares los asigna el supervisor."""
    with db.conectar() as con:
        con.execute(
            """UPDATE lineas SET lote_actual = %s, lote_manual_dia = %s,
                   color_origen = CASE WHEN color_actual = %s THEN color_origen ELSE '' END,
                   color_actual = %s,
                   lote_film = %s, lote_bale = %s, lote_caja = %s
               WHERE codigo = %s""",
            (
                datos.get("lote_manual", "").strip().upper(),
                dia_produccion(datetime.now()).isoformat(),
                datos.get("color", "").strip(),
                datos.get("color", "").strip(),
                datos.get("lote_film", "").strip(),
                datos.get("lote_bale", "").strip(),
                datos.get("lote_caja", "").strip(),
                codigo,
            ),
        )


def clave_turno(momento=None):
    """Identifica el turno que está corriendo, ej. '2026-12-03-1'."""
    momento = momento or datetime.now()
    return f"{inicio_turno(momento):%Y-%m-%d}-{turno_actual(momento)}"


def asignar_linea(codigo, presentacion_id, operador, estibadores, supervisor, operador_fin_linea="", meta=0,
                  montacarguista=""):
    """El supervisor fija en su turno qué producto corre la línea, quién la opera y
    qué auxiliares (estibadores) la apoyan. Sin presentacion_id la línea queda parada."""
    linea = linea_por_codigo(codigo)
    if linea is None:
        raise ErrorRegistro("Línea no válida")
    supervisor = " ".join(str(supervisor or "").split())[:100]
    if not supervisor:
        raise ErrorRegistro("Falta el nombre del supervisor")
    if presentacion_id is not None and not any(
            p["id"] == presentacion_id for p in presentaciones_de_linea(linea["id"])):
        raise ErrorRegistro("Ese producto no se corre en esta línea")
    operador = " ".join(str(operador or "").split())[:100]
    if presentacion_id is not None and not operador:
        raise ErrorRegistro("Falta asignar el operador de la línea")
    try:
        meta = int(str(meta or "0").strip() or 0)
    except ValueError:
        raise ErrorRegistro("La meta tiene que ser un número entero") from None
    if not 0 <= meta <= 9999:
        raise ErrorRegistro("La meta tiene que estar entre 0 y 9999")
    with db.conectar() as con:
        con.execute(
            """UPDATE lineas SET presentacion_activa_id = %s, operador_produccion = %s,
                   estibadores = %s, operador_fin_linea = %s, supervisor = %s, asignado_turno = %s,
                   meta_turno = %s, montacarguista_asignado = %s
               WHERE codigo = %s""",
            (
                presentacion_id,
                operador,
                ", ".join(e.strip() for e in estibadores if e.strip()),
                " ".join(str(operador_fin_linea or "").split())[:100],
                supervisor,
                clave_turno(),
                meta if presentacion_id is not None else 0,
                " ".join(str(montacarguista or "").split())[:100],
                codigo,
            ),
        )


def version_linea(codigo):
    """Huella de lo que muestra la tablet del montacargas (producto activo, datos de la
    corrida, presentaciones y última tarima). Si cambia, la tablet se recarga sola."""
    with db.conectar() as con:
        fila = con.execute(
            """SELECT l.presentacion_activa_id, l.color_actual, l.lote_actual, l.lote_film,
                      l.lote_bale, l.lote_caja, l.operador_produccion, l.supervisor,
                      l.estibadores, l.operador_fin_linea, l.activa, l.ultimo_folio, l.asignado_turno,
                      (SELECT max(c.id) FROM checklists c WHERE c.linea_id = l.id) AS checklist,
                      (SELECT string_agg(lp.presentacion_id::text || ':' || p.activa::text, ','
                                         ORDER BY lp.presentacion_id)
                       FROM linea_presentacion lp JOIN presentaciones p ON p.id = lp.presentacion_id
                       WHERE lp.linea_id = l.id) AS presentaciones
               FROM lineas l WHERE l.codigo = %s""",
            (codigo,),
        ).fetchone()
    if fila is None:
        return None
    return hashlib.sha1(repr(tuple(fila.values())).encode()).hexdigest()[:12]


def faltantes_corrida(linea, presentacion):
    """Lo que falta para que la tablet del montacargas pueda imprimir en esta línea:
    1. Que el supervisor la haya asignado en este turno (producto, operador, auxiliares).
    2. Que el operador haya hecho el arranque de línea (y no la haya cerrado).
    3. Que el operador haya puesto el color."""
    import checklists  # aquí para no hacer importación circular

    faltan = []
    if linea["asignado_turno"] != clave_turno():
        faltan.append("Que el supervisor asigne la línea en este turno (producto, operador y auxiliares)")
    else:
        if presentacion is None:
            faltan.append("Producto (lo escoge el supervisor)")
        if not (linea["operador_produccion"] or "").strip():
            faltan.append("Operador de la línea (lo asigna el supervisor)")
        if presentacion is not None and presentacion["unidad"] == "tote" and not (linea["operador_fin_linea"] or "").strip():
            faltan.append("End line operator (lo asigna el supervisor)")
    estado = checklists.estado_linea(linea["id"])["estado"]
    if estado == "cerrada":
        faltan.append("La línea está cerrada: el operador tiene que hacer el arranque de línea")
    elif estado == "sin_arranque":
        faltan.append("Arranque de línea (checklist del operador)")
    if not (linea["color_actual"] or "").strip():
        faltan.append("Color (lo pone el operador)")
    return faltan


def lotes_material_recientes(columna, dias=60):
    """Lotes de film o de bale usados últimamente, para sugerirlos en la pantalla."""
    if columna not in ("lote_film", "lote_bale"):
        raise ValueError(columna)
    with db.conectar() as con:
        filas = con.execute(
            f"""SELECT {columna} AS valor, max(fecha_hora) AS ultimo FROM tarimas
                WHERE {columna} <> '' AND fecha_hora > now() - %s * interval '1 day'
                GROUP BY {columna} ORDER BY ultimo DESC LIMIT 15""",
            (dias,),
        ).fetchall()
    return [f["valor"] for f in filas]


def guardar_linea(datos, linea_id=None):
    valores = (
        datos["codigo"].strip().upper(),
        datos["nombre"].strip(),
        datos.get("impresora_ip", "").strip() or None,
        bool(datos.get("activa")),
        bool(datos.get("color_auto")),
    )
    with db.conectar() as con:
        if linea_id:
            con.execute(
                "UPDATE lineas SET codigo=%s, nombre=%s, impresora_ip=%s, activa=%s, color_auto=%s WHERE id=%s",
                valores + (linea_id,),
            )
            return linea_id
        return con.execute(
            "INSERT INTO lineas (codigo, nombre, impresora_ip, activa, color_auto) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
            valores,
        ).fetchone()["id"]


# --- Personal -------------------------------------------------------------------

def personas(rol=None, solo_activas=True):
    condiciones, params = [], []
    if rol:
        condiciones.append("%s = ANY(puestos)")
        params.append(rol)
    if solo_activas:
        condiciones.append("activa")
    filtro = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
    with db.conectar() as con:
        return con.execute(
            f"SELECT * FROM personas {filtro} ORDER BY rol, turno NULLS LAST, nombre", params
        ).fetchall()


def _turno_valido(turno):
    """'1', '2', '3' -> número; vacío o cualquier otra cosa -> None (cualquier turno)."""
    try:
        t = int(turno)
    except (TypeError, ValueError):
        return None
    return t if t in (1, 2, 3) else None


def agregar_persona(nombre, rol, turno=None):
    nombre = " ".join(nombre.split())
    turno = _turno_valido(turno)
    if not nombre or rol not in ROLES:
        raise ValueError("Nombre o puesto no válido")
    with db.conectar() as con:
        # Si ya existe con ese nombre (en otro puesto), se le agrega el puesto: una sola persona
        existe = con.execute(
            "SELECT id, puestos FROM personas WHERE lower(nombre) = lower(%s) ORDER BY id LIMIT 1", (nombre,)
        ).fetchone()
        if existe:
            puestos = limpiar_puestos(list(existe["puestos"]) + [rol])
            con.execute("""UPDATE personas SET puestos = %s, rol = %s, activa = TRUE,
                                   turno = coalesce(%s, turno) WHERE id = %s""",
                        (puestos, puesto_principal(puestos), turno, existe["id"]))
        else:
            con.execute("INSERT INTO personas (nombre, rol, puestos, turno) VALUES (%s, %s, %s, %s)",
                        (nombre, rol, [rol], turno))


def editar_persona(persona_id, nombre, puestos, turno=None):
    """Cambia nombre y puestos. Las tarimas ya registradas conservan el nombre
    con el que se guardaron. Si solo queda de estibador, no entra a la app: pierde su usuario."""
    nombre = " ".join(nombre.split())
    if isinstance(puestos, str):
        puestos = [puestos]
    puestos = limpiar_puestos(puestos)
    if not nombre:
        raise ValueError("Escribe el nombre")
    if not puestos:
        raise ValueError("Marca al menos un puesto")
    with db.conectar() as con:
        repetida = con.execute(
            "SELECT 1 FROM personas WHERE lower(nombre) = lower(%s) AND id <> %s", (nombre, persona_id)
        ).fetchone()
        if repetida:
            raise ValueError(f"Ya existe otra persona llamada {nombre}. Si es la misma, usa «Unir» abajo.")
        con.execute("UPDATE personas SET nombre = %s, rol = %s, puestos = %s, turno = %s WHERE id = %s",
                    (nombre, puesto_principal(puestos), puestos, _turno_valido(turno), persona_id))
        if puestos == ["estibador"]:
            con.execute("UPDATE personas SET usuario = NULL, clave_hash = '' WHERE id = %s", (persona_id,))


def unir_personas(dejar_id, quitar_id):
    """Junta dos registros de la misma persona: se queda uno con todos los puestos.
    Si solo uno tiene usuario, se queda ese usuario; si los dos, el del registro que se deja."""
    if dejar_id == quitar_id:
        raise ValueError("Escoge a otra persona")
    with db.conectar() as con:
        a = con.execute("SELECT * FROM personas WHERE id = %s", (dejar_id,)).fetchone()
        b = con.execute("SELECT * FROM personas WHERE id = %s", (quitar_id,)).fetchone()
        if not a or not b:
            raise ValueError("Persona no encontrada")
        puestos = limpiar_puestos(list(a["puestos"]) + list(b["puestos"]))
        usuario, clave = a["usuario"], a["clave_hash"]
        if not clave and b["clave_hash"]:
            usuario, clave = b["usuario"], b["clave_hash"]
        con.execute("DELETE FROM personas WHERE id = %s", (quitar_id,))
        con.execute(
            """UPDATE personas SET puestos = %s, rol = %s, usuario = %s, clave_hash = %s,
                      activa = %s WHERE id = %s""",
            (puestos, puesto_principal(puestos), usuario, clave, a["activa"] or b["activa"], dejar_id),
        )
    return a["nombre"], b["nombre"]


def unir_repetidos():
    """Junta a las personas que se dieron de alta con el mismo nombre en dos puestos
    (de antes, cuando cada puesto era un registro aparte). Si las dos tienen usuario,
    no se tocan: se unen a mano en Administración."""
    unidas = []
    with db.conectar() as con:
        grupos = con.execute(
            """SELECT lower(nombre) AS n, array_agg(id ORDER BY (clave_hash <> '') DESC, id) AS ids,
                      count(*) FILTER (WHERE clave_hash <> '') AS con_usuario
               FROM personas GROUP BY lower(nombre) HAVING count(*) > 1"""
        ).fetchall()
    for g in grupos:
        if g["con_usuario"] > 1:
            continue
        dejar, *otros = g["ids"]
        for otro in otros:
            unidas.append(unir_personas(dejar, otro))
    return unidas


def borrar_linea(linea_id):
    """Borra una línea que no tiene tarimas ni checklists. Si ya tiene, se desactiva en su lugar
    (las tarimas necesitan su línea para el Excel y la trazabilidad)."""
    with db.conectar() as con:
        l = con.execute("SELECT nombre FROM lineas WHERE id = %s", (linea_id,)).fetchone()
        if not l:
            raise ValueError("Esa línea ya no existe")
        n = con.execute("SELECT count(*) AS n FROM tarimas WHERE linea_id = %s", (linea_id,)).fetchone()["n"]
        c = con.execute("SELECT count(*) AS n FROM checklists WHERE linea_id = %s", (linea_id,)).fetchone()["n"]
        if n or c:
            raise ValueError(f"{l['nombre']} ya tiene {n} tarima(s) y {c} checklist(s) registrados: no se puede "
                             "borrar sin perderlos. Desactívala (editar → quita «Activa») o, si eran pruebas, "
                             "usa «Reiniciar pruebas» primero.")
        con.execute("DELETE FROM lineas WHERE id = %s", (linea_id,))
    return l["nombre"]


def borrar_presentacion(presentacion_id):
    """Borra un producto que no tiene tarimas. Si ya tiene, se desactiva en su lugar."""
    with db.conectar() as con:
        p = con.execute("SELECT nombre FROM presentaciones WHERE id = %s", (presentacion_id,)).fetchone()
        if not p:
            raise ValueError("Esa presentación ya no existe")
        n = con.execute("SELECT count(*) AS n FROM tarimas WHERE presentacion_id = %s",
                        (presentacion_id,)).fetchone()["n"]
        if n:
            raise ValueError(f"«{p['nombre']}» ya tiene {n} tarima(s) registradas: no se puede borrar sin "
                             "perderlas. Desactívala (editar → quita «Activa») o, si eran pruebas, usa "
                             "«Reiniciar pruebas» primero.")
        con.execute("UPDATE lineas SET presentacion_activa_id = NULL WHERE presentacion_activa_id = %s",
                    (presentacion_id,))
        con.execute("DELETE FROM presentaciones WHERE id = %s", (presentacion_id,))
    return p["nombre"]


def borrar_persona(persona_id):
    """Quita a la persona de la lista y su usuario. Lo que ya registró (tarimas, checklists)
    se queda igual, porque ahí se guarda su nombre tal cual."""
    with db.conectar() as con:
        fila = con.execute("DELETE FROM personas WHERE id = %s RETURNING nombre", (persona_id,)).fetchone()
    return fila["nombre"] if fila else ""


def cambiar_persona_activa(persona_id, activa):
    with db.conectar() as con:
        con.execute("UPDATE personas SET activa = %s WHERE id = %s", (activa, persona_id))


# --- Presentaciones -----------------------------------------------------------

def presentaciones(solo_activas=True):
    with db.conectar() as con:
        filtro = "WHERE activa" if solo_activas else ""
        filas = con.execute(
            f"SELECT * FROM presentaciones {filtro} ORDER BY nombre, clave"
        ).fetchall()
    for p in filas:
        p["libras_por_bolsa"] = numero_limpio(p["libras_por_bolsa"])
    return filas


def secundarias(presentaciones, activa):
    """Bins que se pueden imprimir además del producto asignado.

    De los fardos o cajas rotos salen bolsas buenas que se empacan en bin
    (por ejemplo 10/4 -> 350/4 o 154/4; 5/8 -> 80/8). Es producto terminado
    normal: se imprime en la misma línea sin cambiar el producto asignado.
    """
    if not activa or activa["unidad"] == "tote":
        return []
    lb = float(activa["libras_por_bolsa"])
    return [p for p in presentaciones
            if p["unidad"] == "bin" and p["id"] != activa["id"] and float(p["libras_por_bolsa"]) == lb]


def presentaciones_de_linea(linea_id):
    with db.conectar() as con:
        filas = con.execute(
            """SELECT p.* FROM presentaciones p
               JOIN linea_presentacion lp ON lp.presentacion_id = p.id
               WHERE lp.linea_id = %s AND p.activa
               ORDER BY p.nombre, p.clave""",
            (linea_id,),
        ).fetchall()
    for p in filas:
        p["libras_por_bolsa"] = numero_limpio(p["libras_por_bolsa"])
    return filas


def asignaciones():
    """{linea_id: {presentacion_id, ...}}"""
    resultado = {}
    with db.conectar() as con:
        for fila in con.execute("SELECT * FROM linea_presentacion"):
            resultado.setdefault(fila["linea_id"], set()).add(fila["presentacion_id"])
    return resultado


def guardar_presentacion(datos, lineas_ids, presentacion_id=None):
    valores = (
        datos["clave"].strip().upper(),
        datos["nombre"].strip(),
        datos.get("descripcion", "").strip(),
        datos.get("codigo_sap", "").strip(),
        Decimal(str(datos["libras_por_bolsa"])),
        int(datos["bolsas_por_fardo"]),
        int(datos["fardos_por_tarima"]),
        datos.get("unidad") if datos.get("unidad") in ("fardo", "caja", "bin", "bolsa", "tote") else "fardo",
        bool(datos.get("activa")),
    )
    with db.conectar() as con:
        if presentacion_id:
            con.execute(
                """UPDATE presentaciones SET clave=%s, nombre=%s, descripcion=%s, codigo_sap=%s,
                   libras_por_bolsa=%s, bolsas_por_fardo=%s, fardos_por_tarima=%s, unidad=%s,
                   activa=%s
                   WHERE id=%s""",
                valores + (presentacion_id,),
            )
        else:
            presentacion_id = con.execute(
                """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
                   libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima, unidad, activa)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                valores,
            ).fetchone()["id"]

        con.execute(
            "DELETE FROM linea_presentacion WHERE presentacion_id = %s", (presentacion_id,)
        )
        for linea_id in lineas_ids:
            con.execute(
                "INSERT INTO linea_presentacion VALUES (%s, %s)", (linea_id, presentacion_id)
            )
    return presentacion_id


# --- Tarimas ------------------------------------------------------------------

class ErrorRegistro(Exception):
    pass


def registrar_tarima(codigo_linea, presentacion_id, fardos=None,
                     montacarguista="", comentarios="", bolsas=None, libras=None, sello=""):
    """Registra una tarima y regresa sus datos ya formateados.

    Todo pasa en una sola transacción:
    1. Se bloquea la fila de la línea (FOR UPDATE) para que dos tabletas no
       tomen el mismo número al mismo tiempo.
    2. Se calcula el número de tarima del turno (1, 2, 3…) y el lote.
    3. Se guarda la tarima con los datos de la corrida (color, lotes de
       material, operador, supervisor, estibadores).
    4. Se deja el envío a Google Sheets en la cola.
    """
    ahora = datetime.now().replace(microsecond=0)
    turno = turno_actual(ahora)
    fecha_turno = inicio_turno(ahora).date()

    with db.conectar() as con:
        linea = con.execute(
            "SELECT * FROM lineas WHERE codigo = %s AND activa FOR UPDATE", (codigo_linea,)
        ).fetchone()
        if linea is None:
            raise ErrorRegistro("Línea no válida")

        p = con.execute(
            """SELECT p.* FROM presentaciones p
               JOIN linea_presentacion lp ON lp.presentacion_id = p.id
               WHERE p.id = %s AND lp.linea_id = %s AND p.activa""",
            (presentacion_id, linea["id"]),
        ).fetchone()
        if p is None:
            raise ErrorRegistro("Presentación no válida para esta línea")
        activa = None
        if linea["presentacion_activa_id"] != p["id"]:
            activa = con.execute("SELECT * FROM presentaciones WHERE id = %s",
                                 (linea["presentacion_activa_id"],)).fetchone()
            if not secundarias([p], activa):
                raise ErrorRegistro("El supervisor no ha asignado este producto a la línea.")
        faltan = faltantes_corrida(linea, activa or p)
        if faltan:
            raise ErrorRegistro("Todavía no se puede imprimir. Falta: " + "; ".join(faltan))
        import checklists
        if not checklists.persona_activa("montacargas", montacarguista):
            raise ErrorRegistro("Falta el checklist de arranque del montacargas de este turno.")

        es_bin = p["unidad"] == "bin"
        sello = " ".join(str(sello or "").split())[:50]
        nominal = p["libras_por_bolsa"] * p["bolsas_por_fardo"] * p["fardos_por_tarima"]
        if p["unidad"] == "tote":
            # Un super sack por etiqueta; el peso es el nominal salvo que se capture otro
            fardos = bolsas = 1
            if not sello:
                raise ErrorRegistro("Falta el número de sello (Seal No.)")
            peso = nominal if libras is None else libras
            if not 1 <= peso <= nominal * 2:
                raise ErrorRegistro("Peso no válido")
            completa = peso >= nominal
        elif es_bin:
            # Un bin por etiqueta; si va incompleto se indica cuántas bolsas lleva
            fardos = 1
            if bolsas is None:
                bolsas = p["bolsas_por_fardo"]
            if not 1 <= bolsas <= p["bolsas_por_fardo"]:
                raise ErrorRegistro("Cantidad de bolsas no válida")
            completa = bolsas == p["bolsas_por_fardo"]
        else:
            if fardos is None:
                fardos = p["fardos_por_tarima"]
            if not 1 <= fardos <= p["fardos_por_tarima"]:
                raise ErrorRegistro("Cantidad de fardos no válida")
            bolsas = fardos * p["bolsas_por_fardo"]
            completa = fardos == p["fardos_por_tarima"]
        if p["unidad"] != "tote":
            peso = bolsas * p["libras_por_bolsa"]

        # Número de tarima del turno: el más alto del turno + 1, por producto
        # (cada producto tiene su pestaña en el Control de producción).
        # Las anuladas cuentan, para que nunca se repita un número ya impreso.
        numero_pallet = con.execute(
            """SELECT coalesce(max(numero_pallet), 0) + 1 AS n FROM tarimas
               WHERE linea_id = %s AND fecha_turno = %s AND turno = %s AND presentacion_id = %s""",
            (linea["id"], fecha_turno, turno, p["id"]),
        ).fetchone()["n"]

        numero = linea["ultimo_folio"] + 1
        folio = f"{linea['codigo']}-{numero:06d}"
        montacarguista = " ".join(montacarguista.split())

        con.execute("UPDATE lineas SET ultimo_folio = %s WHERE id = %s", (numero, linea["id"]))
        con.execute(
            """INSERT INTO tarimas (folio, linea_id, numero, presentacion_id, presentacion,
                   descripcion, codigo_sap, fecha_hora, fecha_turno, turno, numero_pallet,
                   lote, fardos, bolsas, libras, completa, color, lote_film, lote_bale,
                   lote_caja, operador_produccion, montacarguista, supervisor, estibadores,
                   comentarios, registro_por, sello, operador_fin_linea)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                folio, linea["id"], numero, p["id"], p["nombre"], p["descripcion"],
                p["codigo_sap"], ahora, fecha_turno, turno, numero_pallet,
                lote_de_linea(linea, ahora), fardos, bolsas, peso,
                completa, linea["color_actual"], linea["lote_film"],
                # fardo -> lote de bale; caja y bin -> lote de caja
                linea["lote_bale"] if p["unidad"] == "fardo" else "",
                linea["lote_caja"] if p["unidad"] in ("caja", "bin") else "",
                linea["operador_produccion"], montacarguista,
                linea["supervisor"], linea["estibadores"], comentarios.strip()[:500],
                montacarguista or "Montacargas", sello,
                linea["operador_fin_linea"] if p["unidad"] == "tote" else "",
            ),
        )
        tarima = _formatear(
            con.execute(_SELECT_TARIMA + " WHERE t.folio = %s", (folio,)).fetchone()
        )
        if sheets.activo():
            con.execute(
                "INSERT INTO sheets_pendientes (mensaje) VALUES (%s)",
                (Jsonb({"accion": "agregar", "tarima": _para_hoja(tarima)}),),
            )
    return tarima


# Datos que se pueden corregir y su nombre para el historial
CAMPOS_CORREGIBLES = {
    "lote": "Lote", "color": "Color", "lote_film": "Bag film", "lote_bale": "Bale",
    "lote_caja": "Caja", "fardos": "Fardos", "sello": "Seal No.",
}


def corregir_tarimas(folios, cambios, motivo, usuario=""):
    """Corrige datos de una o varias tarimas sin cambiar su número.

    `cambios` = {campo: valor nuevo}; los campos vacíos no se tocan.
    Si cambian los fardos se recalculan bolsas, libras y si va completa.
    Cada cambio queda en la tabla `correcciones` y en el resumen de la tarima.
    Regresa las tarimas corregidas, ya formateadas, para reimprimir su etiqueta.
    """
    cambios = {c: str(v).strip() for c, v in cambios.items() if c in CAMPOS_CORREGIBLES and str(v).strip()}
    motivo = motivo.strip()
    if not folios:
        raise ErrorRegistro("No se eligió ninguna tarima")
    if not cambios:
        raise ErrorRegistro("Escribe al menos un dato correcto")
    if not motivo:
        raise ErrorRegistro("Escribe el motivo de la corrección")
    if "fardos" in cambios and not cambios["fardos"].isdigit():
        raise ErrorRegistro("Los fardos deben ser un número")

    ahora = datetime.now().replace(microsecond=0)
    corregidas = []
    with db.conectar() as con:
        filas = con.execute(
            """SELECT t.*, p.bolsas_por_fardo, p.libras_por_bolsa, p.fardos_por_tarima, p.unidad
               FROM tarimas t JOIN presentaciones p ON p.id = t.presentacion_id
               WHERE t.folio = ANY(%s) AND t.estado = 'OK'
               ORDER BY t.id FOR UPDATE OF t""",
            (list(folios),),
        ).fetchall()
        if len(filas) != len(set(folios)):
            raise ErrorRegistro("Alguna tarima no existe o está anulada")

        for t in filas:
            nuevos, notas = {}, []
            es_bin = t["unidad"] == "bin"
            for campo, valor in cambios.items():
                if campo == "fardos":
                    valor = int(valor)
                    if t["unidad"] == "tote":
                        # En el tote la cantidad que se corrige es el peso
                        campo = "libras"
                        if not 1 <= valor <= t["libras_por_bolsa"] * 2:
                            raise ErrorRegistro("Peso del tote no válido")
                    elif es_bin:
                        # En el bin la cantidad que se corrige son las bolsas
                        campo = "bolsas"
                        if not 1 <= valor <= t["bolsas_por_fardo"]:
                            raise ErrorRegistro(
                                f"Las bolsas del bin {t['presentacion']} van de 1 a {t['bolsas_por_fardo']}")
                    elif not 1 <= valor <= t["fardos_por_tarima"]:
                        raise ErrorRegistro(
                            f"Los fardos de {t['presentacion']} van de 1 a {t['fardos_por_tarima']}")
                antes = numero_limpio(t[campo]) if campo == "libras" else t[campo]
                if str(antes) == str(valor):
                    continue
                nuevos[campo] = valor
                nombre = {"bolsas": "Bolsas", "libras": "Peso"}.get(campo) or CAMPOS_CORREGIBLES[campo]
                notas.append(f"{nombre} {antes or '—'} → {valor}")
                con.execute(
                    """INSERT INTO correcciones (tarima_id, campo, antes, despues, motivo, fecha_hora, usuario)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (t["id"], campo, str(antes), str(valor), motivo, ahora, usuario),
                )
            if not nuevos:
                continue
            if "libras" in nuevos:
                nuevos["completa"] = nuevos["libras"] >= t["libras_por_bolsa"]
            elif "fardos" in nuevos:
                nuevos["bolsas"] = nuevos["fardos"] * t["bolsas_por_fardo"]
                nuevos["libras"] = nuevos["bolsas"] * t["libras_por_bolsa"]
                nuevos["completa"] = nuevos["fardos"] == t["fardos_por_tarima"]
            elif "bolsas" in nuevos:
                nuevos["libras"] = nuevos["bolsas"] * t["libras_por_bolsa"]
                nuevos["completa"] = nuevos["bolsas"] == t["bolsas_por_fardo"]
            nota = f"{ahora:%Y-%m-%d %H:%M}: {', '.join(notas)} ({motivo})"
            nuevos["correcciones"] = f"{t['correcciones']} | {nota}" if t["correcciones"] else nota
            columnas = ", ".join(f"{c} = %s" for c in nuevos)
            con.execute(f"UPDATE tarimas SET {columnas} WHERE id = %s", (*nuevos.values(), t["id"]))

            tarima = _formatear(
                con.execute(_SELECT_TARIMA + " WHERE t.id = %s", (t["id"],)).fetchone()
            )
            corregidas.append(tarima)
            if sheets.activo():
                con.execute(
                    "INSERT INTO sheets_pendientes (mensaje) VALUES (%s)",
                    (Jsonb({"accion": "actualizar", "tarima": _para_hoja(tarima)}),),
                )
    return corregidas


def ultima_reciente(codigo_linea, segundos=60, presentacion_id=None):
    """Si en la línea se registró una tarima hace menos de `segundos`, regresa su número
    y hace cuántos segundos fue. Sirve para avisar en la tablet de una posible repetida."""
    with db.conectar() as con:
        fila = con.execute(
            """SELECT t.numero_pallet, extract(epoch FROM (now()::timestamp - t.fecha_hora)) AS hace
               FROM tarimas t JOIN lineas l ON l.id = t.linea_id
               WHERE l.codigo = %s AND t.estado = 'OK' AND (%s::int IS NULL OR t.presentacion_id = %s)
               ORDER BY t.id DESC LIMIT 1""",
            (codigo_linea, presentacion_id, presentacion_id),
        ).fetchone()
    if fila and 0 <= fila["hace"] < segundos:
        return {"numero_pallet": fila["numero_pallet"], "segundos": int(fila["hace"])}
    return None


def buscar_tarima(folio):
    with db.conectar() as con:
        fila = con.execute(_SELECT_TARIMA + " WHERE t.folio = %s", (folio,)).fetchone()
    return _formatear(fila) if fila else None


def impresora_de_tarima(folio):
    with db.conectar() as con:
        fila = con.execute(
            """SELECT l.impresora_ip FROM tarimas t JOIN lineas l ON l.id = t.linea_id
               WHERE t.folio = %s""",
            (folio,),
        ).fetchone()
    return fila["impresora_ip"] if fila else None


def anular_tarima(folio):
    """Marca la tarima como ANULADA (no se borra, para no perder el folio)."""
    with db.conectar() as con:
        cambio = con.execute(
            """UPDATE tarimas SET estado = 'ANULADA', anulada_en = now()
               WHERE folio = %s AND estado = 'OK'""",
            (folio,),
        ).rowcount
        if cambio and sheets.activo():
            tarima = _formatear(con.execute(_SELECT_TARIMA + " WHERE t.folio = %s", (folio,)).fetchone())
            con.execute(
                "INSERT INTO sheets_pendientes (mensaje) VALUES (%s)",
                (Jsonb({"accion": "anular", "folio": folio, "tarima": _para_hoja(tarima)}),),
            )
    return cambio > 0


def ultimas(linea_id=None, cantidad=30):
    filtro, params = ("WHERE t.linea_id = %s", (linea_id,)) if linea_id else ("", ())
    with db.conectar() as con:
        filas = con.execute(
            _SELECT_TARIMA + f" {filtro} ORDER BY t.fecha_hora DESC, t.id DESC LIMIT %s",
            params + (cantidad,),
        ).fetchall()
    return [_formatear(f) for f in filas]


def resumen_turno():
    """Totales del turno en curso por línea: {linea_id: {...}} y el número de turno."""
    ahora = datetime.now()
    with db.conectar() as con:
        filas = con.execute(
            """SELECT linea_id, count(*) AS tarimas, sum(fardos) AS fardos, sum(libras) AS libras
               FROM tarimas WHERE estado = 'OK' AND fecha_hora >= %s
               GROUP BY linea_id""",
            (inicio_turno(ahora),),
        ).fetchall()
    por_linea = {
        f["linea_id"]: {
            "tarimas": f["tarimas"],
            "fardos": int(f["fardos"]),
            "libras": numero_limpio(f["libras"]),
        }
        for f in filas
    }
    return turno_actual(ahora), por_linea


def lineas_de_persona(puesto, nombre):
    """Códigos de las líneas que el supervisor le asignó a esta persona en el turno que corre."""
    nombre = " ".join(str(nombre or "").split()).lower()
    if not nombre:
        return []
    clave = clave_turno()
    mias = []
    for l in lineas():
        if l["asignado_turno"] != clave or not l["presentacion_activa_id"]:
            continue
        if puesto == "operador":
            nombres = (l["operador_produccion"], l["operador_fin_linea"])
        else:
            nombres = (l["montacarguista_asignado"],)
        if any(" ".join(str(n or "").split()).lower() == nombre for n in nombres):
            mias.append(l["codigo"])
    return mias


def avance_meta(linea, presentacion, hechas, asignada=True):
    """Cumplimiento de la meta del turno de una línea: {meta, pct, unidad_meta}."""
    meta = linea["meta_turno"] if asignada and presentacion else 0
    unidad = "totes" if presentacion and presentacion["unidad"] == "tote" else "tarimas"
    return {"meta": meta, "pct": round(100 * hechas / meta) if meta else None, "unidad_meta": unidad}


def tarimas_del_turno(linea_id, presentacion_id=None):
    """Tarimas buenas de la línea en el turno que corre (solo de un producto, si se indica)."""
    filtro = " AND presentacion_id = %s" if presentacion_id else ""
    with db.conectar() as con:
        return con.execute(
            "SELECT count(*) AS n FROM tarimas WHERE linea_id = %s AND estado = 'OK' AND fecha_hora >= %s" + filtro,
            (linea_id, inicio_turno(datetime.now()), *([presentacion_id] if presentacion_id else [])),
        ).fetchone()["n"]


def tablero_turno(minutos_sin_tarima=30):
    """Vista del supervisor: cómo está cada línea y qué montacargas están activos."""
    import checklists  # aquí para no hacer importación circular

    ahora = datetime.now()
    desde = inicio_turno(ahora)
    clave = clave_turno(ahora)
    with db.conectar() as con:
        por_linea = {
            f["linea_id"]: f for f in con.execute(
                """SELECT linea_id, count(*) AS tarimas, sum(libras) AS libras, max(fecha_hora) AS ultima,
                          (array_agg(montacarguista ORDER BY fecha_hora DESC))[1] AS montacarguista
                   FROM tarimas WHERE estado = 'OK' AND fecha_hora >= %s GROUP BY linea_id""",
                (desde,),
            ).fetchall()
        }
        # La meta cuenta solo el producto asignado (los bins de fardos rotos van aparte)
        por_producto = {
            (f["linea_id"], f["presentacion_id"]): f["n"] for f in con.execute(
                """SELECT linea_id, presentacion_id, count(*) AS n FROM tarimas
                   WHERE estado = 'OK' AND fecha_hora >= %s GROUP BY linea_id, presentacion_id""",
                (desde,),
            ).fetchall()
        }
        por_mc = {
            f["persona"].lower(): f for f in con.execute(
                """SELECT montacarguista AS persona, count(*) AS tarimas, max(fecha_hora) AS ultima,
                          (array_agg(l.nombre ORDER BY t.fecha_hora DESC))[1] AS linea
                   FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                   WHERE t.estado = 'OK' AND t.fecha_hora >= %s AND montacarguista <> ''
                   GROUP BY montacarguista""",
                (desde,),
            ).fetchall()
        }
        presentaciones_por_id = {p["id"]: p for p in con.execute("SELECT * FROM presentaciones").fetchall()}

    def minutos(momento):
        return int((ahora - momento).total_seconds() // 60) if momento else None

    lineas_estado = []
    for l in lineas():
        datos = por_linea.get(l["id"])
        presentacion = presentaciones_por_id.get(l["presentacion_activa_id"])
        estado_ck = checklists.estado_linea(l["id"], ahora)["estado"]
        asignada = l["asignado_turno"] == clave
        hace = minutos(datos["ultima"]) if datos else None
        if not asignada:
            estado, texto = "sin", "Sin asignar"
        elif estado_ck == "cerrada":
            estado, texto = "cerrada", "Cerrada"
        elif estado_ck == "sin_arranque":
            estado, texto = "esp", "Esperando al operador"
        elif not (l["color_actual"] or "").strip():
            estado, texto = "esp", "Falta el color"
        elif hace is not None and hace >= minutos_sin_tarima:
            estado, texto = "alerta", f"Sin tarimas hace {hace} min"
        elif hace is None and minutos(desde) >= minutos_sin_tarima:
            estado, texto = "alerta", "Sin tarimas aún"
        else:
            estado, texto = "ok", "Operando"
        lineas_estado.append({
            "codigo": l["codigo"], "nombre": l["nombre"], "estado": estado, "texto": texto,
            "producto": (presentacion["nombre"] if presentacion and asignada else ""),
            "operador": l["operador_produccion"] if asignada else "",
            "tarimas": datos["tarimas"] if datos else 0,
            "libras": numero_limpio(datos["libras"]) if datos else 0,
            "ultima": datos["ultima"].strftime("%H:%M") if datos else "",
            "hace": hace,
            "montacarguista": (l["montacarguista_asignado"] if asignada and l["montacarguista_asignado"]
                               else (datos["montacarguista"] if datos else "")),
            "hechas_meta": por_producto.get((l["id"], l["presentacion_activa_id"]), 0),
            **avance_meta(l, presentacion, por_producto.get((l["id"], l["presentacion_activa_id"]), 0), asignada),
        })

    montacargas = []
    for nombre in checklists.personas_activas("montacargas", ahora):
        datos = por_mc.get(nombre.lower())
        hace = minutos(datos["ultima"]) if datos else None
        montacargas.append({
            "nombre": nombre,
            "tarimas": datos["tarimas"] if datos else 0,
            "linea": datos["linea"] if datos else "",
            "ultima": datos["ultima"].strftime("%H:%M") if datos else "",
            "hace": hace,
            "inactivo": hace is None or hace >= minutos_sin_tarima,
        })
    return {
        "turno": turno_actual(ahora),
        "hora": ahora.strftime("%H:%M"),
        "lineas": lineas_estado,
        "montacargas": montacargas,
        "supervisores": checklists.personas_activas("supervisor", ahora),
        "operando": sum(1 for x in lineas_estado if x["estado"] in ("ok", "alerta")),
        "meta": sum(x["meta"] for x in lineas_estado),
        "meta_hecho": sum(x["hechas_meta"] for x in lineas_estado if x["meta"]),
        "meta_pct": (round(100 * sum(x["tarimas"] for x in lineas_estado if x["meta"])
                           / sum(x["meta"] for x in lineas_estado))
                     if any(x["meta"] for x in lineas_estado) else None),
        "tarimas": sum(x["tarimas"] for x in lineas_estado),
        "libras": numero_limpio(sum(x["libras"] for x in lineas_estado)),
    }


# --- Resumen por turno -------------------------------------------------------

LB_TON_METRICA = 2204.62   # libras en una tonelada métrica

ENCABEZADOS_TURNO = [
    ("fecha", "Fecha"), ("turno", "Turno"), ("linea", "Línea"), ("tarimas", "Tarimas"),
    ("incompletas", "Tarimas incompletas"), ("fardos", "Fardos o cajas"), ("libras", "Libras"),
    ("ton_metricas", "Toneladas métricas"),
    ("anuladas", "Tarimas anuladas"),
]


def resumen_por_turno(desde, hasta, linea_codigo=None):
    """Tarimas y toneladas de cada turno (por el día en que empezó el turno).
    Las anuladas no cuentan en las cantidades; se reportan aparte."""
    filtro = "WHERE t.fecha_turno >= %s AND t.fecha_turno <= %s"
    params = [desde, hasta]
    if linea_codigo:
        filtro += " AND l.codigo = %s"
        params.append(linea_codigo)
    with db.conectar() as con:
        filas = con.execute(
            f"""SELECT t.fecha_turno, t.turno, l.nombre AS linea,
                       count(*) FILTER (WHERE t.estado = 'OK') AS tarimas,
                       count(*) FILTER (WHERE t.estado = 'OK' AND NOT t.completa) AS incompletas,
                       coalesce(sum(t.fardos) FILTER (WHERE t.estado = 'OK' AND pr.unidad NOT IN ('bin', 'bolsa', 'tote')), 0) AS fardos,
                       coalesce(sum(t.libras) FILTER (WHERE t.estado = 'OK'), 0) AS libras,
                       count(*) FILTER (WHERE t.estado = 'ANULADA') AS anuladas
                FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                JOIN presentaciones pr ON pr.id = t.presentacion_id
                {filtro}
                GROUP BY t.fecha_turno, t.turno, l.nombre
                ORDER BY t.fecha_turno DESC, t.turno DESC, l.nombre""",
            params,
        ).fetchall()
    resultado = []
    for f in filas:
        libras = numero_limpio(f["libras"])
        resultado.append({
            "fecha": f["fecha_turno"].strftime("%Y-%m-%d"), "turno": f["turno"], "linea": f["linea"],
            "tarimas": f["tarimas"], "incompletas": f["incompletas"], "fardos": int(f["fardos"]),
            "libras": libras,
            "ton_metricas": round(float(libras) / LB_TON_METRICA, 2),
            "anuladas": f["anuladas"],
        })
    return resultado


# --- Excel --------------------------------------------------------------------

def exportar_excel(desde, hasta, linea_codigo=None):
    """Regresa un archivo Excel (en memoria) con las tarimas del rango de fechas."""
    filtro = "WHERE t.fecha_hora >= %s AND t.fecha_hora < %s"
    params = [desde, hasta + timedelta(days=1)]
    if linea_codigo:
        filtro += " AND l.codigo = %s"
        params.append(linea_codigo)

    with db.conectar() as con:
        filas = con.execute(
            _SELECT_TARIMA + f" {filtro} ORDER BY t.fecha_hora, t.id", params
        ).fetchall()

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Tarimas"
    hoja.append([titulo for _, titulo in ENCABEZADOS])
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")

    rojo = PatternFill("solid", fgColor="F8CBAD")
    for fila in filas:
        t = _formatear(fila)
        hoja.append([t[c] for c in COLUMNAS])
        if t["estado"] == "ANULADA":
            for celda in hoja[hoja.max_row]:
                celda.fill = rojo

    for columna in hoja.columns:
        letra = columna[0].column_letter
        largo = max(len(str(c.value or "")) for c in columna)
        hoja.column_dimensions[letra].width = min(max(10, largo + 2), 45)
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = hoja.dimensions

    # Segunda hoja: tarimas y toneladas por turno
    turnos = libro.create_sheet("Resumen por turno")
    turnos.append([titulo for _, titulo in ENCABEZADOS_TURNO])
    for celda in turnos[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
    for r in resumen_por_turno(desde.date(), hasta.date(), linea_codigo):
        turnos.append([r[c] for c, _ in ENCABEZADOS_TURNO])
    for columna in turnos.columns:
        largo = max(len(str(c.value or "")) for c in columna)
        turnos.column_dimensions[columna[0].column_letter].width = min(max(10, largo + 2), 32)
    turnos.freeze_panes = "A2"

    # Tercera hoja: checklists de arranque y cierre del periodo
    import checklists
    hoja_ck = libro.create_sheet("Checklists")
    hoja_ck.append(["Fecha turno", "Turno", "Hora", "Puesto", "Checklist", "Línea", "Persona",
                    "Puntos con falla", "Fallas", "Motivo (meta)", "Comentarios"])
    for celda in hoja_ck[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
    for c in checklists.del_periodo(desde.date(), hasta.date()):
        hoja_ck.append([c["fecha_turno"].isoformat(), c["turno"], c["fecha_hora"].strftime("%H:%M"),
                        c["puesto"], c["nombre_tipo"], c["linea"] or "", c["persona"],
                        c["con_fallas"], c["fallas"], c["motivo"], c["comentarios"]])
        if c["con_fallas"]:
            for celda in hoja_ck[hoja_ck.max_row]:
                celda.fill = rojo
    for columna in hoja_ck.columns:
        largo = max(len(str(c.value or "")) for c in columna)
        hoja_ck.column_dimensions[columna[0].column_letter].width = min(max(10, largo + 2), 60)
    hoja_ck.freeze_panes = "A2"

    archivo = io.BytesIO()
    libro.save(archivo)
    archivo.seek(0)
    return archivo


# --- Reiniciar para otra prueba -------------------------------------------------

def conteo_datos():
    """Cuánto hay que se borraría al reiniciar (para mostrarlo antes de confirmar)."""
    with db.conectar() as con:
        return {
            "tarimas": con.execute("SELECT count(*) AS n FROM tarimas").fetchone()["n"],
            "checklists": con.execute("SELECT count(*) AS n FROM checklists").fetchone()["n"],
            "accesos": con.execute("SELECT count(*) AS n FROM accesos").fetchone()["n"],
        }


def reiniciar_pruebas():
    """Borra lo capturado en las pruebas: tarimas, correcciones, checklists, bitácora de
    entradas y lo que tenía cada línea (asignación, color, lotes, consecutivo de folios).
    NO borra: personal y sus usuarios, productos, líneas, impresoras, checklists (puntos),
    ni la configuración del laboratorio."""
    with db.conectar() as con:
        con.execute("""TRUNCATE checklist_respuestas, checklists, correcciones, sheets_pendientes,
                                tarimas, accesos RESTART IDENTITY""")
        con.execute("""UPDATE lineas SET ultimo_folio = 0, lote_actual = '', color_actual = '',
                              color_origen = '', lote_film = '', lote_bale = '', lote_caja = '',
                              operador_produccion = '', supervisor = '', estibadores = '',
                              operador_fin_linea = '', asignado_turno = '', lote_manual_dia = '',
                              presentacion_activa_id = NULL""")
        # Que el color del laboratorio se vuelva a poner en la siguiente consulta
        con.execute("DELETE FROM ajustes WHERE clave = 'lab_ultima'")


# --- Consulta de tarimas (supervisor) ------------------------------------------

def consultar_tarimas(fecha, turno=None, linea_codigo=None, texto="", limite=2000):
    """Tarimas de un día de producción, opcionalmente de un turno y una línea.
    `texto` busca en folio, lote, producto, número de pallet o nombres."""
    condiciones, params = ["t.fecha_turno = %s"], [fecha]
    if turno:
        condiciones.append("t.turno = %s")
        params.append(int(turno))
    if linea_codigo:
        condiciones.append("l.codigo = %s")
        params.append(linea_codigo)
    if texto:
        condiciones.append("""(t.folio ILIKE %s OR t.lote ILIKE %s OR t.codigo_sap ILIKE %s
                               OR t.descripcion ILIKE %s OR t.presentacion ILIKE %s
                               OR t.numero_pallet::text = %s OR t.montacarguista ILIKE %s
                               OR t.operador_produccion ILIKE %s)""")
        like = f"%{texto}%"
        params += [like, like, like, like, like, texto, like, like]
    with db.conectar() as con:
        filas = con.execute(
            _SELECT_TARIMA + " WHERE " + " AND ".join(condiciones)
            + " ORDER BY t.fecha_hora DESC, t.id DESC LIMIT %s",
            params + [limite],
        ).fetchall()
    tarimas = [_formatear(f) for f in filas]
    ok = [t for t in tarimas if t["estado"] == "OK"]
    totales = {
        "tarimas": len(ok),
        "fardos": sum(int(t["fardos"] or 0) for t in ok if t.get("unidad") in ("fardo", "caja")),
        "bolsas": sum(int(t["bolsas"] or 0) for t in ok if t.get("unidad") in ("bolsa", "bin")),
        "libras": sum(int(t["libras"] or 0) for t in ok),
        "incompletas": sum(1 for t in ok if t["completa"] == "NO"),
        "anuladas": len(tarimas) - len(ok),
        "corregidas": sum(1 for t in ok if t.get("correcciones")),
    }
    return tarimas, totales


# --- Gráficas (supervisor y jefe de planta) ----------------------------------------

def datos_graficas(dias=14, linea_codigo=None):
    """Todo lo que necesita la página de gráficas, ya agrupado.
    Toneladas métricas; las anuladas no cuentan en la producción."""
    hoy = dia_produccion(datetime.now())
    desde = hoy - timedelta(days=dias - 1)
    filtro, params = "t.fecha_turno BETWEEN %s AND %s", [desde, hoy]
    if linea_codigo:
        filtro += " AND l.codigo = %s"
        params.append(linea_codigo)
    ton = f"coalesce(sum(t.libras) FILTER (WHERE t.estado = 'OK'), 0) / {LB_TON_METRICA}"
    with db.conectar() as con:
        lineas = [dict(nombre=l["nombre"], codigo=l["codigo"]) for l in con.execute(
            "SELECT nombre, codigo FROM lineas WHERE activa ORDER BY codigo").fetchall()
            if not linea_codigo or l["codigo"] == linea_codigo]
        por_dia = con.execute(
            f"""SELECT t.fecha_turno AS dia, l.codigo, {ton} AS ton,
                       count(*) FILTER (WHERE t.estado = 'OK') AS tarimas
                FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                WHERE {filtro} GROUP BY 1, 2""", params).fetchall()
        por_turno = con.execute(
            f"""SELECT t.turno, {ton} AS ton, count(*) FILTER (WHERE t.estado = 'OK') AS tarimas,
                       count(DISTINCT t.fecha_turno) AS dias
                FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                WHERE {filtro} GROUP BY 1 ORDER BY 1""", params).fetchall()
        por_hora = con.execute(
            f"""SELECT extract(hour FROM t.fecha_hora)::int AS hora, l.codigo,
                       count(*) FILTER (WHERE t.estado = 'OK') AS tarimas
                FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                WHERE t.fecha_turno = %s {"AND l.codigo = %s" if linea_codigo else ""}
                GROUP BY 1, 2""", [hoy] + ([linea_codigo] if linea_codigo else [])).fetchall()
        productos = con.execute(
            f"""SELECT t.presentacion AS nombre, {ton} AS ton,
                       count(*) FILTER (WHERE t.estado = 'OK') AS tarimas
                FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                WHERE {filtro} GROUP BY 1 HAVING count(*) FILTER (WHERE t.estado = 'OK') > 0
                ORDER BY 2 DESC""", params).fetchall()
        calidad = con.execute(
            f"""SELECT l.codigo, l.nombre,
                       count(*) FILTER (WHERE t.estado = 'OK') AS ok,
                       count(*) FILTER (WHERE t.estado = 'OK' AND NOT t.completa) AS incompletas,
                       count(*) FILTER (WHERE t.correcciones <> '') AS corregidas,
                       count(*) FILTER (WHERE t.estado = 'ANULADA') AS anuladas
                FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                WHERE {filtro} GROUP BY 1, 2 ORDER BY 1""", params).fetchall()
        fallas = con.execute(
            f"""SELECT r.texto, count(*) AS veces
                FROM checklist_respuestas r JOIN checklists c ON c.id = r.checklist_id
                LEFT JOIN lineas l ON l.id = c.linea_id
                WHERE NOT r.ok AND c.fecha_turno BETWEEN %s AND %s
                {"AND l.codigo = %s" if linea_codigo else ""}
                GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 8""", params).fetchall()

    dias_lista = [desde + timedelta(days=i) for i in range(dias)]
    tabla = {(f["dia"], f["codigo"]): f for f in por_dia}
    series_dia = [{"codigo": l["codigo"], "nombre": l["nombre"],
                   "ton": [round(float(tabla[(d, l["codigo"])]["ton"]), 2) if (d, l["codigo"]) in tabla else 0
                           for d in dias_lista]} for l in lineas]
    total_dia = [round(sum(s["ton"][i] for s in series_dia), 2) for i in range(dias)]
    tarimas_dia = {d: sum(f["tarimas"] for f in por_dia if f["dia"] == d) for d in dias_lista}

    inicio_t1 = next((ini for n, ini, _f in config.TURNOS if n == 1), 6)
    horas = [(inicio_t1 + i) % 24 for i in range(24)]
    ahora = datetime.now()
    transcurridas = (ahora.hour - inicio_t1) % 24 + 1   # solo hasta la hora actual
    horas = horas[:transcurridas]
    th = {(f["hora"], f["codigo"]): f["tarimas"] for f in por_hora}
    series_hora = [{"codigo": l["codigo"], "nombre": l["nombre"],
                    "tarimas": [th.get((h, l["codigo"]), 0) for h in horas]} for l in lineas]

    # Mezcla de productos: los 7 principales y el resto en «Otros»
    prods = [{"nombre": p["nombre"], "ton": round(float(p["ton"]), 2), "tarimas": p["tarimas"]} for p in productos]
    if len(prods) > 8:
        resto = prods[7:]
        prods = prods[:7] + [{"nombre": f"Otros ({len(resto)})", "ton": round(sum(p["ton"] for p in resto), 2),
                              "tarimas": sum(p["tarimas"] for p in resto)}]

    ayer = hoy - timedelta(days=1)
    con_produccion = [t for t in total_dia if t > 0]
    mejor_i = max(range(dias), key=lambda i: total_dia[i]) if con_produccion else None
    return {
        "hoy": hoy.isoformat(), "dias": dias, "linea": linea_codigo or "",
        "lineas": lineas,
        "etiquetas_dia": [d.strftime("%d/%m") for d in dias_lista],
        "fechas_dia": [d.isoformat() for d in dias_lista],
        "series_dia": series_dia, "total_dia": total_dia,
        "kpi": {
            "ton_hoy": total_dia[-1], "ton_ayer": total_dia[-2] if dias > 1 else 0,
            "tarimas_hoy": tarimas_dia[hoy], "tarimas_ayer": tarimas_dia.get(ayer, 0),
            "promedio": round(sum(con_produccion) / len(con_produccion), 1) if con_produccion else 0,
            "dias_con_produccion": len(con_produccion),
            "total": round(sum(total_dia), 1),
            "mejor_dia": dias_lista[mejor_i].strftime("%d/%m") if mejor_i is not None else "—",
            "mejor_ton": total_dia[mejor_i] if mejor_i is not None else 0,
        },
        "turnos": [{"turno": f["turno"], "ton": round(float(f["ton"]), 1), "tarimas": f["tarimas"],
                    "promedio": round(float(f["ton"]) / f["dias"], 1) if f["dias"] else 0} for f in por_turno],
        "etiquetas_hora": [f"{h}:00" for h in horas], "series_hora": series_hora,
        "productos": prods,
        "calidad": [dict(f) for f in calidad],
        "fallas": [dict(f) for f in fallas],
    }


def mandar_dia_a_hoja(fecha):
    """Pone en la cola de Google Sheets todas las tarimas de un día de producción
    (sirve para llenar la hoja de prueba). El script no repite una tarima que ya tiene."""
    with db.conectar() as con:
        filas = con.execute(_SELECT_TARIMA + " WHERE t.fecha_turno = %s ORDER BY t.fecha_hora, t.id",
                            (fecha,)).fetchall()
        for f in filas:
            t = _formatear(f)
            con.execute("INSERT INTO sheets_pendientes (mensaje) VALUES (%s)",
                        (Jsonb({"accion": "actualizar" if t["estado"] == "OK" else "anular",
                                "folio": t["folio"], "tarima": _para_hoja(t)}),))
    return len(filas)


def productos_para_hoja():
    """Productos activos con su código SAP y las líneas donde se corren (para «Probar»)."""
    with db.conectar() as con:
        filas = con.execute(
            """SELECT p.codigo_sap, p.nombre, p.descripcion,
                      coalesce(string_agg(l.codigo, ',' ORDER BY l.codigo), '') AS lineas
               FROM presentaciones p
               LEFT JOIN linea_presentacion lp ON lp.presentacion_id = p.id
               LEFT JOIN lineas l ON l.id = lp.linea_id
               WHERE p.activa GROUP BY p.id ORDER BY p.nombre""").fetchall()
    return [{"sap": f["codigo_sap"], "nombre": f["nombre"], "descripcion": f["descripcion"],
             "lineas": f["lineas"]} for f in filas]


def nombres_por_turno(rol, turno):
    """Para las listas del supervisor: (los de ese turno o sin turno fijo, los de otros turnos)."""
    del_turno, otros = [], []
    for p in personas(rol):
        (del_turno if p["turno"] in (None, turno) else otros).append(p["nombre"])
    return sorted(del_turno, key=str.lower), sorted(otros, key=str.lower)


# --- Cierres: resumen del turno para el SAP y tarimas que completa el siguiente turno ---

LB_A_TON = 0.45359237 / 1000  # libras -> toneladas métricas

MOTIVOS_META = [
    "Paro mecánico o eléctrico",
    "Falta de material de empaque",
    "Falta de azúcar (silo bajo)",
    "Cambio de producto o ajustes",
    "Limpieza o sanitización",
    "Falta de personal",
    "Calidad (fuera de peso, producto retenido)",
    "Arranque tardío",
    "Otro",
]


def _horas_turno(fecha_turno, turno, ahora=None):
    """Horas que lleva el turno (8 si ya terminó)."""
    ahora = ahora or datetime.now()
    inicio = next(i for n, i, _f in config.TURNOS if n == turno)
    comienzo = datetime.combine(fecha_turno, datetime.min.time()).replace(hour=inicio)
    horas = (ahora - comienzo).total_seconds() / 3600
    return max(min(horas, 8), 0.25)


def resumen_cierre(fecha_turno=None, turno=None, linea_id=None):
    """Producción del turno por línea y producto, con los números para el SAP.

    paquetes = fardos, cajas, bolsas de 50/25, bins o totes (lo que se sube como entrada);
    toneladas = toneladas métricas (lo que se sube como salida).
    Si una tarima incompleta la terminó el siguiente turno, a cada turno le toca lo suyo.
    """
    import checklists
    ahora = datetime.now()
    if fecha_turno is None:
        fecha_turno, turno = inicio_turno(ahora).date(), turno_actual(ahora)
    filtro_linea = " AND t.linea_id = %s" if linea_id else ""
    extra = [linea_id] if linea_id else []
    with db.conectar() as con:
        propias = con.execute(
            f"""SELECT t.linea_id, t.presentacion_id, t.presentacion, t.codigo_sap, pr.unidad,
                       count(*) AS tarimas,
                       count(*) FILTER (WHERE NOT t.completa OR t.completada_por <> '') AS incompletas,
                       sum(t.fardos - t.fardos_complemento) AS paquetes,
                       sum(t.libras - t.libras_complemento) AS libras,
                       min(t.fecha_hora) AS primera, max(t.fecha_hora) AS ultima,
                       mode() WITHIN GROUP (ORDER BY t.operador_produccion) AS operador
                FROM tarimas t JOIN presentaciones pr ON pr.id = t.presentacion_id
                WHERE t.estado = 'OK' AND t.fecha_turno = %s AND t.turno = %s{filtro_linea}
                GROUP BY 1, 2, 3, 4, 5""",
            (fecha_turno, turno, *extra),
        ).fetchall()
        completadas = con.execute(
            f"""SELECT t.linea_id, t.presentacion_id, t.presentacion, t.codigo_sap, pr.unidad,
                       count(*) AS completadas, sum(t.fardos_complemento) AS paquetes,
                       sum(t.libras_complemento) AS libras
                FROM tarimas t JOIN presentaciones pr ON pr.id = t.presentacion_id
                WHERE t.estado = 'OK' AND t.completada_fecha_turno = %s AND t.completada_turno = %s{filtro_linea}
                GROUP BY 1, 2, 3, 4, 5""",
            (fecha_turno, turno, *extra),
        ).fetchall()
        pendientes = con.execute(
            f"""SELECT t.folio, t.linea_id, t.presentacion, t.numero_pallet, t.fardos, t.bolsas, pr.unidad,
                       pr.fardos_por_tarima, pr.bolsas_por_fardo
                FROM tarimas t JOIN presentaciones pr ON pr.id = t.presentacion_id
                WHERE t.estado = 'OK' AND NOT t.completa AND pr.unidad <> 'tote'
                  AND t.fecha_turno = %s AND t.turno = %s{filtro_linea}
                ORDER BY t.id""",
            (fecha_turno, turno, *extra),
        ).fetchall()
        motivos = {
            f["linea_id"]: f for f in con.execute(
                """SELECT DISTINCT ON (linea_id) linea_id, motivo, comentarios, persona, fecha_hora
                   FROM checklists WHERE rol = 'operador' AND tipo = 'cierre'
                     AND fecha_turno = %s AND turno = %s ORDER BY linea_id, id DESC""",
                (fecha_turno, turno),
            ).fetchall()
        }

    horas = _horas_turno(fecha_turno, turno, ahora)
    clave = f"{fecha_turno:%Y-%m-%d}-{turno}"
    es_actual = clave == clave_turno(ahora)
    por_linea = {}
    for l in lineas():
        if linea_id and l["id"] != linea_id:
            continue
        por_linea[l["id"]] = {
            "codigo": l["codigo"], "nombre": l["nombre"], "productos": {}, "pendientes": [],
            "operador": l["operador_produccion"] if es_actual and l["asignado_turno"] == clave else "",
            "meta": l["meta_turno"] if es_actual and l["asignado_turno"] == clave else 0,
            "presentacion_activa_id": l["presentacion_activa_id"],
            "cierre": None,
        }
    for f in propias + completadas:
        linea = por_linea.get(f["linea_id"])
        if linea is None:
            continue
        p = linea["productos"].setdefault(f["presentacion_id"], {
            "presentacion_id": f["presentacion_id"], "presentacion": f["presentacion"],
            "codigo_sap": f["codigo_sap"], "unidad": f["unidad"], "tarimas": 0, "incompletas": 0,
            "completadas": 0, "paquetes": 0, "libras": 0.0,
        })
        p["tarimas"] += f.get("tarimas") or 0
        p["incompletas"] += f.get("incompletas") or 0
        p["completadas"] += f.get("completadas") or 0
        p["paquetes"] += int(f["paquetes"] or 0)
        p["libras"] += float(f["libras"] or 0)
        if f.get("operador") and not linea["operador"]:
            linea["operador"] = f["operador"]
    for t in pendientes:
        if t["linea_id"] in por_linea:
            lleva, total = ((t["bolsas"], t["bolsas_por_fardo"]) if t["unidad"] == "bin"
                            else (t["fardos"], t["fardos_por_tarima"]))
            por_linea[t["linea_id"]]["pendientes"].append({
                "folio": t["folio"], "presentacion": t["presentacion"], "numero": t["numero_pallet"],
                "lleva": lleva, "total": total,
                "palabra": "bolsas" if t["unidad"] in ("bin", "bolsa") else "cajas" if t["unidad"] == "caja" else "fardos",
            })

    resultado, tot_lb, tot_tarimas = [], 0.0, 0
    for linea_id_, linea in por_linea.items():
        productos = sorted(linea["productos"].values(), key=lambda p: -p["tarimas"])
        for p in productos:
            p["libras"] = numero_limpio(round(p["libras"], 3))
            p["toneladas"] = round(float(p["libras"]) * LB_A_TON, 3)
        activo = linea["productos"].get(linea["presentacion_activa_id"])
        hechas = activo["tarimas"] if activo else 0
        tarimas = sum(p["tarimas"] for p in productos)
        libras = sum(float(p["libras"]) for p in productos)
        c = motivos.get(linea_id_)
        if not productos and not linea["meta"] and not c:
            continue
        tot_lb += libras
        tot_tarimas += tarimas
        resultado.append({
            "codigo": linea["codigo"], "nombre": linea["nombre"], "operador": linea["operador"],
            "productos": productos, "pendientes": linea["pendientes"],
            "tarimas": tarimas, "libras": numero_limpio(round(libras, 3)),
            "toneladas": round(libras * LB_A_TON, 3),
            "meta": linea["meta"], "hechas_meta": hechas,
            "pct": round(100 * hechas / linea["meta"]) if linea["meta"] else None,
            "por_hora": round(tarimas / horas, 1),
            "incompletas": sum(p["incompletas"] for p in productos),
            "cerrada": bool(c), "motivo": c["motivo"] if c else "",
            "comentarios": c["comentarios"] if c else "",
            "cerro": c["persona"] if c else "",
        })
    return {
        "fecha_turno": f"{fecha_turno:%Y-%m-%d}", "turno": turno, "horas": round(horas, 1),
        "lineas": resultado, "tarimas": tot_tarimas,
        "libras": numero_limpio(round(tot_lb, 3)), "toneladas": round(tot_lb * LB_A_TON, 3),
    }


def turno_anterior(momento=None):
    """(fecha_turno, turno) del turno que acaba de terminar."""
    momento = momento or datetime.now()
    return inicio_turno(inicio_turno(momento) - timedelta(minutes=1)).date(), turno_actual(
        inicio_turno(momento) - timedelta(minutes=1))


def por_completar(linea, presentacion):
    """Tarimas incompletas de turnos anteriores (últimos 2 días) de este producto en esta
    línea, que el turno que corre puede terminar de llenar."""
    if not presentacion or presentacion["unidad"] == "tote":
        return []
    desde = inicio_turno(datetime.now())
    with db.conectar() as con:
        filas = con.execute(
            """SELECT t.folio, t.numero_pallet, t.turno, t.fecha_turno, t.fardos, t.bolsas,
                      pr.unidad, pr.fardos_por_tarima, pr.bolsas_por_fardo, t.presentacion
               FROM tarimas t JOIN presentaciones pr ON pr.id = t.presentacion_id
               WHERE t.linea_id = %s AND t.presentacion_id = %s AND t.estado = 'OK'
                 AND NOT t.completa AND t.completada_por = ''
                 AND t.fecha_hora < %s AND t.fecha_hora >= %s
               ORDER BY t.id""",
            (linea["id"], presentacion["id"], desde, desde - timedelta(days=2)),
        ).fetchall()
    for t in filas:
        es_bin = t["unidad"] == "bin"
        t["lleva"] = t["bolsas"] if es_bin else t["fardos"]
        t["total"] = t["bolsas_por_fardo"] if es_bin else t["fardos_por_tarima"]
        t["palabra"] = "bolsas" if es_bin or t["unidad"] == "bolsa" else "cajas" if t["unidad"] == "caja" else "fardos"
    return filas


def completar_tarima(folio, persona):
    """El turno que corre termina de llenar una tarima incompleta de un turno anterior.

    La tarima conserva su folio, número y lote; queda completa y se reimprime.
    Lo que se agregó queda a nombre de este turno (para el SAP de cada turno).
    """
    import checklists
    ahora = datetime.now()
    with db.conectar() as con:
        t = con.execute(
            """SELECT t.*, pr.unidad, pr.fardos_por_tarima, pr.bolsas_por_fardo, l.codigo AS linea_codigo
               FROM tarimas t JOIN presentaciones pr ON pr.id = t.presentacion_id
               JOIN lineas l ON l.id = t.linea_id WHERE t.folio = %s""",
            (folio,),
        ).fetchone()
    if t is None or t["estado"] != "OK":
        raise ErrorRegistro("La tarima no existe o está anulada")
    if t["completa"] or t["completada_por"]:
        raise ErrorRegistro("Esa tarima ya está completa")
    if t["unidad"] == "tote":
        raise ErrorRegistro("Los totes no se completan")
    if t["fecha_hora"] >= inicio_turno(ahora):
        raise ErrorRegistro("Esa tarima es de este turno; corrígela desde Tarimas")
    linea = linea_por_codigo(t["linea_codigo"])
    if linea["presentacion_activa_id"] != t["presentacion_id"]:
        raise ErrorRegistro("La línea no está corriendo ese producto en este turno")
    with db.conectar() as con:
        activa = con.execute("SELECT * FROM presentaciones WHERE id = %s", (t["presentacion_id"],)).fetchone()
    faltan = faltantes_corrida(linea, activa)
    if faltan:
        raise ErrorRegistro("Todavía no se puede imprimir. Falta: " + "; ".join(faltan))
    if not checklists.persona_activa("montacargas", persona):
        raise ErrorRegistro("Falta el checklist de arranque del montacargas de este turno.")

    total = t["bolsas_por_fardo"] if t["unidad"] == "bin" else t["fardos_por_tarima"]
    turno = turno_actual(ahora)
    corregida = corregir_tarimas(
        [folio], {"fardos": str(total)},
        f"Completada en el turno {turno} por {persona}", usuario=persona,
    )[0]
    with db.conectar() as con:
        despues = con.execute("SELECT fardos, libras FROM tarimas WHERE folio = %s", (folio,)).fetchone()
        con.execute(
            """UPDATE tarimas SET completada_por = %s, completada_fecha_turno = %s, completada_turno = %s,
                      fardos_complemento = %s, libras_complemento = %s WHERE folio = %s""",
            (persona, inicio_turno(ahora).date(), turno,
             despues["fardos"] - t["fardos"], despues["libras"] - t["libras"], folio),
        )
    return corregida


# --- Desempeño por operador (KPIs) ---------------------------------------------

def _kpis_de(filas):
    """Suma un grupo de filas turno-línea-operador y saca sus KPIs."""
    tarimas = sum(f["tarimas"] for f in filas)
    libras = sum(f["libras"] for f in filas)
    horas = sum(f["horas"] for f in filas)
    meta = sum(f["meta"] for f in filas if f["meta"])
    hechas = sum(f["hechas_meta"] for f in filas if f["meta"])
    incompletas = sum(f["incompletas"] for f in filas)
    return {
        "turnos": len(filas),
        "tarimas": tarimas,
        "toneladas": round(libras * LB_A_TON, 2),
        "por_hora": round(tarimas / horas, 1) if horas else 0,
        "meta": meta, "hechas_meta": hechas,
        "pct": round(100 * hechas / meta) if meta else None,
        "turnos_con_meta": sum(1 for f in filas if f["meta"]),
        "incompletas": incompletas,
        "pct_incompletas": round(100 * incompletas / tarimas, 1) if tarimas else 0,
    }


def _filas_desempeno(desde, hasta, linea=None, turno=None):
    """Una fila por turno, línea y operador: tarimas, libras, horas y meta del cierre."""
    condiciones, params = ["t.estado = 'OK'", "t.fecha_turno BETWEEN %s AND %s"], [desde, hasta]
    if linea:
        condiciones.append("l.codigo = %s"); params.append(linea)
    if turno:
        condiciones.append("t.turno = %s"); params.append(turno)
    with db.conectar() as con:
        filas = con.execute(
            f"""SELECT t.fecha_turno, t.turno, t.linea_id, l.nombre AS linea, l.codigo,
                       coalesce(nullif(trim(t.operador_produccion), ''), 'Sin operador') AS operador,
                       count(*) AS tarimas, sum(t.libras - t.libras_complemento) AS libras,
                       count(*) FILTER (WHERE NOT t.completa OR t.completada_por <> '') AS incompletas
                FROM tarimas t JOIN lineas l ON l.id = t.linea_id
                WHERE {' AND '.join(condiciones)}
                GROUP BY 1, 2, 3, 4, 5, 6""",
            params,
        ).fetchall()
        cierres = {
            (c["fecha_turno"], c["turno"], c["linea_id"]): c for c in con.execute(
                """SELECT DISTINCT ON (fecha_turno, turno, linea_id) fecha_turno, turno, linea_id, motivo,
                          coalesce((resumen->'lineas'->0->>'meta')::int, 0) AS meta,
                          coalesce((resumen->'lineas'->0->>'hechas_meta')::int, 0) AS hechas_meta,
                          resumen->'lineas'->0->>'operador' AS operador
                   FROM checklists WHERE rol = 'operador' AND tipo = 'cierre'
                     AND fecha_turno BETWEEN %s AND %s
                   ORDER BY fecha_turno, turno, linea_id, id DESC""",
                (desde, hasta),
            ).fetchall()
        }
    ahora = datetime.now()
    # Si en un turno y línea trabajaron dos operadores, la meta va con el que hizo el cierre
    principal = {}
    for f in filas:
        k = (f["fecha_turno"], f["turno"], f["linea_id"])
        if k not in principal or f["tarimas"] > principal[k]["tarimas"]:
            principal[k] = f
    for f in filas:
        k = (f["fecha_turno"], f["turno"], f["linea_id"])
        c = cierres.get(k)
        dueno = c and c["operador"] and " ".join(c["operador"].split()).lower() == " ".join(f["operador"].split()).lower()
        lleva_meta = c and (dueno or (not (c and c["operador"]) and principal[k] is f))
        f["libras"] = float(f["libras"] or 0)
        f["horas"] = _horas_turno(f["fecha_turno"], f["turno"], ahora)
        f["meta"] = c["meta"] if lleva_meta else 0
        f["hechas_meta"] = c["hechas_meta"] if lleva_meta else 0
        f["motivo"] = c["motivo"] if lleva_meta else ""
    return filas


def datos_desempeno(dias=30, linea=None, turno=None, operador=None):
    """Todo lo de la pantalla de Desempeño: KPIs, ranking de operadores, tendencia y motivos."""
    from collections import Counter, defaultdict
    hoy = inicio_turno(datetime.now()).date()
    desde = hoy - timedelta(days=dias - 1)
    filas = _filas_desempeno(desde, hoy, linea, turno)
    antes = _filas_desempeno(desde - timedelta(days=dias), desde - timedelta(days=1), linea, turno)

    por_operador = defaultdict(list)
    for f in filas:
        por_operador[f["operador"]].append(f)
    ranking = []
    for nombre, grupo in por_operador.items():
        k = _kpis_de(grupo)
        motivos = Counter(f["motivo"] for f in grupo if f["motivo"])
        ranking.append({**k, "operador": nombre,
                        "lineas": sorted({f["linea"] for f in grupo}),
                        "motivo_top": motivos.most_common(1)[0][0] if motivos else ""})
    ranking.sort(key=lambda r: (r["pct"] is None, -(r["pct"] or 0), -r["toneladas"]))

    elegidas = [f for f in filas if not operador or f["operador"] == operador]
    por_dia = defaultdict(list)
    for f in elegidas:
        por_dia[f["fecha_turno"]].append(f)
    dias_lista = [desde + timedelta(days=i) for i in range(dias)]
    tendencia = []
    for d in dias_lista:
        k = _kpis_de(por_dia.get(d, []))
        tendencia.append({"dia": f"{d:%d/%m}", "pct": k["pct"], "toneladas": k["toneladas"], "tarimas": k["tarimas"]})

    motivos = Counter(f["motivo"] for f in elegidas if f["motivo"])
    return {
        "dias": dias, "desde": f"{desde:%d/%m/%Y}", "hasta": f"{hoy:%d/%m/%Y}",
        "kpi": _kpis_de(elegidas),
        "kpi_antes": _kpis_de([f for f in antes if not operador or f["operador"] == operador]),
        "ranking": ranking,
        "tendencia": tendencia,
        "motivos": [{"motivo": m, "veces": n} for m, n in motivos.most_common()],
        "operador": operador or "",
        "ficha": next((r for r in ranking if r["operador"] == operador), None),
    }
