"""
Usuarios, contraseñas y permisos.

Cada persona entra con su usuario y contraseña y solo ve lo de su puesto:
- montacargas: solo la pantalla del montacargas (etiquetas y su checklist).
- operador:    solo la pantalla del operador (arranque/cierre de línea, color y lotes).
- supervisor:  todo lo anterior, más su pantalla, el resumen y el Excel.
- admin:       todo, incluida la Administración (usuario y contraseña de CONTRASENAS.txt).

La sesión dura un turno y se cierra sola tras unos minutos sin usar la app; así
la tablet compartida nunca registra tarimas a nombre de quien ya se fue.
"""

import hmac
import secrets
import time

from werkzeug.security import check_password_hash, generate_password_hash

import config
import db
import registro

# Qué pantallas ve cada puesto
ACCESO = {
    "montacargas": {"montacargas"},
    "operador": {"operador"},
    "supervisor": {"montacargas", "operador", "supervisor"},
    "admin": {"montacargas", "operador", "supervisor", "admin"},
}
PUESTOS_CON_USUARIO = ("montacargas", "operador", "supervisor")
CLAVE_MINIMA = 4

# Freno a quien prueba muchas contraseñas: 5 errores seguidos -> esperar 1 minuto
_fallos = {}
INTENTOS = 5
ESPERA = 60


class ErrorUsuario(Exception):
    pass


def puede(rol, area):
    return area in ACCESO.get(rol, set())


def puede_alguno(puestos, area):
    """Con varios puestos, ve lo de todos (ej. operador y montacargas)."""
    return any(puede(p, area) for p in puestos)


def puestos_de_sesion(u):
    return u.get("puestos") or [u["rol"]]


def llave_secreta():
    """Llave que firma las sesiones. Se crea una vez y se guarda en la base de datos,
    así las sesiones sobreviven a un reinicio de la PC."""
    with db.conectar() as con:
        fila = con.execute("SELECT valor FROM ajustes WHERE clave = 'llave_sesion'").fetchone()
        if fila:
            return fila["valor"]
        llave = secrets.token_hex(32)
        con.execute(
            "INSERT INTO ajustes (clave, valor) VALUES ('llave_sesion', %s) ON CONFLICT (clave) DO NOTHING",
            (llave,),
        )
        return con.execute("SELECT valor FROM ajustes WHERE clave = 'llave_sesion'").fetchone()["valor"]


def bloqueado(usuario):
    """Segundos que faltan para poder intentar otra vez (0 si puede)."""
    fallos, desde = _fallos.get(usuario.lower(), (0, 0))
    if fallos >= INTENTOS:
        falta = int(ESPERA - (time.time() - desde))
        if falta > 0:
            return falta
        _fallos.pop(usuario.lower(), None)
    return 0


def _fallo(usuario):
    fallos, _ = _fallos.get(usuario.lower(), (0, 0))
    _fallos[usuario.lower()] = (fallos + 1, time.time())


def entrar(usuario, clave):
    """Regresa {id, nombre, rol} si el usuario y la contraseña son correctos."""
    usuario = (usuario or "").strip()
    clave = clave or ""
    if not usuario or not clave:
        raise ErrorUsuario("Escribe tu usuario y tu contraseña.")
    espera = bloqueado(usuario)
    if espera:
        raise ErrorUsuario(f"Demasiados intentos. Espera {espera} segundos.")

    # Cuenta de administración (la de CONTRASENAS.txt)
    if hmac.compare_digest(usuario.lower(), config.ADMIN_USUARIO.lower()):
        if hmac.compare_digest(clave, config.ADMIN_CONTRASENA):
            _fallos.pop(usuario.lower(), None)
            return {"id": 0, "nombre": "Administración", "rol": "admin", "puestos": ["admin"]}
        _fallo(usuario)
        raise ErrorUsuario("Usuario o contraseña incorrectos.")

    with db.conectar() as con:
        p = con.execute(
            """SELECT id, nombre, rol, puestos, clave_hash FROM personas
               WHERE lower(usuario) = lower(%s) AND activa""",
            (usuario,),
        ).fetchone()
    if p is None or not p["clave_hash"] or not check_password_hash(p["clave_hash"], clave):
        _fallo(usuario)
        raise ErrorUsuario("Usuario o contraseña incorrectos.")
    _fallos.pop(usuario.lower(), None)
    puestos = _puestos_con_pantalla(p["puestos"] or [p["rol"]])
    if not puestos:
        raise ErrorUsuario("Tu puesto no entra a la app. Pídele a Administración que lo revise.")
    return {"id": p["id"], "nombre": p["nombre"], "rol": puestos[0], "puestos": puestos}


def _puestos_con_pantalla(puestos):
    """Los puestos que tienen pantalla en la app (el estibador no), el más alto primero."""
    return [p for p in ("supervisor", "operador", "montacargas") if p in puestos]


def sigue_activa(persona_id, puestos=None, nombre=None):
    """La persona puede seguir dentro: no la desactivaron, no le quitaron la
    contraseña y no le cambiaron el nombre ni los puestos."""
    if persona_id == 0:
        return True
    with db.conectar() as con:
        fila = con.execute(
            "SELECT rol, puestos, nombre FROM personas WHERE id = %s AND activa AND clave_hash <> ''",
            (persona_id,),
        ).fetchone()
    if fila is None:
        return False
    if isinstance(puestos, str):
        puestos = [puestos]
    actuales = _puestos_con_pantalla(fila["puestos"] or [fila["rol"]])
    return (puestos is None or set(puestos) == set(actuales)) and (nombre is None or fila["nombre"] == nombre)


def guardar_acceso(persona_id, usuario, clave):
    """Admin: fija el usuario y, si se escribe, una contraseña nueva."""
    usuario = "".join((usuario or "").split()).lower()[:40]
    with db.conectar() as con:
        p = con.execute("SELECT rol, puestos FROM personas WHERE id = %s", (persona_id,)).fetchone()
        if p is None:
            raise ErrorUsuario("Persona no encontrada.")
        if not set(p["puestos"] or [p["rol"]]) & set(PUESTOS_CON_USUARIO):
            raise ErrorUsuario("Los estibadores no entran a la app; no necesitan usuario.")
        if not usuario:
            raise ErrorUsuario("Escribe el usuario.")
        if usuario == config.ADMIN_USUARIO.lower():
            raise ErrorUsuario("Ese usuario está reservado para Administración.")
        otro = con.execute(
            "SELECT nombre FROM personas WHERE lower(usuario) = %s AND id <> %s", (usuario, persona_id)
        ).fetchone()
        if otro:
            raise ErrorUsuario(f"El usuario «{usuario}» ya lo tiene {otro['nombre']}.")
        if clave:
            if len(clave) < CLAVE_MINIMA:
                raise ErrorUsuario(f"La contraseña debe tener al menos {CLAVE_MINIMA} caracteres.")
            con.execute(
                "UPDATE personas SET usuario = %s, clave_hash = %s WHERE id = %s",
                (usuario, generate_password_hash(clave), persona_id),
            )
        else:
            fila = con.execute("SELECT clave_hash FROM personas WHERE id = %s", (persona_id,)).fetchone()
            if not fila["clave_hash"]:
                raise ErrorUsuario("Escribe una contraseña para este usuario.")
            con.execute("UPDATE personas SET usuario = %s WHERE id = %s", (usuario, persona_id))


def quitar_acceso(persona_id):
    with db.conectar() as con:
        con.execute("UPDATE personas SET clave_hash = '' WHERE id = %s", (persona_id,))


def cambiar_mi_clave(persona_id, actual, nueva):
    if persona_id == 0:
        raise ErrorUsuario("La contraseña de Administración se cambia en CONTRASENAS.txt (con IT).")
    if len(nueva or "") < CLAVE_MINIMA:
        raise ErrorUsuario(f"La contraseña nueva debe tener al menos {CLAVE_MINIMA} caracteres.")
    with db.conectar() as con:
        p = con.execute("SELECT clave_hash FROM personas WHERE id = %s", (persona_id,)).fetchone()
        if p is None or not check_password_hash(p["clave_hash"], actual or ""):
            raise ErrorUsuario("La contraseña actual no es correcta.")
        con.execute("UPDATE personas SET clave_hash = %s WHERE id = %s",
                    (generate_password_hash(nueva), persona_id))


def cerrar_turno(clave):
    """El supervisor cerró el turno: las sesiones abiertas en ese turno terminan
    (quien vuelva a entrar después del cierre ya no se saca)."""
    if not clave:
        return
    with db.conectar() as con:
        con.execute(
            """INSERT INTO ajustes (clave, valor) VALUES (%s, %s)
               ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor""",
            (f"turno_cerrado:{clave}", str(time.time())),
        )
        # Solo se guardan los cierres de los últimos días
        con.execute("""DELETE FROM ajustes WHERE clave LIKE 'turno_cerrado:%%'
                       AND valor::float < %s""", (time.time() - 3 * 86400,))


def turno_cerrado(clave, desde):
    """¿Esta sesión (abierta en el turno «clave» a la hora «desde») ya quedó cerrada?"""
    if not clave:
        return False
    with db.conectar() as con:
        fila = con.execute("SELECT valor FROM ajustes WHERE clave = %s",
                           (f"turno_cerrado:{clave}",)).fetchone()
    return fila is not None and float(desde or 0) < float(fila["valor"])


def clave_turno():
    return registro.clave_turno()


# --- Bitácora de entradas ------------------------------------------------------

EVENTOS = {
    "entrada": "Entró",
    "salida": "Salió",
    "vencida": "Sesión cerrada",
    "fallido": "Contraseña incorrecta",
    "reinicio": "Borró los datos de prueba",
    "cierre": "Cerró el turno",
}

GRUPOS_ACCESO = (
    ("supervisor", "Supervisores"),
    ("operador", "Operadores"),
    ("montacargas", "Montacargas"),
    ("admin", "Administración"),
    ("", "Usuario no reconocido"),
)


def accesos_por_puesto(filas):
    """Separa la bitácora por puesto. En cada grupo dice quién sigue dentro
    (su último movimiento en esas fechas fue entrar)."""
    grupos = {clave: [] for clave, _ in GRUPOS_ACCESO}
    for f in filas:
        grupos.get(f["rol"] or "", grupos[""]).append(f)
    resultado = []
    for clave, titulo in GRUPOS_ACCESO:
        lista = grupos[clave]
        if not lista:
            continue
        ultimo = {}
        for f in lista:  # vienen de la más nueva a la más vieja
            quien = f["nombre"] or f["usuario"]
            if f["evento"] in ("entrada", "salida", "vencida", "cierre"):
                ultimo.setdefault(quien, f["evento"])
        dentro = sorted(q for q, e in ultimo.items() if e == "entrada")
        resultado.append({"clave": clave, "titulo": titulo, "filas": lista, "dentro": dentro,
                          "fallidos": sum(1 for f in lista if f["evento"] == "fallido")})
    return resultado


def equipo_de(agente):
    """Nombre corto del equipo a partir del navegador ('iPad', 'Android', 'Windows'…)."""
    a = (agente or "").lower()
    for clave, nombre in (("ipad", "iPad"), ("iphone", "iPhone"), ("android", "Android"),
                          ("windows", "Windows"), ("macintosh", "Mac"), ("linux", "Linux")):
        if clave in a:
            # Safari del iPad se presenta como Mac con pantalla táctil; no se puede distinguir
            return nombre
    return "Otro"


def registrar_acceso(evento, persona=None, usuario="", detalle="", ip="", agente=""):
    """Anota en la bitácora. Nunca detiene la app si falla."""
    persona = persona or {}
    try:
        with db.conectar() as con:
            con.execute(
                """INSERT INTO accesos (evento, persona_id, usuario, nombre, rol, detalle, ip, equipo)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (evento, persona.get("id"), (usuario or "")[:40], persona.get("nombre", ""),
                 persona.get("rol", ""), detalle[:200], (ip or "")[:45], equipo_de(agente)),
            )
    except Exception:
        pass


def accesos(desde, hasta, texto=""):
    """Entradas entre dos fechas (incluidas), las más nuevas primero."""
    filtro, params = "", {"desde": desde, "hasta": hasta}
    if texto:
        filtro = "AND (nombre ILIKE %(t)s OR usuario ILIKE %(t)s)"
        params["t"] = f"%{texto}%"
    with db.conectar() as con:
        return con.execute(
            f"""SELECT fecha, evento, usuario, nombre, rol, detalle, ip, equipo FROM accesos
                WHERE fecha::date BETWEEN %(desde)s AND %(hasta)s {filtro}
                ORDER BY fecha DESC LIMIT 1000""",
            params,
        ).fetchall()


def usuario_de_persona(usuario):
    """Para la bitácora: a quién pertenece un usuario que falló la contraseña."""
    with db.conectar() as con:
        return con.execute(
            "SELECT id, nombre, rol FROM personas WHERE lower(usuario) = lower(%s)", (usuario,)
        ).fetchone()
