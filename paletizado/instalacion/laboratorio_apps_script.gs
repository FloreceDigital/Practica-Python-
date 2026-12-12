/**
 * Puente entre la hoja «REPORTE PARA ENVASADO» (color, humedad y silo) y la app
 * de registro de tarimas. SOLO LEE la hoja: no puede cambiar nada.
 *
 * Cómo instalarlo (una sola vez, con la cuenta de Trabajo):
 *  1. Entra a https://script.google.com → «Nuevo proyecto».
 *  2. Borra lo que trae y pega TODO este archivo.
 *  3. Cambia CLAVE por una palabra secreta tuya (la misma se pone en la app).
 *  4. Guarda (icono de disco) y luego «Implementar» → «Nueva implementación»
 *     → tipo «Aplicación web»:
 *        - Ejecutar como: Yo
 *        - Quién tiene acceso: Cualquier usuario
 *     → «Implementar» → autoriza con tu cuenta → copia la «URL de la aplicación web».
 *  5. En la app: Administración → Laboratorio → pega la URL y la clave → Guardar.
 */

const CLAVE = 'cambia-esta-clave';

// La hoja de Envasado y la pestaña donde está el color
const ID_HOJA = 'PEGA-AQUI-EL-ID';   // lo que va entre /d/ y /edit en la dirección de la hoja
const PESTANA = 'PRODUCION - COLOR - HUMEDAD TODAY';

function doGet(e) {
  if (!e || !e.parameter || e.parameter.clave !== CLAVE) {
    return json_({ ok: false, error: 'Clave incorrecta' });
  }
  try {
    return json_(leer_());
  } catch (err) {
    return json_({ ok: false, error: String(err) });
  }
}

function leer_() {
  const hoja = SpreadsheetApp.openById(ID_HOJA).getSheetByName(PESTANA);
  if (!hoja) throw new Error('No se encontró la pestaña «' + PESTANA + '»');
  const valores = hoja.getRange(1, 1, Math.min(hoja.getLastRow(), 60), Math.min(hoja.getLastColumn(), 20))
    .getDisplayValues();

  // Busca el renglón de encabezados (el que dice «Color») y cada columna por su nombre
  let fila = -1;
  for (let r = 0; r < valores.length && fila < 0; r++) {
    if (valores[r].some(function (v) { return /color/i.test(v); })) fila = r;
  }
  if (fila < 0) throw new Error('No se encontró la columna «Color»');
  const enc = valores[fila].map(function (v) { return String(v).replace(/\s+/g, ' ').trim().toLowerCase(); });
  const col = function (re) { return enc.findIndex(function (v) { return re.test(v); }); };

  const cColor = col(/color/), cHumedad = col(/humid/), cReactores = col(/reactor/);
  const cSalida = col(/exit|salida/), cAmbiente = col(/envi|ambient/);
  const cHoraLab = cReactores > 0 ? cReactores - 1 : cColor - 3;
  const cFecha = col(/^date|fecha/), cHora = col(/^time$/), cProd = col(/produc/), cSilo = col(/silo/);

  const lab = [], refineria = [];
  for (let r = fila + 1; r < valores.length; r++) {
    const v = valores[r];
    const dato = function (c) { return c >= 0 ? String(v[c]).trim() : ''; };
    // Solo la tabla del laboratorio: renglones con hora (ej. 1:00:00 AM). Abajo hay clima, bodega, etc.
    if (dato(cColor) !== '' && /^\d{1,2}:\d{2}/.test(dato(cHoraLab))) {
      lab.push({ hora: dato(cHoraLab), reactores: dato(cReactores), humedad: dato(cHumedad),
                 color: dato(cColor), salida: dato(cSalida), ambiente: dato(cAmbiente) });
    }
    if (dato(cHora) !== '' && (dato(cProd) !== '' || dato(cSilo) !== '')) {
      refineria.push({ fecha: dato(cFecha), hora: dato(cHora), produccion: dato(cProd), silo: dato(cSilo) });
    }
  }
  return { ok: true, fecha_hoja: String(valores[0][0] || ''), laboratorio: lab, refineria: refineria,
           leido: new Date().toISOString() };
}

function json_(objeto) {
  return ContentService.createTextOutput(JSON.stringify(objeto)).setMimeType(ContentService.MimeType.JSON);
}

// Para probar desde el editor: ejecuta esta función y mira el «Registro de ejecución»
function probar() {
  Logger.log(JSON.stringify(leer_(), null, 2));
}
