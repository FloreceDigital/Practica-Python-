"""
Genera e imprime la etiqueta (papeleta) de cada tarima.

Formas de imprimir (se escoge por línea en /admin):
1. Zebra en la red: se escribe su IP y se le manda el ZPL directo.
2. Impresora instalada en la PC (Windows): se escoge por nombre. Si es Zebra
   («ZDesigner…») se le manda ZPL; si es una impresora normal de papel, la PC
   dibuja la papeleta y la imprime de 4 x 6 pulgadas en la hoja.
3. Sin impresora: la tablet abre la etiqueta en el navegador.
"""

import base64
import io
import socket

import qrcode

import config


def texto_qr(tarima):
    """Lo que lleva el código QR: los datos de la tarima con su nombre, en un solo renglón,
    para que cualquier celular los muestre completos al escanearlo."""
    unidad = tarima.get("unidad", "fardo")
    if unidad == "tote":
        cantidad = "Super sack"
    elif unidad in ("bin", "bolsa"):
        cantidad = f"Bolsas {tarima.get('bolsas', '')}"
    else:
        cantidad = f"{'Cajas' if unidad == 'caja' else 'Fardos'} {tarima.get('fardos', '')}"
    partes = [
        f"Tarima {tarima['folio']}",
        f"SAP {tarima['codigo_sap']}",
        f"Lote {tarima['lote']}",
        f"Pallet {tarima['numero_pallet']}",
        cantidad,
        f"Libras {tarima['libras']}",
        # El color va solo en el QR (para la planta), no impreso en la papeleta del cliente
        f"Color {tarima.get('color') or '-'}",
        f"Fecha {tarima['fecha']} Turno {tarima['turno']}",
    ]
    # Sin ^ ni ~: la impresora Zebra los toma como órdenes
    return " / ".join(partes).replace("^", "").replace("~", "")


def qr_de_texto(texto):
    """QR de cualquier texto (por ejemplo una dirección), como PNG en base64."""
    imagen = qrcode.make(texto, box_size=6, border=2)
    buffer = io.BytesIO()
    imagen.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def qr_base64(tarima):
    """Imagen PNG del QR en base64, para mostrarla en la etiqueta HTML."""
    imagen = qrcode.make(texto_qr(tarima), box_size=8, border=1)
    buffer = io.BytesIO()
    imagen.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def _sin_acentos(texto):
    # Las fuentes básicas de las impresoras Zebra no siempre traen acentos.
    cambios = str.maketrans("áéíóúÁÉÍÓÚñÑ", "aeiouAEIOUnN")
    return str(texto).translate(cambios)


def zpl(tarima):
    """Etiqueta de 4 x 6 pulgadas en lenguaje ZPL (impresoras Zebra)."""
    t = {k: _sin_acentos(v) for k, v in tarima.items()}
    puntos = config.IMPRESORA_DPI / 203  # escala para impresoras de 300 dpi
    def p(n):
        return int(n * puntos)

    incompleta = "" if t["completa"] == "SI" else (
        f"^FO{p(40)},{p(520)}^A0N,{p(40)},{p(40)}^FR^GB{p(732)},{p(50)},{p(50)}^FS"
        f"^FO{p(60)},{p(526)}^A0N,{p(40)},{p(40)}^FR^FD{'BIN INCOMPLETO' if t.get('unidad') == 'bin' else 'PESO DIFERENTE' if t.get('unidad') == 'tote' else 'TARIMA INCOMPLETA'}^FS"
    )
    unidad = t.get("unidad", "fardo")
    if unidad == "bin":
        cantidad, extra = f"Bolsas: {t['bolsas']}", f"Caja: {t.get('lote_caja') or '-'}"
    elif unidad == "tote":
        cantidad, extra = "Super sack", f"Seal: {t.get('sello') or '-'}"
    elif unidad == "bolsa":
        cantidad, extra = f"Bolsas: {t['bolsas']}", ""
    else:
        cantidad = f"{'Cajas' if unidad == 'caja' else 'Fardos'}: {t['fardos']}"
        extra = f"Bolsas: {t['bolsas']}"
    return f"""^XA
^CI28
^PW{p(812)}
^LL{p(1218)}
^FO{p(40)},{p(40)}^A0N,{p(36)},{p(36)}^FD{t['linea']}^FS
^FO{p(560)},{p(40)}^A0N,{p(36)},{p(36)}^FDTurno {t['turno']}^FS
^FO{p(40)},{p(100)}^A0N,{p(36)},{p(36)}^FD{'SACK' if unidad == 'tote' else 'PALLET'}^FS
^FO{p(200)},{p(80)}^A0N,{p(190)},{p(170)}^FD{t['numero_pallet']}^FS
^FO{p(40)},{p(290)}^A0N,{p(36)},{p(36)}^FDLOT^FS
^FO{p(140)},{p(270)}^A0N,{p(90)},{p(80)}^FD{t['lote']}^FS
^FO{p(40)},{p(380)}^GB{p(732)},4,4^FS
^FO{p(40)},{p(410)}^A0N,{p(40)},{p(36)}^FB{p(732)},2,0,L^FD{t['codigo_sap']} {t['descripcion']}^FS
{incompleta}
^FO{p(40)},{p(600)}^A0N,{p(42)},{p(42)}^FD{cantidad}^FS
^FO{p(420)},{p(600)}^A0N,{p(42)},{p(42)}^FDLibras: {t['libras']}^FS
^FO{p(40)},{p(660)}^A0N,{p(42)},{p(42)}^FD{extra}^FS
^FO{p(40)},{p(1000)}^A0N,{p(34)},{p(34)}^FD{t['fecha']} {t['hora'][:5]}^FS
^FO{p(40)},{p(1045)}^A0N,{p(34)},{p(34)}^FD{t['folio']}^FS
^FO{p(460)},{p(860)}^BQN,2,{p(7)}^FDLA,{_sin_acentos(texto_qr(tarima))}^FS
^XZ"""


def es_direccion_ip(texto):
    partes = (texto or "").strip().split(".")
    return len(partes) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in partes)


def impresoras_windows():
    """Nombres de las impresoras instaladas en esta PC (vacío si no es Windows)."""
    try:
        import win32print
    except ImportError:
        return []
    banderas = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    try:
        return sorted({p[2] for p in win32print.EnumPrinters(banderas)})
    except Exception:
        return []


def _fuente(tamano, negrita=False):
    from PIL import ImageFont
    nombres = (["arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"] if negrita
               else ["arial.ttf", "Arial.ttf", "DejaVuSans.ttf"])
    for nombre in nombres:
        try:
            return ImageFont.truetype(nombre, tamano)
        except OSError:
            continue
    return ImageFont.load_default(size=tamano)


def imagen(tarima, dpi=200):
    """La papeleta como imagen de 4 x 6 pulgadas (para impresoras normales de papel).
    Lleva lo mismo que la etiqueta de la Zebra; tampoco muestra el color."""
    from PIL import Image, ImageDraw

    t = tarima
    def d(pulgadas):
        return int(pulgadas * dpi)
    ancho, alto = d(4), d(6)
    img = Image.new("RGB", (ancho, alto), "white")
    dib = ImageDraw.Draw(img)
    m = d(0.2)
    unidad = t.get("unidad", "fardo")

    dib.text((m, m), str(t["linea"]), font=_fuente(d(0.2), True), fill="black")
    dib.text((ancho - m, m), f"Turno {t['turno']}", font=_fuente(d(0.2), True), fill="black", anchor="ra")
    dib.text((m, d(0.75)), "SUPER SACK" if unidad == "tote" else "PALLET", font=_fuente(d(0.17), True), fill="black")
    dib.text((d(1.25), d(0.45)), str(t["numero_pallet"]), font=_fuente(d(0.95), True), fill="black")
    dib.text((m, d(1.6)), "LOT", font=_fuente(d(0.17), True), fill="black")
    dib.text((d(0.75), d(1.42)), str(t["lote"]), font=_fuente(d(0.45), True), fill="black")
    dib.rectangle((m, d(2.0), ancho - m, d(2.0) + max(2, d(0.02))), fill="black")

    # Producto (en dos renglones si no cabe)
    fuente = _fuente(d(0.19), True)
    palabras, renglones, actual = f"{t['codigo_sap']} {t['descripcion']}".split(), [], ""
    for palabra in palabras:
        prueba = f"{actual} {palabra}".strip()
        if dib.textlength(prueba, font=fuente) <= ancho - 2 * m:
            actual = prueba
        else:
            renglones.append(actual)
            actual = palabra
    renglones.append(actual)
    y = d(2.12)
    for renglon in renglones[:2]:
        dib.text((m, y), renglon, font=fuente, fill="black")
        y += d(0.27)

    y = d(2.75)
    if t.get("completa") != "SI":
        texto = ("BIN INCOMPLETO" if unidad == "bin" else
                 "PESO DIFERENTE" if unidad == "tote" else "TARIMA INCOMPLETA")
        dib.rectangle((m, y, ancho - m, y + d(0.3)), fill="black")
        dib.text((m + d(0.08), y + d(0.04)), texto, font=_fuente(d(0.2), True), fill="white")
        y += d(0.42)

    if unidad == "tote":
        filas = [("Peso", f"{t['libras']} lb"), ("Seal No.", t.get("sello") or "-")]
    elif unidad in ("bin", "bolsa"):
        filas = [("Bolsas", t["bolsas"]), ("Libras", t["libras"])]
        if unidad == "bin":
            filas.append(("Caja", t.get("lote_caja") or "-"))
    else:
        filas = [("Cajas" if unidad == "caja" else "Fardos", t["fardos"]),
                 ("Libras", t["libras"]), ("Bolsas", t["bolsas"])]
    normal, negrita = _fuente(d(0.2)), _fuente(d(0.22), True)
    for etiqueta, valor in filas:
        dib.text((m, y), etiqueta, font=normal, fill="black")
        dib.text((d(1.4), y), str(valor), font=negrita, fill="black")
        y += d(0.33)

    codigo = qrcode.make(texto_qr(tarima), box_size=10, border=1).convert("RGB")
    lado = d(1.5)
    img.paste(codigo.resize((lado, lado)), (ancho - m - lado, alto - m - lado))
    pie = _fuente(d(0.17))
    dib.text((m, alto - m - d(0.45)), f"{t['fecha']} {str(t['hora'])[:5]}", font=pie, fill="black")
    dib.text((m, alto - m - d(0.22)), str(t["folio"]), font=pie, fill="black")
    if t.get("estado") == "ANULADA":
        dib.text((m, d(3.6)), "ANULADA", font=_fuente(d(0.7), True), fill="black")
    return img


def es_zebra(nombre):
    nombre = (nombre or "").lower()
    return any(palabra in nombre for palabra in ("zdesigner", "zebra", "zpl"))


def _imprimir_imagen_en_windows(nombre, img):
    """Imprime la papeleta (imagen) en una impresora normal de Windows, a tamaño
    real de 4 x 6 pulgadas, arriba a la izquierda de la hoja."""
    try:
        import win32ui
        from PIL import ImageWin
    except ImportError:
        return False, "Imprimir en impresoras de la PC solo funciona en la PC con Windows"
    LOGPIXELSX, LOGPIXELSY, HORZRES, VERTRES = 88, 90, 8, 10
    try:
        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(nombre)
        try:
            dpi_x, dpi_y = dc.GetDeviceCaps(LOGPIXELSX), dc.GetDeviceCaps(LOGPIXELSY)
            ancho = min(int(4 * dpi_x), dc.GetDeviceCaps(HORZRES))
            alto = min(int(6 * dpi_y), dc.GetDeviceCaps(VERTRES))
            # Conserva la proporción 4 x 6 si la hoja es más chica
            escala = min(ancho / img.width, alto / img.height)
            ancho, alto = int(img.width * escala), int(img.height * escala)
            dc.StartDoc("Etiqueta de tarima")
            dc.StartPage()
            ImageWin.Dib(img).draw(dc.GetHandleOutput(), (0, 0, ancho, alto))
            dc.EndPage()
            dc.EndDoc()
        finally:
            dc.DeleteDC()
        return True, "Papeleta enviada a la impresora"
    except Exception as error:  # win32ui.error y similares
        return False, f"No se pudo imprimir en «{nombre}»: {error}"


def _imprimir_en_windows(nombre, datos):
    """Manda el ZPL tal cual (RAW) a una impresora instalada en Windows, por ejemplo
    la Zebra conectada por USB a la PC: «ZDesigner ZT411-203dpi ZPL»."""
    try:
        import win32print
    except ImportError:
        return False, "Imprimir por nombre de impresora solo funciona en la PC con Windows"
    try:
        manejador = win32print.OpenPrinter(nombre)
        try:
            win32print.StartDocPrinter(manejador, 1, ("Etiqueta de tarima", None, "RAW"))
            try:
                win32print.StartPagePrinter(manejador)
                win32print.WritePrinter(manejador, datos)
                win32print.EndPagePrinter(manejador)
            finally:
                win32print.EndDocPrinter(manejador)
        finally:
            win32print.ClosePrinter(manejador)
        return True, "Etiqueta enviada a la impresora"
    except Exception as error:  # pywintypes.error y similares
        return False, f"No se pudo imprimir en «{nombre}»: {error}"


def imprimir_directo(tarima, impresora):
    """Manda la etiqueta a la impresora de la línea. `impresora` es una IP (Zebra en la
    red) o el nombre de una impresora instalada en Windows. Regresa (ok, mensaje)."""
    if not impresora:
        return False, "No hay impresora configurada"
    if not es_direccion_ip(impresora):
        nombre = impresora.strip()
        if es_zebra(nombre):
            return _imprimir_en_windows(nombre, zpl(tarima).encode("utf-8"))
        return _imprimir_imagen_en_windows(nombre, imagen(tarima))
    impresora_ip = impresora.strip()
    try:
        with socket.create_connection(
            (impresora_ip, config.IMPRESORA_PUERTO), timeout=5
        ) as conexion:
            conexion.sendall(zpl(tarima).encode("utf-8"))
        return True, "Etiqueta enviada a la impresora"
    except OSError as error:
        return False, f"No se pudo imprimir: {error}"
