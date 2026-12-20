"""
Registro de tarimas - todas las líneas.

Pantallas (cada persona entra con su usuario y contraseña, ver auth.py):
  /entrar              -> Usuario y contraseña.
  /                    -> Inicio: elegir puesto y línea.
  /linea/L4            -> Tablet del montacargas para la Línea 4.
  /operador/L4         -> Operador de la Línea 4: color, lotes, resumen del turno.
  /supervisor          -> Supervisor: asignación de líneas y checklists.
  /resumen             -> (antes Resumen) ahora lleva al Tablero.
  /admin               -> Líneas, presentaciones, personal, usuarios y checklists.

Para arrancar:  python app.py
Luego en la tablet abrir:  http://IP-DEL-SERVIDOR:5000
"""

import os
import subprocess
import socket
import time
from datetime import date, datetime, timedelta

from markupsafe import Markup
from flask.sessions import SecureCookieSessionInterface
from flask import (
    Flask, abort, g, jsonify, redirect, render_template, request, send_file, session, url_for,
)

import psycopg

import auth
import checklists
import config
import etiquetas
import laboratorio
import registro
import sheets

app = Flask(__name__)
# Los archivos de /static llevan ?v=<fecha> (ver abajo): la tablet los guarda un año
# y no vuelve a preguntar por ellos; si cambian, cambia la ?v= y los baja de nuevo.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 365 * 24 * 3600


@app.url_defaults
def _version_de_estaticos(endpoint, values):
    """Agrega ?v=<fecha del archivo> a estilo.css, la flor, etc. Así, al actualizar
    la app, las tabletas bajan los colores y el logo nuevos y no usan los guardados."""
    if endpoint == "static" and "filename" in values:
        try:
            values["v"] = int(os.stat(os.path.join(app.static_folder, values["filename"])).st_mtime)
        except OSError:
            pass

app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True)


class _SesionConLlave(SecureCookieSessionInterface):
    """La llave de las sesiones vive en la base de datos: se lee en la primera petición
    (si PostgreSQL todavía no arranca, se reintenta en la siguiente)."""

    def get_signing_serializer(self, app):
        if not app.secret_key:
            try:
                app.secret_key = auth.llave_secreta()
            except psycopg.OperationalError:
                return None
        return super().get_signing_serializer(app)


app.session_interface = _SesionConLlave()


# --- Usuarios y permisos --------------------------------------------------------

# Pantallas que no piden usuario
PUBLICAS = {"entrar", "salir", "static"}
# Qué puesto necesita cada pantalla (None = cualquiera que haya entrado).
# Lo que no esté aquí es solo para Administración.
AREA = {
    "inicio": None, "mi_clave": None, "api_sesion": None, "elegir_puesto": None,
    "menu": "supervisor", "accesos": "supervisor", "consultar_tarimas": "supervisor",
    "graficas": "supervisor", "api_graficas": "supervisor", "desempeno": "supervisor", "api_version_linea": None, "etiqueta": None,
    "api_checklist": None,  # se revisa adentro según el checklist
    "montacargas": "montacargas", "api_registrar": "montacargas", "api_reimprimir": "montacargas", "api_completar": "montacargas",
    "operador": "operador", "operador_sin_linea": "operador", "api_corregir": "operador",
    "supervisor": "supervisor", "supervisor_asignar": "supervisor", "resumen": "supervisor",
    "api_tablero": "supervisor",
    "descargar_excel": ("operador", "supervisor"),
}
# Líneas de totes que no llevan «End line operator»
LINEAS_SIN_END_LINE = {"L1"}
SESION_ADMIN_HORAS = 12
# La sesión dura hasta que la persona toca «Salir» o el supervisor cierra el turno.
# Por seguridad, si nadie cierra el turno, se termina sola después de estas horas.
SESION_MAX_HORAS = 24
app.permanent_session_lifetime = timedelta(hours=SESION_MAX_HORAS)


# --- Navegación: las mismas pestañas arriba en todas las pantallas de cada puesto ---

def _pestanas(u):
    """Pestañas de la barra de arriba según los puestos de quien entró.
    Cada pestaña: (texto, url, endpoints donde se marca como activa)."""
    puestos = auth.puestos_de_sesion(u)
    if u["rol"] == "admin" or "supervisor" in puestos:
        lista = [
            ("Tablero", "/", {"inicio"}),
            ("Asignar líneas", "/supervisor", {"supervisor", "checklist:supervisor"}),
            ("Tarimas", "/tarimas", {"consultar_tarimas"}),
            ("Indicadores", "/graficas", {"graficas", "desempeno"}),
        ]
        if u["rol"] == "admin":
            lista.append(("Administración", "/admin", {"admin*"}))
        return lista
    lista = []
    varios = len([p for p in puestos if p in ("montacargas", "operador")]) > 1
    if "montacargas" in puestos:
        lista.append(("Montacargas" if varios else "Mis líneas", url_for("elegir_linea", puesto="montacargas"),
                      {"elegir_linea:montacargas", "montacargas"}))
        lista.append(("Cierre de turno",
                      url_for("checklist", rol="montacargas", tipo="cierre", volver="/"),
                      {"checklist:montacargas"}))
    if "operador" in puestos:
        lista.append(("Operador" if varios else "Mis líneas", url_for("elegir_linea", puesto="operador"),
                      {"elegir_linea:operador", "operador", "checklist:operador"}))
    return lista


def _activa(claves):
    ep = request.endpoint or ""
    extra = (request.view_args or {}).get("rol") or (request.view_args or {}).get("puesto")
    for c in claves:
        if c.endswith("*") and ep.startswith(c[:-1]):
            return True
        if c == ep or (extra and c == f"{ep}:{extra}"):
            return True
    return False


def cumplimiento_clase(pct):
    """Color del cumplimiento de meta: verde 90 % o más, amarillo 60-89 %, rojo menos."""
    if pct is None:
        return ""
    return "cumple-ok" if pct >= 90 else ("cumple-medio" if pct >= 60 else "cumple-bajo")


# Color de cada turno en toda la app: 1 azul, 2 rojo, 3 verde
@app.template_filter("turno_chip")
def turno_chip(turno, texto=None):
    n = str(turno or "").strip()
    if n not in ("1", "2", "3"):
        return Markup.escape(texto or n or "—")
    return Markup('<span class="turno-chip t{0}">{1}</span>').format(n, texto or f"Turno {n}")


app.jinja_env.globals["cumplimiento_clase"] = cumplimiento_clase
app.jinja_env.filters["cumplimiento_clase"] = cumplimiento_clase
app.jinja_env.globals["config_turnos"] = sorted({fin for _n, _i, fin in config.TURNOS})


@app.context_processor
def navegacion():
    u = g.get("usuario")
    if not u:
        return {"pestanas": []}
    return {"pestanas": [{"texto": t, "url": url, "activa": _activa(c)} for t, url, c in _pestanas(u)]}


def _area(endpoint):
    if endpoint == "elegir_linea":
        return request.view_args.get("puesto")
    if endpoint == "checklist":
        return request.view_args.get("rol")
    return AREA.get(endpoint, "admin")


def inicio_de(rol):
    """A dónde llega cada puesto al entrar."""
    # «auto»: si el supervisor le asignó una sola línea, entra directo a ella
    return {"montacargas": url_for("elegir_linea", puesto="montacargas", auto=1),
            "operador": url_for("elegir_linea", puesto="operador", auto=1),
            "supervisor": url_for("supervisor")}.get(rol, url_for("inicio"))


@app.before_request
def control_de_acceso():
    if not app.secret_key:
        auth.llave_secreta()  # sin base de datos: muestra el aviso «No hay conexión»
    endpoint = request.endpoint
    g.usuario = None
    if endpoint is None or endpoint in PUBLICAS:
        return None

    u = session.get("u")
    ahora = time.time()
    motivo = ""
    if not u:
        motivo = "sin sesión"
    elif u["rol"] == "admin" and ahora - u.get("desde", 0) > SESION_ADMIN_HORAS * 3600:
        motivo = f"más de {SESION_ADMIN_HORAS} horas"
    elif ahora - u.get("desde", 0) > SESION_MAX_HORAS * 3600:
        motivo = f"más de {SESION_MAX_HORAS} horas sin cerrar el turno"
    elif u["rol"] != "admin" and auth.turno_cerrado(u.get("turno"), u.get("desde")):
        motivo = "el supervisor cerró el turno"
    elif not auth.sigue_activa(u["id"], auth.puestos_de_sesion(u), u.get("nombre")):
        motivo = "cambiaron su usuario"
    if motivo:
        if u:
            auth.registrar_acceso("vencida", u, u.get("usuario", ""), motivo,
                                  request.remote_addr, request.user_agent.string)
        aviso = "turno" if u else ""
        session.clear()
        if request.path.startswith("/api/"):
            return jsonify(error="Tu sesión terminó. Vuelve a entrar con tu usuario."), 401
        return redirect(url_for("entrar", siguiente=request.full_path.rstrip("?"), aviso=aviso or None))
    # Las consultas automáticas (GET a /api/) no cuentan como uso
    if not (request.method == "GET" and request.path.startswith("/api/")):
        u["visto"] = ahora
        session["u"] = u
    g.usuario = u

    area = _area(endpoint)
    areas = area if isinstance(area, tuple) else (area,)
    puestos = auth.puestos_de_sesion(u)
    if area is not None and not any(auth.puede_alguno(puestos, a) for a in areas):
        if request.path.startswith("/api/"):
            return jsonify(error="Tu usuario no tiene permiso para esto."), 403
        return render_template("sin_permiso.html", volver=inicio_de(u["rol"])), 403
    # Con varios puestos: al abrir la pantalla de un puesto, ese queda como el puesto actual
    if (area in ("montacargas", "operador") and area in puestos and u["rol"] != area
            and "supervisor" not in puestos and not request.path.startswith("/api/")):
        u["rol"] = area
        session["u"] = u
        g.usuario = u
    return None


def _puede_abrir(ruta, puestos):
    """¿Su puesto puede ver esa pantalla? (para no mandarlo a «sin permiso» al entrar
    con un QR que no es de su puesto)."""
    try:
        endpoint, args = app.url_map.bind("").match(ruta.split("?")[0])
    except Exception:
        return False
    if endpoint in PUBLICAS:
        return True
    if endpoint == "elegir_linea":
        area = args.get("puesto")
    elif endpoint == "checklist":
        area = args.get("rol")
    else:
        area = AREA.get(endpoint, "admin")
    return area is None or auth.puede_alguno(puestos, area)


@app.route("/entrar", methods=["GET", "POST"])
def entrar():
    siguiente = request.values.get("siguiente", "")
    error = ""
    if request.method == "POST":
        escrito = request.form.get("usuario", "").strip()
        try:
            persona = auth.entrar(escrito, request.form.get("clave", ""))
        except auth.ErrorUsuario as e:
            error = str(e)
            if escrito:
                try:
                    dueno = auth.usuario_de_persona(escrito)
                except Exception:
                    dueno = None
                auth.registrar_acceso("fallido", dueno, escrito, error,
                                      request.remote_addr, request.user_agent.string)
        else:
            session.clear()
            session.permanent = True  # no se pierde al cerrar el navegador de la tablet
            ahora = time.time()
            session["u"] = {**persona, "usuario": escrito.lower(), "turno": registro.clave_turno(),
                            "desde": ahora, "visto": ahora}
            auth.registrar_acceso("entrada", persona, escrito.lower(), "",
                                  request.remote_addr, request.user_agent.string)
            destino = _volver_seguro(siguiente, "")
            # Solo regresa a la pantalla que pidió si su puesto la puede ver
            if destino and destino.split("?")[0] not in ("/", "/entrar", "/salir") \
                    and _puede_abrir(destino, persona["puestos"]):
                return redirect(destino)
            if len(persona["puestos"]) > 1 and "supervisor" not in persona["puestos"]:
                return redirect(url_for("elegir_puesto"))
            return redirect(inicio_de(persona["rol"]))
    aviso = {
        "turno": "Tu sesión terminó (el supervisor cerró el turno o cambiaron tu usuario). Vuelve a entrar.",
    }.get(request.args.get("aviso"), "")
    return render_template("entrar.html", siguiente=siguiente, error=error, aviso=aviso,
                           usuario=request.form.get("usuario", ""))


@app.route("/salir")
def salir():
    u = session.get("u")
    if u:
        auth.registrar_acceso("salida", u, u.get("usuario", ""), "",
                              request.remote_addr, request.user_agent.string)
    session.clear()
    return redirect(url_for("entrar"))


def _respaldar_ahora():
    """Corre el respaldo de la base (el mismo de todos los días) antes de borrar algo.
    Regresa '' si salió bien, o el motivo si no se pudo."""
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "respaldo.ps1")
    if os.name != "nt":
        return "" if app.testing else "El respaldo automático solo funciona en la PC con Windows."
    if not os.path.exists(script):
        return f"No se encontró {script}. Vuelve a correr instalar.cmd."
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                           capture_output=True, text=True, timeout=300)
    except Exception as e:
        return f"No se pudo hacer el respaldo: {e}"
    if r.returncode != 0:
        return "No se pudo hacer el respaldo: " + (r.stderr or r.stdout or "error desconocido")[:300]
    # Confirma que el archivo de hoy se acaba de escribir y no está vacío
    archivo = os.path.join(os.path.dirname(script), "respaldos", f"tarimas_{date.today():%Y-%m-%d}.dump")
    if not os.path.exists(archivo) or os.path.getsize(archivo) == 0 or time.time() - os.path.getmtime(archivo) > 300:
        return "El respaldo no se generó (no apareció el archivo en C:\\Tarimas\\respaldos). No se borró nada."
    return ""


@app.route("/admin/reiniciar", methods=["GET", "POST"])
def admin_reiniciar():
    """Borra lo capturado en las pruebas para empezar otra, después de hacer un respaldo."""
    error = mensaje = ""
    if request.method == "POST":
        if request.form.get("confirmar", "").strip().upper() != "BORRAR":
            error = "Para confirmar escribe BORRAR (en mayúsculas)."
        else:
            error = _respaldar_ahora()
            if not error:
                registro.reiniciar_pruebas()
                laboratorio.olvidar_lectura()
                auth.registrar_acceso("reinicio", g.usuario, g.usuario.get("usuario", ""),
                                      "Se hizo respaldo antes de borrar", request.remote_addr,
                                      request.user_agent.string)
                mensaje = "Listo: se borraron los datos de prueba. El respaldo quedó en C:\\Tarimas\\respaldos."
    return render_template("admin_reiniciar.html", conteo=registro.conteo_datos(), error=error, mensaje=mensaje)


@app.route("/tarimas")
def consultar_tarimas():
    """Consulta de tarimas por día de producción, turno y línea, sin descargar el Excel."""
    hoy = registro.dia_produccion(datetime.now())
    try:
        fecha = date.fromisoformat(request.args.get("fecha") or str(hoy))
    except ValueError:
        fecha = hoy
    turno = request.args.get("turno", "")
    turno = turno if turno in ("1", "2", "3") else ""
    linea = request.args.get("linea", "")
    texto = request.args.get("q", "").strip()[:40]
    tarimas, totales = registro.consultar_tarimas(fecha, turno or None, linea or None, texto)
    return render_template("consultar_tarimas.html", ultimas=tarimas, totales=totales, fecha=fecha,
                           turno=turno, linea=linea, q=texto, lineas=registro.lineas(solo_activas=False),
                           anterior=fecha - timedelta(days=1), siguiente=fecha + timedelta(days=1),
                           es_hoy=(fecha == hoy), mostrar_linea=not linea)


@app.route("/puesto")
def elegir_puesto():
    """Para quien tiene varios puestos (ej. operador y montacargas): qué va a hacer ahora."""
    puestos = auth.puestos_de_sesion(g.usuario)
    elegido = request.args.get("p", "")
    if elegido in puestos:
        g.usuario["rol"] = elegido
        session["u"] = g.usuario
        return redirect(inicio_de(elegido))
    if len(puestos) == 1:
        return redirect(inicio_de(puestos[0]))
    return render_template("elegir_puesto.html", puestos=puestos, nombres=registro.ROLES)


@app.route("/api/sesion")
def api_sesion():
    """Lo consulta cada pantalla al volver a abrirse: si la sesión ya terminó, contesta 401."""
    return jsonify(ok=True)


@app.route("/accesos")
def accesos():
    """Bitácora: quién entró, a qué hora y desde qué equipo."""
    hoy = date.today()
    try:
        desde = date.fromisoformat(request.args.get("desde") or str(hoy))
        hasta = date.fromisoformat(request.args.get("hasta") or str(hoy))
    except ValueError:
        desde = hasta = hoy
    texto = request.args.get("q", "").strip()[:40]
    filas = auth.accesos(desde, hasta, texto)
    return render_template("accesos.html", filas=filas, grupos=auth.accesos_por_puesto(filas),
                           desde=desde, hasta=hasta, q=texto,
                           eventos=auth.EVENTOS, volver=inicio_de(g.usuario["rol"]))


@app.route("/mi-clave", methods=["GET", "POST"])
def mi_clave():
    mensaje = error = ""
    if request.method == "POST":
        try:
            auth.cambiar_mi_clave(g.usuario["id"], request.form.get("actual", ""), request.form.get("nueva", ""))
            mensaje = "Contraseña cambiada."
        except auth.ErrorUsuario as e:
            error = str(e)
    return render_template("mi_clave.html", mensaje=mensaje, error=error, volver=inicio_de(g.usuario["rol"]))


@app.template_filter("hora12")
def hora12(hhmmss):
    """"18:35:00" -> "6:35 p.m." (como en la hoja de Excel de la planta)"""
    h, m = (int(x) for x in str(hhmmss).split(":")[:2])
    return f"{h % 12 or 12}:{m:02d} {'a.m.' if h < 12 else 'p.m.'}"


# --- Pantallas de la tablet ---------------------------------------------------

@app.route("/")
def inicio():
    """Pantalla de inicio: ¿cuál es tu puesto? (montacargas, operador o supervisión).
    El montacargas y el operador van directo a elegir su línea."""
    if g.usuario["rol"] in ("montacargas", "operador"):
        return redirect(inicio_de(g.usuario["rol"]))
    tablero = registro.tablero_turno()
    lab = laboratorio.estado() if laboratorio.activo() else None
    return render_template("inicio.html", turno=tablero["turno"], tablero=tablero, lab=lab,
                           checklists_turno=checklists.del_turno())


@app.route("/api/tablero")
def api_tablero():
    """El tablero del supervisor en la pantalla de inicio (se actualiza solo)."""
    return render_template("_tablero.html", tablero=registro.tablero_turno(),
                           lab=laboratorio.estado() if laboratorio.activo() else None)


PUESTOS = {"montacargas": "Montacargas", "operador": "Operador de línea"}


@app.route("/elegir/<puesto>")
def elegir_linea(puesto):
    """Segundo paso del inicio: ¿en qué línea estás? Cada línea muestra si está lista
    o si todavía espera a que el operador llene la corrida."""
    if puesto not in PUESTOS:
        abort(404)
    turno, totales = registro.resumen_turno()
    # Las líneas que el supervisor le asignó a esta persona salen primero
    mias = [] if g.usuario["rol"] in ("supervisor", "admin") else \
        registro.lineas_de_persona(puesto, g.usuario["nombre"])
    if request.args.get("auto") and len(mias) == 1:
        return redirect(url_for("montacargas" if puesto == "montacargas" else "operador", codigo=mias[0]))
    lineas = []
    for l in registro.lineas():
        presentaciones = registro.presentaciones_de_linea(l["id"])
        activa = next((p for p in presentaciones if p["id"] == l["presentacion_activa_id"]), None)
        if not presentaciones:
            estado = "sin"
        elif l["asignado_turno"] != registro.clave_turno() or activa is None:
            estado = "sup"  # falta que el supervisor la asigne en este turno
        elif checklists.estado_linea(l["id"])["estado"] == "cerrada":
            estado = "cerrada"
        elif registro.faltantes_corrida(l, activa):
            estado = "esp"
        else:
            estado = "ok"
        if estado == "sup":
            falta = "Falta: que el supervisor la asigne en «Asignar líneas»"
        elif estado == "esp":
            falta = _que_falta(registro.faltantes_corrida(l, activa))
        elif estado == "cerrada":
            falta = "Para volver a correr: checklist de arranque de línea"
        elif estado == "sin":
            falta = "Falta: darle productos en Administración"
        else:
            falta = "El montacargas ya puede imprimir"
        lineas.append({
            "falta": falta,
            # «Esperando operador», salvo que lo que falte le toque al supervisor
            "espera": "supervisor" if estado == "esp" and "supervisor —" in falta else "operador",
            "linea": l, "estado": estado,
            # Si el supervisor aún no asigna este turno, el producto es el del turno anterior
            "producto": (("Último: " if estado == "sup" else "") + activa["nombre"]) if activa else "",
            "tarimas": totales.get(l["id"], {}).get("tarimas", 0),
            "url": url_for("montacargas" if puesto == "montacargas" else "operador", codigo=l["codigo"]),
            "mia": l["codigo"] in mias,
        })
    return render_template("elegir_linea.html", puesto=puesto, titulo=PUESTOS[puesto], turno=turno,
                           mias=[x for x in lineas if x["mia"]], otras=[x for x in lineas if not x["mia"]],
                           lineas=lineas)


def _que_falta(faltantes):
    """Lo que falta para que una línea quede lista, en corto y diciendo quién lo hace."""
    cortos = {"Arranque": ("operador", "checklist de arranque"), "Color": ("operador", "poner el color"),
              "Operador de la línea": ("supervisor", "asignar el operador"),
              "End line": ("supervisor", "asignar el end line operator"),
              "Producto": ("supervisor", "escoger el producto")}
    por_quien = {}
    for f in faltantes:
        for clave, (quien, texto) in cortos.items():
            if f.startswith(clave):
                por_quien.setdefault(quien, []).append(texto)
    partes = [f"{quien} — {' y '.join(cosas)}" for quien, cosas in por_quien.items()]
    return "Falta: " + "; ".join(partes) if partes else ""


@app.route("/linea/<codigo>")
def montacargas(codigo):
    linea = registro.linea_por_codigo(codigo)
    if linea is None or not linea["activa"]:
        abort(404)
    # El montacarguista hace su checklist de arranque antes de ver la pantalla
    nombre = g.usuario["nombre"]
    if g.usuario["rol"] == "montacargas" and not checklists.persona_activa("montacargas", nombre):
        return redirect(url_for("checklist", rol="montacargas", tipo="arranque",
                                volver=url_for("montacargas", codigo=codigo)))
    turno, totales = registro.resumen_turno()
    ahora = datetime.now()
    presentaciones = registro.presentaciones_de_linea(linea["id"])
    activa = next((p for p in presentaciones if p["id"] == linea["presentacion_activa_id"]), None)
    return render_template(
        "montacargas.html",
        linea=linea,
        lote=registro.lote_de_linea(linea, ahora),
        presentaciones=presentaciones,
        # Solo se imprime el producto que asignó el supervisor, con la línea arrancada
        activa=activa,
        # Más los bins de los fardos rotos (350/4, 154/4, 80/8): producto terminado de la misma corrida
        secundarias=registro.secundarias(presentaciones, activa),
        # Tarimas que dejó incompletas el turno anterior: este turno las termina de llenar
        por_completar=registro.por_completar(linea, activa),
        faltan=registro.faltantes_corrida(linea, activa),
        espera_supervisor=linea["asignado_turno"] != registro.clave_turno(ahora),
        nombre=nombre,
        # El supervisor puede ver la pantalla, pero para imprimir necesita el checklist del montacargas
        checklist_hecho=checklists.persona_activa("montacargas", nombre),
        turno=turno,
        clave_turno=registro.clave_turno(ahora),
        total=totales.get(linea["id"], {}).get("tarimas", 0),
        # Reimprimir solo la última del turno actual (una de otro turno confunde)
        ultima=next((t for t in registro.ultimas(linea["id"], 5)
                     if t["estado"] == "OK" and t["turno"] == turno
                     and t["fecha_turno"] == f"{registro.inicio_turno(ahora):%Y-%m-%d}"), None),
        varias_lineas=len(registro.lineas()) > 1,
        version=registro.version_linea(codigo),
    )


@app.get("/api/linea/<codigo>/version")
def api_version_linea(codigo):
    """La tablet lo consulta cada pocos segundos para saber si el operador cambió algo."""
    version = registro.version_linea(codigo)
    if version is None:
        abort(404)
    return jsonify(version=version)


def _ip_de_la_red():
    """IP de esta PC en la red de la planta (no manda nada por la red)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("10.255.255.255", 1))
            ip = sk.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


@app.route("/menu")
def menu():
    """Todas las pantallas con su código QR, para abrirlas en las tabletas sin escribir la IP."""
    base = request.host_url.rstrip("/")
    if request.host.split(":")[0] in ("localhost", "127.0.0.1"):
        # Abierto en la misma PC: los QR deben llevar la IP de la red para que sirvan en las tabletas
        ip = _ip_de_la_red()
        if ip:
            base = f"{request.scheme}://{ip}:{request.host.split(':')[1] if ':' in request.host else '80'}"
    def enlace(nombre, ruta):
        return {"nombre": nombre, "ruta": ruta, "url": base + ruta, "qr": etiquetas.qr_de_texto(base + ruta)}
    lineas = [
        {"linea": l, "montacargas": enlace("Montacargas", f"/linea/{l['codigo']}"),
         "operador": enlace("Operador", f"/operador/{l['codigo']}")}
        for l in registro.lineas()
    ]
    generales = [
        enlace("Supervisor", "/supervisor"),
        enlace("Tablero", "/"),
        enlace("Administración", "/admin"),
    ]
    return render_template("menu.html", inicio=enlace("Inicio", "/"), lineas=lineas,
                           generales=generales, base=base)


@app.errorhandler(psycopg.OperationalError)
def sin_base_de_datos(error):
    """Si PostgreSQL está apagado, un aviso claro en vez de 'Internal Server Error'."""
    app.logger.error("Sin conexión a la base de datos: %s", error)
    if request.path.startswith("/api/"):
        return jsonify(error="No hay conexión con la base de datos. Avisa a TI."), 503
    return render_template("sin_base.html"), 503


# --- Operador y supervisión ---------------------------------------------------

@app.route("/operador/<codigo>", methods=["GET", "POST"])
def operador(codigo):
    linea = registro.linea_por_codigo(codigo)
    if linea is None:
        abort(404)
    asignada = linea["asignado_turno"] == registro.clave_turno()
    estado = checklists.estado_linea(linea["id"])
    if request.method == "POST":
        if not asignada or estado["estado"] != "abierta":
            return redirect(url_for("operador", codigo=codigo))
        registro.guardar_corrida(codigo, request.form)
        return redirect(url_for("operador", codigo=codigo, guardado=1))

    # Sin arranque de línea en el turno no se capturan datos: primero el checklist
    if asignada and estado["estado"] == "sin_arranque":
        return redirect(url_for("checklist", rol="operador", tipo="arranque", linea=codigo,
                                persona=linea["operador_produccion"],
                                volver=url_for("operador", codigo=codigo)))

    turno, totales = registro.resumen_turno()
    presentaciones = registro.presentaciones_de_linea(linea["id"])
    activa = next((p for p in presentaciones if p["id"] == linea["presentacion_activa_id"]), None)
    hechas = registro.tarimas_del_turno(linea["id"], activa["id"] if activa else None)
    avance = registro.avance_meta(linea, activa, hechas, asignada)
    return render_template(
        "operador.html",
        avance=avance,
        hechas=hechas,
        linea=linea,
        asignada=asignada,
        estado=estado,
        activa=activa,
        faltan=registro.faltantes_corrida(linea, activa),
        lab=laboratorio.estado() if laboratorio.activo() else None,
        lote_auto=registro.lote_automatico(datetime.now()),
        lote_manual=registro.lote_manual_vigente(linea),
        lote=registro.lote_de_linea(linea),
        guardado=request.args.get("guardado") == "1",
        lotes_film=registro.lotes_material_recientes("lote_film"),
        lotes_bale=registro.lotes_material_recientes("lote_bale"),
        turno=turno,
        resumen=totales.get(linea["id"], {"tarimas": 0, "fardos": 0, "libras": 0}),
        ultimas=registro.ultimas(linea["id"], 60 if request.args.get("todas") else 12),
        todas=bool(request.args.get("todas")),
        turnos=registro.resumen_por_turno(date.today() - timedelta(days=6), date.today(), codigo),
        sheets_activo=sheets.activo(),
        sheets_pendientes=sheets.pendientes(),
    )


# --- Checklists ---------------------------------------------------------------

def _volver_seguro(ruta, defecto="/"):
    """Solo rutas de esta misma app (evita mandar a otra página)."""
    return ruta if ruta and ruta.startswith("/") and not ruta.startswith("//") else defecto


@app.route("/checklist/<rol>/<tipo>")
def checklist(rol, tipo):
    if rol not in checklists.PUESTOS or tipo not in ("arranque", "cierre"):
        abort(404)
    linea = None
    if rol == "operador":
        linea = registro.linea_por_codigo(request.args.get("linea", ""))
        if linea is None:
            abort(404)
    turno, _ = registro.resumen_turno()
    volver = _volver_seguro(request.args.get("volver", ""), "/")
    # Al cerrar su turno, el montacarguista y el supervisor salen de la app
    if tipo == "cierre" and rol in ("montacargas", "supervisor") and g.usuario["rol"] == rol:
        volver = url_for("salir")
    # El cierre de línea y el de turno muestran los números del turno (para el SAP)
    cierre = None
    if tipo == "cierre" and rol == "operador":
        cierre = {"resumen": registro.resumen_cierre(linea_id=linea["id"]), "motivos": registro.MOTIVOS_META}
    elif tipo == "cierre" and rol == "supervisor":
        cierre = {"resumen": registro.resumen_cierre(), "pendientes": checklists.pendientes_de_cierre()}
    return render_template(
        "checklist.html",
        cierre=cierre,
        rol=rol, tipo=tipo, linea=linea,
        puesto=checklists.PUESTOS[rol],
        titulo=checklists.nombre_tipo(rol, tipo),
        puntos=checklists.puntos(rol, tipo),
        persona=g.usuario["nombre"],
        volver=volver,
        turno=turno,
    )


@app.post("/api/checklist")
def api_checklist():
    datos = request.get_json(force=True)
    rol = str(datos.get("rol", ""))
    if not auth.puede_alguno(auth.puestos_de_sesion(g.usuario), rol):
        return jsonify(error="Tu usuario no puede llenar este checklist."), 403
    tipo = str(datos.get("tipo", ""))
    motivo = " ".join(str(datos.get("motivo", "")).split())
    comentarios = " ".join(str(datos.get("comentarios", "")).split())
    resumen = None
    if tipo == "cierre" and rol == "operador":
        linea = registro.linea_por_codigo(str(datos.get("linea") or ""))
        if linea is not None:
            resumen = registro.resumen_cierre(linea_id=linea["id"])
            fila = resumen["lineas"][0] if resumen["lineas"] else None
            if fila and fila["meta"] and fila["hechas_meta"] < fila["meta"]:
                if motivo not in registro.MOTIVOS_META:
                    return jsonify(error="No se llegó a la meta: escoge el motivo principal."), 400
                if motivo == "Otro" and not comentarios:
                    return jsonify(error="Escribe en comentarios cuál fue el motivo."), 400
            else:
                motivo = ""
    elif tipo == "cierre" and rol == "supervisor":
        pendientes = checklists.pendientes_de_cierre()
        if (pendientes["lineas"] or pendientes["montacargas"]) and not comentarios:
            return jsonify(error="Quedan líneas o montacargas sin cierre: explica en comentarios por qué."), 400
        resumen = {**registro.resumen_cierre(), "sin_cierre": pendientes}
    try:
        # El checklist queda a nombre de quien entró con su usuario
        checklist_id = checklists.guardar(
            rol, tipo, g.usuario["nombre"],
            datos.get("respuestas") or [], linea_codigo=str(datos.get("linea") or ""),
            comentarios=comentarios, motivo=motivo, resumen=resumen,
        )
    except checklists.ErrorChecklist as error:
        return jsonify(error=str(error)), 400
    # El supervisor cierra el turno: se cierran las sesiones de todos los de ese turno
    if rol == "supervisor" and tipo == "cierre":
        auth.cerrar_turno(g.usuario.get("turno"))
        auth.registrar_acceso("cierre", g.usuario, g.usuario.get("usuario", ""),
                              "Se cerraron las sesiones de todo el turno",
                              request.remote_addr, request.user_agent.string)
    return jsonify(ok=True, id=checklist_id)


# --- Supervisor ---------------------------------------------------------------

@app.route("/supervisor")
def supervisor():
    """El supervisor (con su arranque de turno hecho) asigna a cada línea el producto,
    el operador y los auxiliares, y ve cómo va cada una."""
    nombre = g.usuario["nombre"]
    if not checklists.persona_activa("supervisor", nombre):
        return redirect(url_for("checklist", rol="supervisor", tipo="arranque", volver="/supervisor"))
    turno, totales = registro.resumen_turno()
    clave = registro.clave_turno()
    tarjetas = []
    for l in registro.lineas():
        presentaciones = registro.presentaciones_de_linea(l["id"])
        activa = next((p for p in presentaciones if p["id"] == l["presentacion_activa_id"]), None)
        tarjetas.append({
            "linea": l,
            "presentaciones": presentaciones,
            "activa": activa,
            "asignada": l["asignado_turno"] == clave,
            "usa_tote": any(p["unidad"] == "tote" for p in presentaciones),
            # La Línea 1 no lleva End line operator
            "usa_end_line": l["codigo"] not in LINEAS_SIN_END_LINE
                            and any(p["unidad"] == "tote" for p in presentaciones),
            "estibadores": [e.strip() for e in l["estibadores"].split(",") if e.strip()],
            "estado": checklists.estado_linea(l["id"]),
            "faltan": registro.faltantes_corrida(l, activa),
            "tarimas": totales.get(l["id"], {}).get("tarimas", 0),
        })
    return render_template(
        "supervisor.html",
        entrega=checklists.entrega_anterior(),
        nombre=nombre,
        tarjetas=tarjetas,
        turno=turno,
        turno_n=turno,
        operadores=registro.nombres_por_turno("operador", turno),
        estibadores=registro.nombres_por_turno("estibador", turno),
        montacarguistas=registro.nombres_por_turno("montacargas", turno),
        montacargas=checklists.personas_activas("montacargas"),
        checklists_turno=checklists.del_turno(),
        guardada=request.args.get("guardada", ""),
        error=request.args.get("error", ""),
    )


@app.post("/supervisor/asignar/<codigo>")
def supervisor_asignar(codigo):
    nombre = g.usuario["nombre"]
    if not checklists.persona_activa("supervisor", nombre):
        return redirect(url_for("supervisor"))
    f = request.form
    presentacion = int(f["presentacion"]) if f.get("presentacion", "").isdigit() else None
    estibadores = [e for v in f.getlist("estibadores") for e in v.split(",")]
    try:
        registro.asignar_linea(codigo, presentacion, f.get("operador", ""), estibadores,
                               nombre, f.get("operador_fin_linea", ""), f.get("meta", "0"),
                               f.get("montacarguista", ""))
    except registro.ErrorRegistro as error:
        return redirect(url_for("supervisor", error=f"{codigo}: {error}") + f"#{codigo}")
    return redirect(url_for("supervisor", guardada=codigo) + f"#{codigo}")


@app.route("/operador")
def operador_sin_linea():
    return redirect(url_for("elegir_linea", puesto="operador"))


@app.route("/resumen")
def resumen():
    """Se juntó con el Tablero (líneas) e Indicadores (números)."""
    return redirect(url_for("inicio"))


@app.route("/graficas")
def graficas():
    """Gráficas para el supervisor y el jefe de planta."""
    dias = request.args.get("dias", "14")
    dias = int(dias) if dias in ("7", "14", "30", "60") else 14
    linea = request.args.get("linea", "")
    datos = registro.datos_graficas(dias, linea or None)
    return render_template("graficas.html", datos=datos, dias=dias, linea=linea,
                           todas=registro.lineas(), turno=registro.resumen_turno()[0])


@app.route("/desempeno")
def desempeno():
    """KPIs por operador: cumplimiento de meta, toneladas, ritmo, incompletas y motivos."""
    dias = request.args.get("dias", "30")
    dias = int(dias) if dias in ("1", "7", "30", "90") else 30
    linea = request.args.get("linea", "")
    turno = registro._turno_valido(request.args.get("turno"))
    operador = request.args.get("operador", "").strip()
    datos = registro.datos_desempeno(dias, linea or None, turno, operador or None)
    if operador and not datos["ficha"]:
        operador = ""
        datos = registro.datos_desempeno(dias, linea or None, turno, None)
    return render_template("desempeno.html", d=datos, dias=dias, linea=linea, turno=turno,
                           operador=operador, todas=registro.lineas())


@app.route("/api/graficas")
def api_graficas():
    dias = request.args.get("dias", "14")
    dias = int(dias) if dias in ("7", "14", "30", "60") else 14
    return registro.datos_graficas(dias, request.args.get("linea") or None)


@app.route("/excel")
def descargar_excel():
    try:
        desde = datetime.strptime(request.args.get("desde", ""), "%Y-%m-%d")
        hasta = datetime.strptime(request.args.get("hasta", ""), "%Y-%m-%d")
    except ValueError:
        desde = hasta = datetime.combine(date.today(), datetime.min.time())
    linea = request.args.get("linea") or None
    archivo = registro.exportar_excel(desde, hasta, linea)
    nombre = f"tarimas_{linea or 'todas'}_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx"
    return send_file(archivo, as_attachment=True, download_name=nombre)


@app.route("/etiqueta/<folio>")
def etiqueta(folio):
    tarima = registro.buscar_tarima(folio)
    if tarima is None:
        abort(404)
    return render_template(
        "etiqueta.html",
        t=tarima,
        qr=etiquetas.qr_base64(tarima),
        auto=request.args.get("auto") == "1",
        volver=request.args.get("volver", ""),
    )


# --- Acciones (las llama la tablet) -----------------------------------------

def _imprimir(tarima):
    """Imprime directo si la línea tiene impresora (IP o impresora de la PC); si no,
    la tablet abre la etiqueta."""
    ip = registro.impresora_de_tarima(tarima["folio"])
    if ip:
        ok, mensaje = etiquetas.imprimir_directo(tarima, ip)
        return {"impreso": ok, "mensaje": mensaje}
    return {"impreso": False, "mensaje": "abrir_etiqueta"}


@app.post("/api/tarima")
def api_registrar():
    datos = request.get_json(force=True)
    fardos = datos.get("fardos")
    # Aviso de posible tarima repetida: si se imprimió otra hace menos de 60 s, se pide confirmar
    if not datos.get("confirmar_duplicado"):
        reciente = registro.ultima_reciente(str(datos.get("linea", "")), 60,
                                           int(datos.get("presentacion_id") or 0) or None)
        if reciente:
            return jsonify(duplicado=True, **reciente), 409
    try:
        tarima = registro.registrar_tarima(
            datos.get("linea", ""),
            int(datos.get("presentacion_id", 0)),
            int(fardos) if fardos is not None else None,
            montacarguista=g.usuario["nombre"],
            bolsas=int(datos["bolsas"]) if datos.get("bolsas") is not None else None,
            libras=int(datos["libras"]) if datos.get("libras") not in (None, "") else None,
            sello=str(datos.get("sello", "")),
            comentarios=str(datos.get("comentarios", ""))[:500],
        )
    except (registro.ErrorRegistro, ValueError) as error:
        return jsonify(error=str(error)), 400
    sheets.avisar()
    return jsonify(tarima=tarima, **_imprimir(tarima))


@app.post("/api/completar/<folio>")
def api_completar(folio):
    """El turno que corre termina de llenar una tarima incompleta del turno anterior."""
    try:
        tarima = registro.completar_tarima(folio, g.usuario["nombre"])
    except registro.ErrorRegistro as error:
        return jsonify(error=str(error)), 400
    sheets.avisar()
    return jsonify(tarima=tarima, **_imprimir(tarima))


@app.post("/api/reimprimir/<folio>")
def api_reimprimir(folio):
    tarima = registro.buscar_tarima(folio)
    if tarima is None:
        return jsonify(error="Tarima no encontrada"), 404
    return jsonify(tarima=tarima, **_imprimir(tarima))


@app.post("/api/corregir")
def api_corregir():
    """Corrige datos de varias tarimas (mismo número) y reimprime sus etiquetas."""
    datos = request.get_json(force=True)
    try:
        tarimas = registro.corregir_tarimas(
            datos.get("folios") or [], datos.get("cambios") or {}, str(datos.get("motivo", "")),
            usuario=g.usuario["nombre"],
        )
    except registro.ErrorRegistro as error:
        return jsonify(error=str(error)), 400
    sheets.avisar()
    return jsonify(tarimas=[{"tarima": t, **_imprimir(t)} for t in tarimas])


# Anular ya no aparece en las pantallas: queda solo para administración
# (la ruta empieza con /admin, así que pide usuario y contraseña).
@app.post("/admin/api/anular/<folio>")
def api_anular(folio):
    if registro.anular_tarima(folio):
        sheets.avisar()
        return jsonify(ok=True)
    return jsonify(error="Tarima no encontrada o ya anulada"), 404


# --- Administración -----------------------------------------------------------

@app.route("/admin")
def admin():
    return render_template(
        "admin.html",
        lineas=registro.lineas(solo_activas=False),
        presentaciones=registro.presentaciones(solo_activas=False),
        asignaciones=registro.asignaciones(),
        mensaje=request.args.get("mensaje", ""),
        hoy=date.today().isoformat(),
    )


@app.route("/admin/personas", methods=["GET", "POST"])
def admin_personas():
    if request.method == "POST":
        try:
            # Se pueden pegar varios nombres, uno por renglón
            for nombre in request.form.get("nombres", "").splitlines():
                if nombre.strip():
                    registro.agregar_persona(nombre, request.form.get("rol", ""), request.form.get("turno"))
        except ValueError as error:
            return redirect(url_for("admin_personas", mensaje=str(error)))
        return redirect(url_for("admin_personas", mensaje="Personal guardado"))
    return render_template(
        "admin_personas.html",
        personas=registro.personas(solo_activas=False),
        roles=registro.ROLES,
        mensaje=request.args.get("mensaje", ""),
    )


@app.route("/admin/personas/<int:persona_id>/acceso", methods=["GET", "POST"])
def admin_persona_acceso(persona_id):
    persona = next((p for p in registro.personas(solo_activas=False) if p["id"] == persona_id), None)
    if persona is None:
        abort(404)
    error = ""
    if request.method == "POST":
        try:
            if request.form.get("datos") == "1":
                registro.editar_persona(persona_id, request.form.get("nombre", ""), request.form.getlist("puestos"),
                                        request.form.get("turno"))
                return redirect(url_for("admin_persona_acceso", persona_id=persona_id, aviso="Datos guardados"))
            if request.form.get("unir"):
                dejar, quitar = registro.unir_personas(persona_id, int(request.form["unir"]))
                return redirect(url_for("admin_persona_acceso", persona_id=persona_id,
                                        aviso=f"Se unió «{quitar}» con «{dejar}»: ahora es una sola persona"))
            if request.form.get("quitar") == "1":
                auth.quitar_acceso(persona_id)
                return redirect(url_for("admin_personas", mensaje=f"{persona['nombre']} ya no puede entrar"))
            auth.guardar_acceso(persona_id, request.form.get("usuario", ""), request.form.get("clave", ""))
            return redirect(url_for("admin_personas", mensaje=f"Acceso de {persona['nombre']} guardado"))
        except (auth.ErrorUsuario, ValueError) as e:
            error = str(e)
    sugerido = persona["usuario"] or "".join(
        c for c in (persona["nombre"].split()[0] + (persona["nombre"].split()[-1][:1] if len(persona["nombre"].split()) > 1 else "")).lower()
        if c.isalnum())
    otras = [p for p in registro.personas(solo_activas=False) if p["id"] != persona_id]
    return render_template("admin_acceso.html", persona=persona, sugerido=sugerido, error=error,
                           aviso=request.args.get("aviso", ""), otras=otras,
                           roles=registro.ROLES, minimo=auth.CLAVE_MINIMA)


@app.post("/admin/personas/<int:persona_id>/borrar")
def admin_persona_borrar(persona_id):
    nombre = registro.borrar_persona(persona_id)
    return redirect(url_for("admin_personas", mensaje=f"Se borró a {nombre}" if nombre else "Esa persona ya no existe"))


@app.post("/admin/personas/<int:persona_id>/activa")
def admin_persona_activa(persona_id):
    registro.cambiar_persona_activa(persona_id, request.form.get("activa") == "1")
    return redirect(url_for("admin_personas"))


@app.route("/admin/linea", methods=["GET", "POST"])
@app.route("/admin/linea/<int:linea_id>", methods=["GET", "POST"])
def admin_linea(linea_id=None):
    if request.method == "POST":
        try:
            registro.guardar_linea(request.form, linea_id)
        except Exception as error:
            return redirect(url_for("admin", mensaje=f"No se guardó la línea: {error}"))
        return redirect(url_for("admin", mensaje="Línea guardada"))
    linea = None
    if linea_id:
        linea = next((l for l in registro.lineas(False) if l["id"] == linea_id), None)
    return render_template("admin_linea.html", linea=linea, impresoras=etiquetas.impresoras_windows())


@app.post("/admin/linea/<int:linea_id>/borrar")
def admin_linea_borrar(linea_id):
    try:
        mensaje = f"Se borró {registro.borrar_linea(linea_id)}"
    except ValueError as error:
        mensaje = str(error)
    return redirect(url_for("admin", mensaje=mensaje))


@app.post("/admin/presentacion/<int:presentacion_id>/borrar")
def admin_presentacion_borrar(presentacion_id):
    try:
        mensaje = f"Se borró «{registro.borrar_presentacion(presentacion_id)}»"
    except ValueError as error:
        mensaje = str(error)
    return redirect(url_for("admin", mensaje=mensaje))


@app.route("/admin/presentacion", methods=["GET", "POST"])
@app.route("/admin/presentacion/<int:presentacion_id>", methods=["GET", "POST"])
def admin_presentacion(presentacion_id=None):
    if request.method == "POST":
        lineas_ids = [int(x) for x in request.form.getlist("lineas")]
        try:
            registro.guardar_presentacion(request.form, lineas_ids, presentacion_id)
        except Exception as error:
            return redirect(url_for("admin", mensaje=f"No se guardó la presentación: {error}"))
        return redirect(url_for("admin", mensaje="Presentación guardada"))

    presentacion = None
    if presentacion_id:
        presentacion = next(
            (p for p in registro.presentaciones(False) if p["id"] == presentacion_id), None
        )
    asignadas = {
        lid for lid, pids in registro.asignaciones().items() if presentacion_id in pids
    }
    return render_template(
        "admin_presentacion.html",
        p=presentacion,
        lineas=registro.lineas(solo_activas=False),
        asignadas=asignadas,
    )


@app.route("/admin/checklists", methods=["GET", "POST"])
def admin_checklists():
    if request.method == "POST":
        try:
            for texto in request.form.get("textos", "").splitlines():
                if texto.strip():
                    checklists.agregar_punto(request.form.get("rol", ""), request.form.get("tipo", ""), texto)
        except checklists.ErrorChecklist as error:
            return redirect(url_for("admin_checklists", mensaje=str(error)))
        return redirect(url_for("admin_checklists", mensaje="Puntos agregados"))
    return render_template(
        "admin_checklists.html",
        puntos=checklists.puntos(solo_activos=False),
        puestos=checklists.PUESTOS,
        tipos=checklists.TIPOS,
        mensaje=request.args.get("mensaje", ""),
    )


@app.post("/admin/checklists/<int:punto_id>/activo")
def admin_checklist_activo(punto_id):
    checklists.cambiar_punto_activo(punto_id, request.form.get("activo") == "1")
    return redirect(url_for("admin_checklists"))


@app.route("/admin/laboratorio", methods=["GET", "POST"])
def admin_laboratorio():
    """Enlace con la hoja del laboratorio (color, humedad, silo) en Google Sheets."""
    error = aviso = ""
    if request.method == "POST":
        try:
            laboratorio.guardar_configuracion(request.form.get("url"), request.form.get("clave"))
            aviso = "Guardado."
        except ValueError as e:
            error = str(e)
        if not error and laboratorio.activo():
            estado = laboratorio.actualizar()
            if estado["error"]:
                error = f"Se guardó, pero la hoja no respondió: {estado['error']}"
            else:
                aviso = "Guardado. La hoja respondió bien y el color ya se puso en las líneas automáticas."
    return render_template(
        "admin_laboratorio.html",
        conf=laboratorio.configuracion(),
        estado=laboratorio.estado() if laboratorio.activo() else None,
        lineas=registro.lineas(False),
        error=error, aviso=aviso,
    )




@app.route("/admin/control", methods=["GET", "POST"])
def admin_control():
    """Enlace con el Control de producción (Google Sheets): cada tarima se escribe en su pestaña."""
    error = aviso = ""
    prueba = None
    accion = request.form.get("accion", "")
    if request.method == "POST":
        try:
            if accion == "guardar":
                sheets.guardar_configuracion(request.form.get("url"), request.form.get("clave"))
                aviso = "Guardado. Se dejó de mandar a la hoja." if not sheets.activo() else "Guardado."
            if accion in ("guardar", "probar") and sheets.activo():
                prueba = sheets.probar(registro.productos_para_hoja())
                aviso = "La hoja respondió bien. Abajo está dónde cae cada producto."
            elif accion == "reintentar":
                sheets.vaciar_cola()
                aviso = "Listo. Revisa abajo si quedó algo por subir."
            elif accion == "dia":
                fecha = date.fromisoformat(request.form.get("fecha", ""))
                n = registro.mandar_dia_a_hoja(fecha)
                sheets.avisar()
                aviso = f"Se mandaron {n} tarimas del {fecha:%d/%m/%Y} a la cola. Se suben en unos segundos."
        except ValueError as e:
            error = str(e) or "Dato no válido."
        except RuntimeError as e:
            error = f"La hoja no respondió bien: {e}"
    return render_template("admin_control.html", conf=sheets.configuracion(), est=sheets.estado(),
                           pendientes=sheets.pendientes(), prueba=prueba, error=error, aviso=aviso,
                           hoy=registro.dia_produccion(datetime.now()).isoformat())


if __name__ == "__main__":
    sheets.iniciar_reintentos()
    laboratorio.iniciar()
    # host="0.0.0.0" permite que las tabletas se conecten por la red de la planta.
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
