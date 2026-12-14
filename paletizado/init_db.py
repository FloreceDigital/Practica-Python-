"""
Prepara la base de datos PostgreSQL.

    python init_db.py                          crea las tablas y datos iniciales
    python init_db.py --importar archivo.csv   además pasa tarimas de la versión anterior (CSV)

Se puede correr las veces que sea: no borra ni duplica nada.
"""

import argparse
import csv
import os
from datetime import datetime
from decimal import Decimal

import db

CARPETA = os.path.dirname(os.path.abspath(__file__))


def crear_tablas(con):
    with open(os.path.join(CARPETA, "esquema.sql"), encoding="utf-8") as f:
        con.execute(f.read())
    print("Tablas listas.")


def datos_iniciales(con):
    """Si la base está vacía, da de alta las 6 líneas y la presentación 10/4 lb."""
    if con.execute("SELECT count(*) AS n FROM lineas").fetchone()["n"] == 0:
        for n in range(1, 7):
            con.execute(
                "INSERT INTO lineas (codigo, nombre) VALUES (%s, %s)", (f"L{n}", f"Línea {n}")
            )
        print("Se dieron de alta las líneas L1 a L6.")

    if con.execute("SELECT count(*) AS n FROM presentaciones").fetchone()["n"] == 0:
        pid = con.execute(
            """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
                   libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima)
               VALUES ('25000307', '10/4 lb', 'ZULKA PURE CANE SUGAR 10/4 LBS', '25000307',
                       4, 10, 56) RETURNING id"""
        ).fetchone()["id"]
        con.execute(
            """INSERT INTO linea_presentacion (linea_id, presentacion_id)
               SELECT id, %s FROM lineas WHERE codigo = 'L4'""",
            (pid,),
        )
        print("Se dio de alta la presentación 25000307 ZULKA PURE CANE SUGAR 10/4 LBS (asignada a L4).")

    # 5/8 lb (25000313): fardo de 5 bolsas de 8 lb, Líneas 2 y 3. Dos tamaños de tarima:
    # 54 fardos (6 camas de 9) = 2,160 lb y 60 fardos = 2,400 lb
    # Bases creadas antes de tener el código SAP del 5/8
    con.execute(
        """UPDATE presentaciones SET codigo_sap = '25000313', nombre = '5/8 lb (54 fardos)'
           WHERE clave = '5-8LB' AND codigo_sap = ''"""
    )
    for clave, nombre, fardos in (("5-8LB", "5/8 lb (54 fardos)", 54), ("5-8LB-60", "5/8 lb (60 fardos)", 60)):
        nueva = con.execute(
            """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
                   libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima)
               VALUES (%s, %s, 'ZULKA PURE CANE SUGAR 5/8 LBS', '25000313', 8, 5, %s)
               ON CONFLICT (clave) DO NOTHING RETURNING id""",
            (clave, nombre, fardos),
        ).fetchone()
        if nueva:
            print(f"Se dio de alta la presentación {nombre} (asignada a L2 y L3).")
    # Asegura que las dos del 5/8 estén en L2 y L3 (antes solo estaba en L2)
    con.execute(
        """INSERT INTO linea_presentacion (linea_id, presentacion_id)
           SELECT l.id, p.id FROM lineas l, presentaciones p
           WHERE l.codigo IN ('L2', 'L3') AND p.clave IN ('5-8LB', '5-8LB-60')
           ON CONFLICT DO NOTHING"""
    )

    # 80/8 lb (25000325): bin de 80 bolsas de 8 lb (640 lb), Líneas 2 y 3
    nueva = con.execute(
        """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
               libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima, unidad)
           VALUES ('25000325', '80/8 lb', 'ZULKA PURE CANE SUGAR 80/8 LBS', '25000325',
                   8, 80, 1, 'bin')
           ON CONFLICT (clave) DO NOTHING RETURNING id"""
    ).fetchone()
    if nueva:
        con.execute(
            """INSERT INTO linea_presentacion (linea_id, presentacion_id)
               SELECT id, %s FROM lineas WHERE codigo IN ('L2', 'L3')""",
            (nueva["id"],),
        )
        print("Se dio de alta la presentación 80/8 lb (bin, asignada a L2 y L3).")

    # 350/4 lb: bin de 350 bolsas de 4 lb (1,400 lb), se corre en las Líneas 4 y 2
    nueva = con.execute(
        """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
               libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima, unidad)
           VALUES ('25000312', '350/4 lb', 'ZULKA PURE CANE SUGAR 350/4 LBS BIN', '25000312',
                   4, 350, 1, 'bin')
           ON CONFLICT (clave) DO NOTHING RETURNING id"""
    ).fetchone()
    if nueva:
        con.execute(
            """INSERT INTO linea_presentacion (linea_id, presentacion_id)
               SELECT id, %s FROM lineas WHERE codigo IN ('L4', 'L2')""",
            (nueva["id"],),
        )
        print("Se dio de alta la presentación 350/4 lb (bin, asignada a L4 y L2).")

    # 4/10 lb (25000308): caja de 4 bolsas de 10 lb, Línea 3. Dos tamaños de tarima:
    # 44 cajas (4 pisos de 11) = 1,760 lb y 55 cajas (5 pisos de 11) = 2,200 lb
    for clave, nombre, cajas in (("4-10LB", "4/10 lb (44 cajas)", 44), ("4-10LB-55", "4/10 lb (55 cajas)", 55)):
        nueva = con.execute(
            """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
                   libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima, unidad)
               VALUES (%s, %s, 'ZULKA PURE CANE SUGAR 4/10 LBS', '25000308', 10, 4, %s, 'caja')
               ON CONFLICT (clave) DO NOTHING RETURNING id""",
            (clave, nombre, cajas),
        ).fetchone()
        if nueva:
            con.execute(
                """INSERT INTO linea_presentacion (linea_id, presentacion_id)
                   SELECT id, %s FROM lineas WHERE codigo = 'L3'""",
                (nueva["id"],),
            )
            print(f"Se dio de alta la presentación {nombre} (asignada a L3).")
    # Bases creadas antes de tener el código SAP del 4/10
    con.execute(
        """UPDATE presentaciones SET codigo_sap = '25000308', nombre = '4/10 lb (44 cajas)'
           WHERE clave = '4-10LB' AND codigo_sap = ''"""
    )


    # 50 lb industrial (25000902 CANE STAR): bolsas sueltas en la tarima, Línea 5.
    # 50 bolsas de 50 lb = 2,500 lb. Incompleta: se cuentan las bolsas.
    nueva = con.execute(
        """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
               libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima, unidad)
           VALUES ('25000902', '50 lb Cane Star', 'CANE STAR GRANULATED CANE SUGAR 50 LBS', '25000902',
                   50, 1, 50, 'bolsa')
           ON CONFLICT (clave) DO NOTHING RETURNING id"""
    ).fetchone()
    if nueva:
        con.execute(
            """INSERT INTO linea_presentacion (linea_id, presentacion_id)
               SELECT id, %s FROM lineas WHERE codigo = 'L5'""",
            (nueva["id"],),
        )
        print("Se dio de alta la presentación 50 lb Cane Star (bolsa suelta, asignada a L5).")

    # Tote / super sack de 2,000 lb (25000907 CANE STAR, industrial), Línea 1
    nueva = con.execute(
        """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
               libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima, unidad)
           VALUES ('25000907', 'Tote 2000 lb Cane Star', 'CANE STAR GRANULATED CANE SUGAR 2000 LB',
                   '25000907', 2000, 1, 1, 'tote')
           ON CONFLICT (clave) DO NOTHING RETURNING id"""
    ).fetchone()
    if nueva:
        con.execute(
            """INSERT INTO linea_presentacion (linea_id, presentacion_id)
               SELECT id, %s FROM lineas WHERE codigo = 'L1'""",
            (nueva["id"],),
        )
        print("Se dio de alta la presentación Tote 2000 lb Cane Star (asignada a L1).")

    catalogo_real(con)

    # Checklists de ejemplo (solo si no hay ninguno). Se cambian en /admin/checklists.
    if con.execute("SELECT count(*) AS n FROM checklist_puntos").fetchone()["n"] == 0:
        for rol, tipo, puntos in PUNTOS_EJEMPLO:
            for orden, texto in enumerate(puntos, 1):
                con.execute(
                    "INSERT INTO checklist_puntos (rol, tipo, texto, orden) VALUES (%s, %s, %s, %s)",
                    (rol, tipo, texto, orden),
                )
        print("Se dieron de alta los checklists de ejemplo (edítalos en /admin/checklists).")


# Puntos de ejemplo: se reemplazan por los checklists reales de la planta desde /admin/checklists
PUNTOS_EJEMPLO = [
    ("supervisor", "arranque", [
        "Personal completo y con su equipo de protección (EPP)",
        "Revisé los pendientes que dejó el turno anterior",
        "Producto, operador y auxiliares de cada línea definidos",
        "Áreas en orden de limpieza e inocuidad (BPM)",
    ]),
    ("supervisor", "cierre", [
        "Todas las líneas hicieron su cierre o quedaron entregadas",
        "Revisé la producción del turno en el resumen",
        "Entregué el turno con sus pendientes al siguiente supervisor",
    ]),
    ("operador", "arranque", [
        "Línea limpia y sin material del producto anterior",
        "Detector de metales probado con los patrones",
        "Báscula verificada",
        "Material de empaque correcto y lotes anotados",
        "Codificador imprimiendo el lote y la fecha correctos",
        "Guardas en su lugar y paros de emergencia funcionando",
    ]),
    ("operador", "cierre", [
        "Línea limpia",
        "Material de empaque sobrante regresado o identificado",
        "Tarimas incompletas identificadas",
        "Novedades del turno avisadas al supervisor",
    ]),
    ("montacargas", "arranque", [
        "Llantas en buen estado",
        "Frenos y freno de mano funcionan",
        "Claxon, luces y alarma de reversa funcionan",
        "Horquillas y cadenas sin daño",
        "Batería o gas sin fugas y con carga suficiente",
        "Cinturón de seguridad funciona",
    ]),
    ("montacargas", "cierre", [
        "Montacargas estacionado en su lugar con las horquillas abajo",
        "Puesto a cargar o con gas para el siguiente turno",
        "Reporté cualquier falla al supervisor",
    ]),
]


def importar_csv(con, ruta):
    """Pasa las tarimas del CSV de la versión anterior (una sola línea)."""
    importadas = 0
    with open(ruta, newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if con.execute(
                "SELECT 1 FROM tarimas WHERE folio = %s", (fila["folio"],)
            ).fetchone():
                continue  # ya estaba

            codigo = fila["folio"].split("-")[0]
            linea = con.execute(
                "SELECT id FROM lineas WHERE codigo = %s", (codigo,)
            ).fetchone()
            if linea is None:
                linea = con.execute(
                    "INSERT INTO lineas (codigo, nombre) VALUES (%s, %s) RETURNING id",
                    (codigo, fila["linea"]),
                ).fetchone()

            fardos, bolsas = int(fila["fardos"]), int(fila["bolsas"])
            pres = con.execute(
                "SELECT id FROM presentaciones WHERE nombre = %s AND descripcion = %s",
                (fila["presentacion"], fila["descripcion"]),
            ).fetchone()
            if pres is None:
                print(f"  Se omite {fila['folio']}: no existe la presentación "
                      f"'{fila['presentacion']} - {fila['descripcion']}'. Dala de alta y vuelve a importar.")
                continue

            numero = int(fila["folio"].split("-")[-1])
            con.execute(
                """INSERT INTO tarimas (folio, linea_id, numero, presentacion_id, presentacion,
                       descripcion, fecha_hora, turno, lote, fardos, bolsas, libras, completa,
                       estado, registro_por)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    fila["folio"], linea["id"], numero, pres["id"], fila["presentacion"],
                    fila["descripcion"],
                    datetime.strptime(f"{fila['fecha']} {fila['hora']}", "%Y-%m-%d %H:%M:%S"),
                    int(fila["turno"]), fila["lote"], fardos, bolsas, Decimal(fila["libras"]),
                    fila["completa"] == "SI", fila["estado"], fila.get("registro_por") or "Montacargas",
                ),
            )
            # Que el consecutivo siga después del folio más alto importado
            con.execute(
                "UPDATE lineas SET ultimo_folio = GREATEST(ultimo_folio, %s) WHERE id = %s",
                (numero, linea["id"]),
            )
            importadas += 1
    print(f"Tarimas importadas del CSV: {importadas}")


# Catálogo real de la planta (Control de Producción Diaria), con las líneas donde
# corre cada producto. Si el producto ya existe no se modifica.
# (clave, nombre, descripción, SAP, lb por bolsa, bolsas por fardo/caja/bin,
#  fardos/cajas/bolsas por tarima, unidad, líneas)
CATALOGO = [
    # Línea 1: super sacks de 2000 lb, 1 ton y 1.5 ton. Línea 6: recuperado en super sack.
    ("25000907", "Tote 2000 lb Cane Star", "CANE STAR GRANULATED CANE SUGAR 2000 LB", "25000907", 2000, 1, 1, "tote", ("L1", "L6")),
    ("25000319", "Tote 2000 lb Zulka Evaporated", "ZULKA EVAPORATED CANE SUGAR 2000 LBS", "25000319", 2000, 1, 1, "tote", ("L1", "L6")),
    ("25000905", "1 ton (2204 lb) Cane Star", "CANE STAR GRANULATED CANE SUGAR 2204 LBS", "25000905", 2204, 1, 1, "tote", ("L1",)),
    ("25000316", "1 ton (2204 lb) Zulka Evaporated", "ZULKA EVAPORATED CANE SUGAR 2204 LBS", "25000316", 2204, 1, 1, "tote", ("L1", "L6")),
    ("25000330", "1 ton (2204 lb) Zulka Bakers", "ZULKA BAKERS 2204 LB", "25000330", 2204, 1, 1, "tote", ("L1",)),
    ("25000318", "1.5 ton (3307 lb) Zulka Evaporated", "ZULKA EVAPORATED CANE SUGAR 3307 LBS", "25000318", 3307, 1, 1, "tote", ("L1", "L6")),
    ("25000904", "1.5 ton (3307 lb) Cane Star", "CANE STAR GRANULATED CANE SUGAR 3307 LBS", "25000904", 3307, 1, 1, "tote", ("L1",)),
    # Líneas 2 y 3: 10, 8, 6 y 4 lb
    ("4-10LB", "4/10 lb (44 cajas)", "ZULKA PURE CANE SUGAR 4/10 LBS", "25000308", 10, 4, 44, "caja", ("L2", "L3")),
    ("4-10LB-55", "4/10 lb (55 cajas)", "ZULKA PURE CANE SUGAR 4/10 LBS", "25000308", 10, 4, 55, "caja", ("L2", "L3")),
    ("5-8LB", "5/8 lb (54 fardos)", "ZULKA PURE CANE SUGAR 5/8 LBS", "25000313", 8, 5, 54, "fardo", ("L2", "L3")),
    ("5-8LB-60", "5/8 lb (60 fardos)", "ZULKA PURE CANE SUGAR 5/8 LBS", "25000313", 8, 5, 60, "fardo", ("L2", "L3")),
    ("25000325", "80/8 lb", "ZULKA PURE CANE SUGAR 80/8 LBS", "25000325", 8, 80, 1, "bin", ("L2", "L3")),
    ("25000310", "5/6 lb", "ZULKA PURE CANE SUGAR 5/6 LBS", "25000310", 6, 5, 54, "caja", ("L2", "L3")),
    # 4 lb: Líneas 2, 3 y 4 (fardo sin charola y caja con charola); bins solo en la 4
    ("25000307", "10/4 lb", "ZULKA PURE CANE SUGAR 10/4 LBS", "25000307", 4, 10, 56, "fardo", ("L2", "L3", "L4")),
    ("25000309", "6/4 lb charola (88 cajas)", "ZULKA PURE CANE SUGAR 6/4 LBS", "25000309", 4, 6, 88, "caja", ("L2", "L3", "L4")),
    ("25000309-77", "6/4 lb charola (77 cajas)", "ZULKA PURE CANE SUGAR 6/4 LBS", "25000309", 4, 6, 77, "caja", ("L2", "L3", "L4")),
    ("25000311", "154/4 lb", "ZULKA PURE CANE SUGAR 154/4 LBS", "25000311", 4, 154, 1, "bin", ("L4",)),
    ("25000312", "350/4 lb", "ZULKA PURE CANE SUGAR 350/4 LBS BIN", "25000312", 4, 350, 1, "bin", ("L4",)),
    # Línea 5: 50 lb y 25 lb (bolsa suelta en la tarima)
    ("25000902", "50 lb Cane Star", "CANE STAR GRANULATED CANE SUGAR 50 LBS", "25000902", 50, 1, 50, "bolsa", ("L5",)),
    ("25000331", "50 lb Zulka Evaporated", "ZULKA EVAPORATED CANE SUGAR 50 LB", "25000331", 50, 1, 50, "bolsa", ("L5",)),
    ("25000915", "50 lb Pure Cane", "PURE CANE GRANULATED 50 LB", "25000915", 50, 1, 50, "bolsa", ("L5",)),
    ("25000305", "25 lb Zulka", "ZULKA PURE CANE SUGAR 25 LBS", "25000305", 25, 1, 91, "bolsa", ("L5",)),
    ("25000910", "25 lb Cane Star", "CANE STAR GRANULATED 25 LBS", "25000910", 25, 1, 91, "bolsa", ("L5",)),
    ("25000914", "25 lb Pure Cane", "PURE CANE GRANULATED 25 LB", "25000914", 25, 1, 91, "bolsa", ("L5",)),
]


def catalogo_real(con):
    """Da de alta los productos reales. Las líneas de cada producto se acomodan
    solo la primera vez; después se cambian en Administración y aquí no se tocan."""
    nuevos = 0
    for clave, nombre, desc, sap, lb, por, tarima, unidad, _lineas in CATALOGO:
        fila = con.execute(
            """INSERT INTO presentaciones (clave, nombre, descripcion, codigo_sap,
                   libras_por_bolsa, bolsas_por_fardo, fardos_por_tarima, unidad)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (clave) DO NOTHING RETURNING id""",
            (clave, nombre, desc, sap, lb, por, tarima, unidad),
        ).fetchone()
        nuevos += bool(fila)
    if nuevos:
        print(f"Se dieron de alta {nuevos} productos del catálogo real.")

    if con.execute("SELECT 1 FROM ajustes WHERE clave = 'catalogo_lineas'").fetchone():
        return
    claves = [c[0] for c in CATALOGO]
    con.execute(
        """DELETE FROM linea_presentacion lp USING presentaciones p
           WHERE p.id = lp.presentacion_id AND p.clave = ANY(%s)""",
        (claves,),
    )
    for clave, *_resto, lineas in CATALOGO:
        con.execute(
            """INSERT INTO linea_presentacion (linea_id, presentacion_id)
               SELECT l.id, p.id FROM lineas l, presentaciones p
               WHERE l.codigo = ANY(%s) AND p.clave = %s
               ON CONFLICT DO NOTHING""",
            (list(lineas), clave),
        )
    con.execute("INSERT INTO ajustes (clave, valor) VALUES ('catalogo_lineas', '1')")
    print("Se acomodaron los productos en sus líneas (L1 super sacks, L2-L3 10/8/6/4 lb, "
          "L4 4 lb y bins, L5 50 y 25 lb, L6 recuperado).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepara la base de datos de tarimas")
    parser.add_argument("--importar", metavar="CSV", help="CSV de la versión anterior")
    args = parser.parse_args()

    with db.conectar() as con:
        crear_tablas(con)
        datos_iniciales(con)
        if args.importar:
            importar_csv(con, args.importar)
    # Personas repetidas por puesto (de versiones anteriores): una sola con varios puestos
    import registro
    for dejar, quitar in registro.unir_repetidos():
        print(f"Se unió «{quitar}» con «{dejar}» (misma persona, varios puestos).")
    print("Base de datos lista.")
