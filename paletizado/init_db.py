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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepara la base de datos de tarimas")
    parser.add_argument("--importar", metavar="CSV", help="CSV de la versión anterior")
    args = parser.parse_args()

    with db.conectar() as con:
        crear_tablas(con)
        datos_iniciales(con)
        if args.importar:
            importar_csv(con, args.importar)
    print("Base de datos lista.")
