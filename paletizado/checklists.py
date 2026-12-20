"""
Checklists de arranque y cierre.

- Supervisor: arranque y cierre de turno (antes de asignar las líneas).
- Operador: arranque y cierre de línea. Sin arranque de línea en el turno, o después
  del cierre, la tablet del montacargas de esa línea no imprime.
- Montacargas: arranque y cierre (revisión del montacargas). Sin su arranque del
  turno, el montacarguista no puede imprimir etiquetas.
"""

from datetime import datetime

import db
from psycopg.types.json import Jsonb
import registro

PUESTOS = {
    "supervisor": "Supervisor",
    "operador": "Operador de línea",
    "montacargas": "Montacargas",
}
TIPOS = {
    "supervisor": {"arranque": "Arranque de turno", "cierre": "Cierre de turno"},
    "operador": {"arranque": "Arranque de línea", "cierre": "Cierre de línea"},
    "montacargas": {"arranque": "Arranque (revisión del montacargas)", "cierre": "Cierre del turno"},
}


class ErrorChecklist(Exception):
    pass


def _turno(momento=None):
    momento = momento or datetime.now()
    return registro.inicio_turno(momento).date(), registro.turno_actual(momento)


def nombre_tipo(rol, tipo):
    return TIPOS.get(rol, {}).get(tipo, tipo)


def puntos(rol=None, tipo=None, solo_activos=True):
    condiciones, params = [], []
    if rol:
        condiciones.append("rol = %s")
        params.append(rol)
    if tipo:
        condiciones.append("tipo = %s")
        params.append(tipo)
    if solo_activos:
        condiciones.append("activo")
    filtro = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
    with db.conectar() as con:
        return con.execute(
            f"SELECT * FROM checklist_puntos {filtro} ORDER BY rol, tipo, orden, id", params
        ).fetchall()


def agregar_punto(rol, tipo, texto):
    texto = " ".join(str(texto or "").split())[:200]
    if rol not in PUESTOS or tipo not in ("arranque", "cierre") or not texto:
        raise ErrorChecklist("Datos no válidos")
    with db.conectar() as con:
        con.execute(
            """INSERT INTO checklist_puntos (rol, tipo, texto, orden)
               SELECT %s, %s, %s, coalesce(max(orden), 0) + 1
               FROM checklist_puntos WHERE rol = %s AND tipo = %s""",
            (rol, tipo, texto, rol, tipo),
        )


def cambiar_punto_activo(punto_id, activo):
    with db.conectar() as con:
        con.execute("UPDATE checklist_puntos SET activo = %s WHERE id = %s", (activo, punto_id))


def _ultimo(con, rol, fecha_turno, turno, persona=None, linea_id=None):
    condiciones = ["rol = %s", "fecha_turno = %s", "turno = %s"]
    params = [rol, fecha_turno, turno]
    if persona is not None:
        condiciones.append("lower(persona) = lower(%s)")
        params.append(persona.strip())
    if linea_id is not None:
        condiciones.append("linea_id = %s")
        params.append(linea_id)
    return con.execute(
        f"SELECT * FROM checklists WHERE {' AND '.join(condiciones)} ORDER BY id DESC LIMIT 1",
        params,
    ).fetchone()


def linea_abierta(linea_id, momento=None):
    """True si el operador hizo el arranque de línea en este turno y no la ha cerrado."""
    fecha_turno, turno = _turno(momento)
    with db.conectar() as con:
        ultimo = _ultimo(con, "operador", fecha_turno, turno, linea_id=linea_id)
    return ultimo is not None and ultimo["tipo"] == "arranque"


def estado_linea(linea_id, momento=None):
    """'sin_arranque', 'abierta' o 'cerrada' en el turno actual, con quién y a qué hora."""
    fecha_turno, turno = _turno(momento)
    with db.conectar() as con:
        ultimo = _ultimo(con, "operador", fecha_turno, turno, linea_id=linea_id)
    if ultimo is None:
        return {"estado": "sin_arranque", "persona": "", "hora": None}
    return {
        "estado": "abierta" if ultimo["tipo"] == "arranque" else "cerrada",
        "persona": ultimo["persona"],
        "hora": ultimo["fecha_hora"],
    }


def persona_activa(rol, persona, momento=None):
    """True si esa persona (supervisor o montacarguista) hizo su arranque en este turno
    y todavía no hace su cierre."""
    if not (persona or "").strip():
        return False
    fecha_turno, turno = _turno(momento)
    with db.conectar() as con:
        ultimo = _ultimo(con, rol, fecha_turno, turno, persona=persona)
    return ultimo is not None and ultimo["tipo"] == "arranque"


def personas_activas(rol, momento=None):
    """Nombres con arranque vigente en el turno (para la tablet del montacargas)."""
    fecha_turno, turno = _turno(momento)
    with db.conectar() as con:
        filas = con.execute(
            """SELECT DISTINCT ON (lower(persona)) persona, tipo FROM checklists
               WHERE rol = %s AND fecha_turno = %s AND turno = %s
               ORDER BY lower(persona), id DESC""",
            (rol, fecha_turno, turno),
        ).fetchall()
    return [f["persona"] for f in filas if f["tipo"] == "arranque"]


def guardar(rol, tipo, persona, respuestas, linea_codigo=None, comentarios="", motivo="", resumen=None):
    """respuestas: lista de {punto_id, ok (bool), nota}. Se tienen que contestar todos
    los puntos, y cada 'No' lleva una nota de qué está mal."""
    if rol not in PUESTOS or tipo not in ("arranque", "cierre"):
        raise ErrorChecklist("Checklist no válido")
    persona = " ".join(str(persona or "").split())[:100]
    if not persona:
        raise ErrorChecklist("Falta el nombre de quien llena el checklist")

    linea = None
    if rol == "operador":
        linea = registro.linea_por_codigo(linea_codigo or "")
        if linea is None:
            raise ErrorChecklist("Línea no válida")

    lista = puntos(rol, tipo)
    por_id = {}
    for r in respuestas or []:
        try:
            por_id[int(r.get("punto_id"))] = r
        except (TypeError, ValueError):
            continue
    filas = []
    for p in lista:
        r = por_id.get(p["id"])
        if r is None or r.get("ok") not in (True, False):
            raise ErrorChecklist(f"Falta contestar: {p['texto']}")
        nota = " ".join(str(r.get("nota") or "").split())[:300]
        if r["ok"] is False and not nota:
            raise ErrorChecklist(f"Escribe qué está mal en: {p['texto']}")
        filas.append((p["id"], p["texto"], r["ok"], nota))

    fecha_turno, turno = _turno()
    with db.conectar() as con:
        checklist_id = con.execute(
            """INSERT INTO checklists (rol, tipo, linea_id, fecha_turno, turno, persona,
                                       comentarios, con_fallas, motivo, resumen)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (rol, tipo, linea["id"] if linea else None, fecha_turno, turno, persona,
             " ".join(str(comentarios or "").split())[:500],
             sum(1 for f in filas if not f[2]),
             " ".join(str(motivo or "").split())[:200],
             Jsonb(resumen) if resumen is not None else None),
        ).fetchone()["id"]
        for punto_id, texto, ok, nota in filas:
            con.execute(
                """INSERT INTO checklist_respuestas (checklist_id, punto_id, texto, ok, nota)
                   VALUES (%s, %s, %s, %s, %s)""",
                (checklist_id, punto_id, texto, ok, nota),
            )
    return checklist_id


def del_periodo(desde, hasta):
    """Checklists con sus fallas entre dos fechas de turno (para el resumen y el Excel)."""
    with db.conectar() as con:
        filas = con.execute(
            """SELECT c.*, l.nombre AS linea,
                      coalesce((SELECT string_agg(r.texto || ': ' || r.nota, ' | ' ORDER BY r.id)
                                FROM checklist_respuestas r
                                WHERE r.checklist_id = c.id AND NOT r.ok), '') AS fallas
               FROM checklists c LEFT JOIN lineas l ON l.id = c.linea_id
               WHERE c.fecha_turno BETWEEN %s AND %s
               ORDER BY c.fecha_hora""",
            (desde, hasta),
        ).fetchall()
    for f in filas:
        f["puesto"] = PUESTOS.get(f["rol"], f["rol"])
        f["nombre_tipo"] = nombre_tipo(f["rol"], f["tipo"])
    return filas


def del_turno(momento=None):
    fecha_turno, turno = _turno(momento)
    return [f for f in del_periodo(fecha_turno, fecha_turno) if f["turno"] == turno]


def pendientes_de_cierre(momento=None):
    """Lo que falta cerrar antes del cierre de turno del supervisor:
    líneas asignadas o arrancadas sin cierre de línea, y montacarguistas sin su cierre."""
    momento = momento or datetime.now()
    clave = registro.clave_turno(momento)
    lineas = []
    for l in registro.lineas():
        estado = estado_linea(l["id"], momento)["estado"]
        if estado == "abierta" or (estado == "sin_arranque" and l["asignado_turno"] == clave):
            lineas.append({"codigo": l["codigo"], "nombre": l["nombre"],
                           "operador": l["operador_produccion"] if l["asignado_turno"] == clave else "",
                           "estado": "Sin arranque" if estado == "sin_arranque" else "Abierta"})
    return {"lineas": lineas, "montacargas": personas_activas("montacargas", momento)}


def entrega_anterior(momento=None):
    """El reporte final que dejó el supervisor del turno anterior (para el que llega)."""
    fecha_turno, turno = registro.turno_anterior(momento)
    with db.conectar() as con:
        c = con.execute(
            """SELECT persona, fecha_hora, comentarios, resumen FROM checklists
               WHERE rol = 'supervisor' AND tipo = 'cierre' AND fecha_turno = %s AND turno = %s
               ORDER BY id DESC LIMIT 1""",
            (fecha_turno, turno),
        ).fetchone()
    if c and c["resumen"]:
        return {**c, "resumen": c["resumen"], "turno": turno, "sin_reporte": False}
    # Sin cierre del supervisor: se arma con lo que hay, para no llegar a ciegas
    return {"persona": "", "fecha_hora": None, "comentarios": "", "turno": turno, "sin_reporte": True,
            "resumen": registro.resumen_cierre(fecha_turno, turno)}
