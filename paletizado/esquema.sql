-- Esquema de la base de datos de tarimas (PostgreSQL).
-- Se ejecuta con:  python init_db.py   (no borra datos si ya existe)

-- Líneas de producción
CREATE TABLE IF NOT EXISTS lineas (
    id            SERIAL PRIMARY KEY,
    codigo        TEXT NOT NULL UNIQUE,          -- "L4" (prefijo del folio)
    nombre        TEXT NOT NULL,                 -- "Línea 4"
    impresora_ip  TEXT,                          -- impresora de etiquetas de esa línea
    lote_actual   TEXT NOT NULL DEFAULT '',      -- lo captura el operador
    ultimo_folio  INTEGER NOT NULL DEFAULT 0,    -- consecutivo de la línea
    activa        BOOLEAN NOT NULL DEFAULT TRUE
);

-- Presentaciones (productos)
CREATE TABLE IF NOT EXISTS presentaciones (
    id                 SERIAL PRIMARY KEY,
    clave              TEXT NOT NULL UNIQUE,     -- "4LB-F10"
    nombre             TEXT NOT NULL,            -- "4 lb"
    descripcion        TEXT NOT NULL DEFAULT '', -- "Fardo de 10 bolsas"
    libras_por_bolsa   NUMERIC(10, 3) NOT NULL CHECK (libras_por_bolsa > 0),
    bolsas_por_fardo   INTEGER NOT NULL CHECK (bolsas_por_fardo > 0),
    fardos_por_tarima  INTEGER NOT NULL CHECK (fardos_por_tarima > 0),
    activa             BOOLEAN NOT NULL DEFAULT TRUE
);

-- Qué presentaciones se pueden producir en cada línea
CREATE TABLE IF NOT EXISTS linea_presentacion (
    linea_id        INTEGER NOT NULL REFERENCES lineas(id) ON DELETE CASCADE,
    presentacion_id INTEGER NOT NULL REFERENCES presentaciones(id) ON DELETE CASCADE,
    PRIMARY KEY (linea_id, presentacion_id)
);

-- Cada tarima registrada. Se guardan también el nombre y los datos de la
-- presentación tal como estaban ese día, por si después se modifica.
CREATE TABLE IF NOT EXISTS tarimas (
    id               BIGSERIAL PRIMARY KEY,
    folio            TEXT NOT NULL UNIQUE,       -- "L4-000123"
    linea_id         INTEGER NOT NULL REFERENCES lineas(id),
    numero           INTEGER NOT NULL,           -- 123
    presentacion_id  INTEGER NOT NULL REFERENCES presentaciones(id),
    presentacion     TEXT NOT NULL,
    descripcion      TEXT NOT NULL,
    fecha_hora       TIMESTAMP NOT NULL,         -- hora local de la planta
    turno            SMALLINT NOT NULL,
    lote             TEXT NOT NULL,
    fardos           INTEGER NOT NULL CHECK (fardos > 0),
    bolsas           INTEGER NOT NULL,
    libras           NUMERIC(12, 3) NOT NULL,
    completa         BOOLEAN NOT NULL,
    estado           TEXT NOT NULL DEFAULT 'OK' CHECK (estado IN ('OK', 'ANULADA')),
    anulada_en       TIMESTAMP,
    registro_por     TEXT NOT NULL DEFAULT 'Montacargas',
    UNIQUE (linea_id, numero)
);

CREATE INDEX IF NOT EXISTS tarimas_fecha_idx ON tarimas (fecha_hora);
CREATE INDEX IF NOT EXISTS tarimas_linea_fecha_idx ON tarimas (linea_id, fecha_hora);

-- Cola de envíos a Google Sheets. Se escribe en la misma transacción que la
-- tarima, así nunca hay una tarima sin su envío pendiente.
CREATE TABLE IF NOT EXISTS sheets_pendientes (
    id        BIGSERIAL PRIMARY KEY,
    mensaje   JSONB NOT NULL,
    creado    TIMESTAMP NOT NULL DEFAULT now(),
    intentos  INTEGER NOT NULL DEFAULT 0
);

-- ---------------------------------------------------------------------------
-- Versión 2: campos del formulario de producción (Línea 4, 10/4 lb)
-- Se pueden correr sobre una base que ya existe: solo agregan lo que falta.
-- ---------------------------------------------------------------------------

-- Código de material de SAP de cada presentación (ej. 25000307)
ALTER TABLE presentaciones ADD COLUMN IF NOT EXISTS codigo_sap TEXT NOT NULL DEFAULT '';

-- Datos de la corrida que captura el operador una vez (no por tarima).
-- lineas.lote_actual queda como lote MANUAL: vacío = se calcula solo.
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS color_actual        TEXT NOT NULL DEFAULT '';
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS lote_film           TEXT NOT NULL DEFAULT '';
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS lote_bale           TEXT NOT NULL DEFAULT '';
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS operador_produccion TEXT NOT NULL DEFAULT '';
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS supervisor          TEXT NOT NULL DEFAULT '';
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS estibadores         TEXT NOT NULL DEFAULT '';

-- Personal que aparece en las listas (montacargas, operadores, supervisores, estibadores)
CREATE TABLE IF NOT EXISTS personas (
    id      SERIAL PRIMARY KEY,
    nombre  TEXT NOT NULL,
    rol     TEXT NOT NULL CHECK (rol IN ('montacargas', 'operador', 'supervisor', 'estibador')),
    activa  BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (nombre, rol)
);

-- Datos de cada tarima tal como pide el formulario
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS fecha_turno         DATE;      -- día en que empezó el turno
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS numero_pallet       INTEGER;   -- Finished Pallet No. (1, 2, 3… por turno)
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS codigo_sap          TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS color               TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS lote_film           TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS lote_bale           TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS operador_produccion TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS montacarguista      TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS supervisor          TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS estibadores         TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS comentarios         TEXT NOT NULL DEFAULT '';

-- (El índice que evita números de tarima repetidos está en la versión 15.)

-- ---------------------------------------------------------------------------
-- Versión 3: correcciones de tarimas (mismo número, dato corregido)
-- ---------------------------------------------------------------------------
-- Resumen legible de las correcciones (va al Excel y a Google Sheets)
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS correcciones TEXT NOT NULL DEFAULT '';

-- Historial completo: cada dato que se cambió, de qué valor a cuál y por qué
CREATE TABLE IF NOT EXISTS correcciones (
    id          BIGSERIAL PRIMARY KEY,
    tarima_id   BIGINT NOT NULL REFERENCES tarimas(id),
    campo       TEXT NOT NULL,
    antes       TEXT NOT NULL,
    despues     TEXT NOT NULL,
    motivo      TEXT NOT NULL,
    fecha_hora  TIMESTAMP NOT NULL DEFAULT now(),
    usuario     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS correcciones_tarima_idx ON correcciones (tarima_id);

-- ---------------------------------------------------------------------------
-- Versión 4: presentaciones en bin y lote de caja
-- ---------------------------------------------------------------------------
-- unidad 'fardo': la tarima lleva fardos_por_tarima fardos de bolsas_por_fardo bolsas
-- unidad 'caja' : igual que fardo pero en cajas (usa lote de caja en vez de bale)
-- unidad 'bolsa': bolsas sueltas directo en la tarima (bolsas_por_fardo = 1, fardos = bolsas; sin lote de empaque)
-- unidad 'bin'  : un bin por etiqueta, con bolsas_por_fardo bolsas (fardos_por_tarima = 1)
ALTER TABLE presentaciones ADD COLUMN IF NOT EXISTS unidad TEXT NOT NULL DEFAULT 'fardo';
ALTER TABLE lineas  ADD COLUMN IF NOT EXISTS lote_caja TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS lote_caja TEXT NOT NULL DEFAULT '';

-- ---------------------------------------------------------------------------
-- Versión 5: producto que se está corriendo (lo fija el operador; la tablet solo muestra ese)
-- ---------------------------------------------------------------------------
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS presentacion_activa_id INTEGER
    REFERENCES presentaciones(id) ON DELETE SET NULL;

-- ---------------------------------------------------------------------------
-- Versión 6: totes (super sacks) de la Línea 1
-- ---------------------------------------------------------------------------
-- unidad 'tote': un super sack por etiqueta; libras_por_bolsa = peso nominal (ej. 2000),
-- bolsas_por_fardo = 1, fardos_por_tarima = 1. El peso real se captura si es diferente.
-- Cada tote lleva su número de sello (Seal No.).
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS sello TEXT NOT NULL DEFAULT '';
ALTER TABLE lineas  ADD COLUMN IF NOT EXISTS operador_fin_linea TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS operador_fin_linea TEXT NOT NULL DEFAULT '';

-- ---------------------------------------------------------------------------
-- Versión 7: checklists de arranque y cierre, y asignación del supervisor
-- ---------------------------------------------------------------------------
-- El supervisor asigna cada turno el producto, el operador y los auxiliares de cada línea.
-- asignado_turno guarda en qué turno lo hizo (ej. '2026-12-03-1'); si es de otro turno,
-- la línea no imprime hasta que el supervisor confirme la asignación del turno nuevo.
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS asignado_turno TEXT NOT NULL DEFAULT '';

-- Puntos que se revisan, por puesto y por momento (se editan en /admin/checklists)
CREATE TABLE IF NOT EXISTS checklist_puntos (
    id      SERIAL PRIMARY KEY,
    rol     TEXT NOT NULL CHECK (rol IN ('supervisor', 'operador', 'montacargas')),
    tipo    TEXT NOT NULL CHECK (tipo IN ('arranque', 'cierre')),
    texto   TEXT NOT NULL,
    orden   INTEGER NOT NULL DEFAULT 0,
    activo  BOOLEAN NOT NULL DEFAULT TRUE
);

-- Cada checklist que alguien llenó. linea_id solo en el del operador (arranque/cierre de línea).
CREATE TABLE IF NOT EXISTS checklists (
    id           BIGSERIAL PRIMARY KEY,
    rol          TEXT NOT NULL,
    tipo         TEXT NOT NULL,
    linea_id     INTEGER REFERENCES lineas(id),
    fecha_turno  DATE NOT NULL,
    turno        INTEGER NOT NULL,
    persona      TEXT NOT NULL,
    fecha_hora   TIMESTAMP NOT NULL DEFAULT now(),
    comentarios  TEXT NOT NULL DEFAULT '',
    con_fallas   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS checklists_turno_idx ON checklists (fecha_turno, turno, rol);

-- Respuesta a cada punto (se guarda el texto tal como estaba ese día)
CREATE TABLE IF NOT EXISTS checklist_respuestas (
    id            BIGSERIAL PRIMARY KEY,
    checklist_id  BIGINT NOT NULL REFERENCES checklists(id) ON DELETE CASCADE,
    punto_id      INTEGER REFERENCES checklist_puntos(id) ON DELETE SET NULL,
    texto         TEXT NOT NULL,
    ok            BOOLEAN NOT NULL,
    nota          TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS checklist_respuestas_idx ON checklist_respuestas (checklist_id);

-- ---------------------------------------------------------------------------
-- Versión 8: lote por día de producción y usuarios con contraseña
-- ---------------------------------------------------------------------------
-- Día de producción en que el operador escribió un lote manual (solo vale ese día)
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS lote_manual_dia TEXT NOT NULL DEFAULT '';

-- Cada persona entra con su usuario y contraseña (los estibadores no entran a la app).
-- La contraseña se guarda cifrada (hash), nunca en texto.
ALTER TABLE personas ADD COLUMN IF NOT EXISTS usuario TEXT;
ALTER TABLE personas ADD COLUMN IF NOT EXISTS clave_hash TEXT NOT NULL DEFAULT '';
CREATE UNIQUE INDEX IF NOT EXISTS personas_usuario_idx ON personas (lower(usuario)) WHERE usuario IS NOT NULL;

-- Ajustes internos de la app (ej. la llave que firma las sesiones)
CREATE TABLE IF NOT EXISTS ajustes (
    clave  TEXT PRIMARY KEY,
    valor  TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- Versión 9: color automático desde la hoja del laboratorio (Google Sheets)
-- ---------------------------------------------------------------------------
-- Si está activo, el color de la línea lo pone la última lectura del laboratorio.
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS color_auto BOOLEAN NOT NULL DEFAULT TRUE;
-- De dónde salió el color actual: '' = lo escribió el operador, 'lab' = laboratorio
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS color_origen TEXT NOT NULL DEFAULT '';

-- ---------------------------------------------------------------------------
-- Versión 10: bitácora de entradas (quién entró, a qué hora y desde qué equipo)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS accesos (
    id          BIGSERIAL PRIMARY KEY,
    fecha       TIMESTAMP NOT NULL DEFAULT now(),
    evento      TEXT NOT NULL,              -- entrada, salida, fallido, vencida
    persona_id  INTEGER,                    -- NULL si el usuario no existe; 0 = Administración
    usuario     TEXT NOT NULL DEFAULT '',
    nombre      TEXT NOT NULL DEFAULT '',
    rol         TEXT NOT NULL DEFAULT '',
    detalle     TEXT NOT NULL DEFAULT '',
    ip          TEXT NOT NULL DEFAULT '',
    equipo      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS accesos_fecha_idx ON accesos (fecha);

-- ---------------------------------------------------------------------------
-- Versión 11: una persona puede tener varios puestos con un solo usuario
-- (ej. operador que también maneja montacargas). «rol» queda como el puesto principal.
-- ---------------------------------------------------------------------------
ALTER TABLE personas ADD COLUMN IF NOT EXISTS puestos TEXT[] NOT NULL DEFAULT '{}';
UPDATE personas SET puestos = ARRAY[rol] WHERE cardinality(puestos) = 0;

-- ---------------------------------------------------------------------------
-- Versión 12: turno fijo de cada persona (NULL = cualquier turno / rota).
-- Al supervisor le salen primero los de su turno.
ALTER TABLE personas ADD COLUMN IF NOT EXISTS turno SMALLINT;

-- ---------------------------------------------------------------------------
-- Versión 13: meta de tarimas (o totes) que el supervisor le pone a cada línea
-- al asignarla. 0 = sin meta. Vale para el turno de asignado_turno.
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS meta_turno INTEGER NOT NULL DEFAULT 0;

-- ---------------------------------------------------------------------------
-- Versión 14: el supervisor también asigna qué montacarguista atiende cada línea.
ALTER TABLE lineas ADD COLUMN IF NOT EXISTS montacarguista_asignado TEXT NOT NULL DEFAULT '';

-- ---------------------------------------------------------------------------
-- Versión 15: cada producto lleva su propia numeración en el turno, igual que
-- su pestaña del Control de producción (40 tarimas de 10/4 y el bin 1 de 350/4).
DROP INDEX IF EXISTS tarimas_pallet_turno_idx;
CREATE UNIQUE INDEX IF NOT EXISTS tarimas_pallet_producto_turno_idx
    ON tarimas (linea_id, fecha_turno, turno, presentacion_id, numero_pallet)
    WHERE numero_pallet IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Versión 16: cierres con números
-- ---------------------------------------------------------------------------
-- Motivo por el que no se llegó a la meta (cierre de línea) y la foto del
-- resumen del turno en el momento del cierre (para la entrega de turno).
ALTER TABLE checklists ADD COLUMN IF NOT EXISTS motivo  TEXT NOT NULL DEFAULT '';
ALTER TABLE checklists ADD COLUMN IF NOT EXISTS resumen JSONB;
-- Tarima incompleta que el siguiente turno terminó de llenar: cuánto puso
-- ese turno, para que cada turno reporte al SAP solo lo que hizo.
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS completada_por         TEXT NOT NULL DEFAULT '';
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS completada_fecha_turno DATE;
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS completada_turno       SMALLINT;
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS fardos_complemento     INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tarimas ADD COLUMN IF NOT EXISTS libras_complemento     NUMERIC(12, 3) NOT NULL DEFAULT 0;
