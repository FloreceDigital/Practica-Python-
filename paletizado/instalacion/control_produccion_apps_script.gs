/**
 * Registro de tarimas → Control de Producción (Google Sheets)
 *
 * Escribe cada tarima de la app en la pestaña de su producto, como si la hubieran
 * llenado en el formulario. La pestaña se busca por el código SAP que trae en el nombre
 * (por ejemplo «DP- 104 25000307 ZULKA PURE CAN»). Las tarimas de la Línea 6 van a la
 * pestaña «DP LINE 6». Cada columna se llena por el nombre de su encabezado
 * (Date, Shift, Product, Lot No., Weight…), así que no importa el orden de las columnas.
 *
 * La app agrega al final de cada pestaña una columna «Folio app»: con ella encuentra
 * el renglón cuando se corrige o se anula una tarima. Las anuladas se pintan de rojo.
 * Si un producto no tiene pestaña, la tarima va a «App - sin pestaña» (no se pierde).
 *
 * CÓMO INSTALARLO (primero en una COPIA de prueba del Control de Producción):
 *  1. Abre la hoja (la copia de prueba) → Extensiones → Apps Script.
 *  2. Borra lo que haya y pega todo este archivo.
 *  3. Cambia CLAVE por una palabra secreta (la misma que pondrás en la app).
 *  4. Guarda. Implementar → Nueva implementación → engrane → Aplicación web:
 *       Ejecutar como: Yo · Quién tiene acceso: Cualquier persona
 *  5. Autoriza los permisos y copia la «URL de la aplicación web» (termina en /exec).
 *  6. En la app: Administración → Control de producción → pega la URL y la clave.
 *
 * El script solo escribe en esta hoja. Sin la clave contesta «Clave incorrecta».
 */

const CLAVE = 'cambia-esta-clave';
const COLUMNA_FOLIO = 'Folio app';
const PESTANA_SIN = 'App - sin pestaña';
const ROJO_ANULADA = '#f4c7c3';

// Qué dato de la app va en cada encabezado. Se compara en minúsculas, sin acentos
// y sin «:» ni «.». Gana la primera columna que coincida.
const REGLAS = [
  ['timestamp', /^(timestamp|marca temporal)$/],
  ['fecha', /^(date|fecha)( \/ fecha)?$/],
  ['turno', /^(shift|turno)( \/ turno)?$/],
  ['producto', /^(product|producto)$/],
  ['color', /^color$/],
  ['lote', /^(lot no|lot number|lot|lote)$/],
  ['numero_pallet', /^(finished pallet no|finished tote no|super sack no|tote no|pallet no)/],
  ['piezas', /^(count of|bags per pallet|bolsas por)/],
  ['libras', /^weight/],
  ['toneladas', /^ton$/],
  ['sello', /^seal/],
  ['operador_produccion', /^(production operator|operator|operador)$/],
  ['operador_fin_linea', /^(final line operator|end line operator)$/],
  ['montacarguista', /^forklift operator$/],
  ['supervisor', /^(shift supervisor|supervisor)$/],
  ['estibadores', /^estibador$/],
  ['armador', /^armador$/],
  ['comentarios', /^(observations|observation|observaciones|comentarios)$/],
  ['lote_film', /^(lot packaging material.*(film|bag)|packaging material film)/],
  ['lote_bale', /^(lot packaging material.*(bale|fardo)|packaging material \(fardo\))/],
  ['lote_caja', /^lot packaging material.*(box|caja|case)/],
];

function doGet() {
  return responder({ ok: true, mensaje: 'El script del Control de producción está listo.' });
}

function doPost(e) {
  let datos;
  try { datos = JSON.parse(e.postData.contents); } catch (err) { return responder({ ok: false, error: 'Mensaje no válido' }); }
  if (datos.clave !== CLAVE) return responder({ ok: false, error: 'Clave incorrecta' });

  const candado = LockService.getScriptLock();
  candado.waitLock(28000);
  try {
    if (datos.accion === 'probar') return responder(probarProductos(datos.productos || []));
    if (datos.accion === 'agregar') return responder(escribir(datos.tarima, false));
    if (datos.accion === 'actualizar') return responder(escribir(datos.tarima, true));
    if (datos.accion === 'anular') return responder(anular(datos.folio, datos.tarima));
    return responder({ ok: false, error: 'Acción desconocida: ' + datos.accion });
  } catch (err) {
    return responder({ ok: false, error: String(err) });
  } finally {
    candado.releaseLock();
  }
}

// --- Buscar la pestaña y sus columnas ------------------------------------------

function normalizar(texto) {
  return String(texto || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/[:.]/g, ' ').replace(/\s+/g, ' ').trim();
}

// Lo que ya se leyó en esta ejecución (leer la hoja de Google es lo lento)
const _columnas = {};
let _hojas = null;
function hojasDe(libro) {
  if (!_hojas) _hojas = libro.getSheets();
  return _hojas;
}

/** Columnas de una pestaña: {dato: número de columna}. null si no se reconoce como pestaña de tarimas. */
function columnasDe(hoja) {
  const id = hoja.getSheetId();
  if (!(id in _columnas)) _columnas[id] = leerColumnas(hoja);
  return _columnas[id];
}

function leerColumnas(hoja) {
  const ultima = hoja.getLastColumn();
  if (ultima < 2) return null;
  if (hoja.getRange(1, 1).getFormula()) return null; // pestaña que se importa de otra hoja: no se escribe
  const encabezados = hoja.getRange(1, 1, 1, ultima).getValues()[0].map(normalizar);
  const mapa = {};
  encabezados.forEach((h, i) => {
    if (h === normalizar(COLUMNA_FOLIO)) { mapa.folio = i + 1; return; }
    for (const [dato, regla] of REGLAS) {
      if (!mapa[dato] && regla.test(h)) { mapa[dato] = i + 1; break; }
    }
  });
  if (!mapa.turno || !(mapa.libras || mapa.numero_pallet || mapa.piezas)) return null;
  // Si la pestaña no tiene «Estibador» pero sí «Armador», ahí van los auxiliares
  if (!mapa.estibadores && mapa.armador) mapa.estibadores = mapa.armador;
  delete mapa.armador;
  return mapa;
}

function pestanaPara(libro, tarima) {
  const hojas = hojasDe(libro);
  const n = String(tarima.linea_codigo || '').replace(/\D/g, '');
  // La Línea 6 (recuperado) tiene su propia pestaña
  if (n === '6') {
    const h = hojas.find((x) => /\bline ?6\b/.test(normalizar(x.getName())));
    if (h && columnasDe(h)) return h;
  }
  const sap = String(tarima.codigo_sap || '').trim();
  if (sap) {
    for (const h of hojas) {
      if (h.getName().indexOf(sap) !== -1 && columnasDe(h)) return h;
    }
  }
  return null;
}

function pestanaSin(libro) {
  let h = libro.getSheetByName(PESTANA_SIN);
  if (!h) {
    h = libro.insertSheet(PESTANA_SIN);
    _hojas = null;
    h.appendRow(['Timestamp', 'Date', 'Shift', 'Product', 'Color', 'Lot No.', 'Finished Pallet No.',
      'Count of pieces per pallet', 'Weight (Lb)', 'Seal No.', 'Production Operator', 'Forklift Operator',
      'Shift Supervisor', 'Estibador', 'Observations', 'Lot Packaging Material / Bag film',
      'Lot Packaging Material / Bale', 'Lot Packaging Material / Box', 'Línea', COLUMNA_FOLIO]);
    h.getRange(1, 1, 1, h.getLastColumn()).setFontWeight('bold');
    h.setFrozenRows(1);
  }
  return h;
}

function columnaFolio(hoja, mapa) {
  if (mapa.folio) return mapa.folio;
  const col = hoja.getLastColumn() + 1;
  hoja.getRange(1, col).setValue(COLUMNA_FOLIO).setFontWeight('bold');
  mapa.folio = col;
  return col;
}

function buscarFila(hoja, colFolio, folio) {
  const ultima = hoja.getLastRow();
  if (ultima < 2) return -1;
  const folios = hoja.getRange(2, colFolio, ultima - 1, 1).getValues();
  for (let i = folios.length - 1; i >= 0; i--) {
    if (String(folios[i][0]) === String(folio)) return i + 2;
  }
  return -1;
}

// --- Escribir --------------------------------------------------------------------

function valorDe(dato, t) {
  switch (dato) {
    case 'timestamp': return fechaHora(t.fecha, t.hora);
    case 'fecha': return fechaHora(t.fecha_turno || t.fecha, '00:00:00');
    case 'toneladas': return Math.round((Number(t.libras) || 0) / 2204.62 * 1000) / 1000;
    case 'comentarios': {
      const partes = [];
      if (t.comentarios) partes.push(t.comentarios);
      if (t.completa === 'NO') partes.push('Tarima incompleta');
      if (t.correcciones) partes.push('Correcciones: ' + t.correcciones);
      if (t.estado === 'ANULADA') partes.unshift('ANULADA en la app');
      return partes.join(' · ');
    }
    case 'linea': return t.linea || '';
    default: return t[dato] === undefined || t[dato] === null ? '' : t[dato];
  }
}

function fechaHora(fecha, hora) {
  if (!fecha) return '';
  const [a, m, d] = String(fecha).split('-').map(Number);
  const [hh, mm, ss] = String(hora || '00:00:00').split(':').map(Number);
  return new Date(a, m - 1, d, hh || 0, mm || 0, ss || 0);
}

function escribir(t, esActualizacion) {
  const libro = SpreadsheetApp.getActiveSpreadsheet();
  let hoja = pestanaPara(libro, t);
  let mapa = hoja ? columnasDe(hoja) : null;
  if (!hoja) {
    hoja = pestanaSin(libro);
    mapa = columnasDe(hoja);
    mapa.linea = 19;
  }
  const colFolio = columnaFolio(hoja, mapa);
  const fila = buscarFila(hoja, colFolio, t.folio);

  if (fila === -1) {
    const renglon = new Array(hoja.getLastColumn()).fill('');
    Object.keys(mapa).forEach((dato) => { renglon[mapa[dato] - 1] = dato === 'folio' ? t.folio : valorDe(dato, t); });
    hoja.appendRow(renglon);
    const nueva = hoja.getLastRow();
    if (t.estado === 'ANULADA') hoja.getRange(nueva, 1, 1, hoja.getLastColumn()).setBackground(ROJO_ANULADA);
    return { ok: true, pestana: hoja.getName(), fila: nueva, nueva: true };
  }
  if (!esActualizacion) return { ok: true, pestana: hoja.getName(), fila: fila, repetida: true };
  // Corrección: solo se reescriben las columnas que llena la app (no se tocan fotos ni otras)
  Object.keys(mapa).forEach((dato) => {
    if (dato === 'folio' || dato === 'timestamp') return;
    hoja.getRange(fila, mapa[dato]).setValue(valorDe(dato, t));
  });
  return { ok: true, pestana: hoja.getName(), fila: fila, actualizada: true };
}

function anular(folio, t) {
  const libro = SpreadsheetApp.getActiveSpreadsheet();
  const candidatas = [];
  if (t) { const h = pestanaPara(libro, t); if (h) candidatas.push(h); }
  hojasDe(libro).forEach((h) => { if (candidatas.indexOf(h) === -1) candidatas.push(h); });
  for (const hoja of candidatas) {
    const mapa = columnasDe(hoja);
    if (!mapa || !mapa.folio) continue;
    const fila = buscarFila(hoja, mapa.folio, folio);
    if (fila === -1) continue;
    hoja.getRange(fila, 1, 1, hoja.getLastColumn()).setBackground(ROJO_ANULADA);
    if (mapa.comentarios && t) hoja.getRange(fila, mapa.comentarios).setValue(valorDe('comentarios', Object.assign({}, t, { estado: 'ANULADA' })));
    return { ok: true, pestana: hoja.getName(), fila: fila };
  }
  // No estaba en la hoja: se escribe ya marcada como anulada
  if (t) return escribir(Object.assign({}, t, { estado: 'ANULADA' }), true);
  return { ok: true, noEncontrada: true };
}

// --- Prueba desde la app -----------------------------------------------------------

function probarProductos(productos) {
  const libro = SpreadsheetApp.getActiveSpreadsheet();
  const resultado = productos.map((p) => {
    const lineas = String(p.lineas || '').split(',').filter(String);
    const destinos = (lineas.length ? lineas : ['']).map((l) => {
      const hoja = pestanaPara(libro, { codigo_sap: p.sap, linea_codigo: l });
      const mapa = hoja ? columnasDe(hoja) : null;
      return { linea: l, pestana: hoja ? hoja.getName() : '', columnas: mapa ? Object.keys(mapa).filter((k) => k !== 'folio') : [] };
    });
    return { sap: p.sap, nombre: p.nombre, destinos: destinos };
  });
  return { ok: true, hoja: libro.getName(), productos: resultado };
}

function responder(objeto) {
  return ContentService.createTextOutput(JSON.stringify(objeto)).setMimeType(ContentService.MimeType.JSON);
}

/** Para probar desde el editor: ejecuta «probar» y mira el registro. */
function probar() {
  Logger.log(JSON.stringify(probarProductos([
    { sap: '25000307', nombre: '10/4 lb', lineas: 'L2,L3,L4' },
    { sap: '25000907', nombre: 'Tote 2000 lb Cane Star', lineas: 'L1,L6' },
  ]), null, 2));
}
