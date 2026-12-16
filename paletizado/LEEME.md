# Registro de tarimas – todas las líneas

El montacarguista toca en la tablet la línea y la presentación, confirma, y **sale la etiqueta**.
Todo se guarda en **PostgreSQL**. El operador de cada línea ve su avance sin moverse, y la
oficina puede descargar el Excel o verlo en Google Sheets.

## Usuarios y contraseñas
Cada persona entra con **su usuario y contraseña** y solo ve lo de su puesto:

| Puesto | Puede entrar a |
|---|---|
| Montacargas | Solo su pantalla de etiquetas y su checklist |
| Operador | Solo la pantalla del operador (arranque/cierre de línea, color y lotes, Excel de su línea) |
| Supervisor | Todo lo anterior, su pantalla, el resumen y el Excel |
| Administración (`admin`, contraseña en `CONTRASENAS.txt`) | Todo, incluida la Administración |

- Los usuarios se crean en **Administración → Personal → Crear usuario**. La contraseña puede ser un PIN
  de 4 números o más; se guarda cifrada. Cada quien la puede cambiar en «Mi contraseña».
- **La sesión dura un turno**: al cambiar de turno la tablet vuelve a pedir usuario y contraseña, así las
  tarimas nunca quedan a nombre de quien ya se fue. Al hacer su cierre, el montacarguista y el
  supervisor salen solos.
- Las tarimas, checklists y correcciones quedan a nombre del usuario que entró.
- 5 contraseñas equivocadas seguidas bloquean ese usuario 1 minuto.

## Lote
El lote del día lo abre el **turno 1**: los turnos 2 y 3 siguen con ese mismo lote (aunque el 3 pase de
medianoche) hasta que arranca el turno 1 del día siguiente (`LOTE_CAMBIA = "turno1"` en `config.py`).
Si el operador escribe un lote a mano, solo vale ese día de producción.

## Flujo
Cada quien entra con su usuario y hace su checklist antes de trabajar.

1. **Supervisor** (cada turno): checklist de **arranque de turno** → en `/supervisor` asigna a cada
   línea el **producto**, el **operador** y los **auxiliares** (estibadores), y el End line operator
   en las líneas de totes. Al terminar: checklist de **cierre de turno**.
2. **Operador de línea**: checklist de **arranque de línea** → en `/operador/L4` pone **color y lotes**
   (lote de producto y de material). Al terminar: checklist de **cierre de línea** (la línea queda cerrada).
3. **Montacarguista**: checklist de **arranque** (revisión del montacargas) → toca el producto →
   **IMPRIMIR**. Al terminar: checklist de **cierre**.

La tablet del montacargas **no imprime** hasta que: el supervisor asignó la línea en ese turno,
el operador hizo el arranque de línea (y no la ha cerrado), hay color, y el montacarguista hizo su
checklist de arranque del turno. Los puntos de cada checklist se cambian en `/admin/checklists`;
los que salen con «No» llevan nota y se ven en el resumen y en la hoja «Checklists» del Excel.

Sale la etiqueta con folio consecutivo **por línea** (L1-000001, L4-000001…), QR, fecha, hora, turno, lote y cantidades.
En la tablet también hay botones para **tarima incompleta**, **reimprimir** y **corregir**.

## Pantallas
| Dirección | Para quién |
|---|---|
| `/` | Inicio: elegir puesto y línea |
| `/supervisor` | Supervisor: asignación de líneas y checklists del turno |
| `/linea/L4` | Tablet del montacargas de la Línea 4 |
| `/operador/L4` | Operador de la Línea 4: color, lotes, resumen del turno, últimas tarimas |
| `/checklist/<puesto>/<arranque o cierre>` | Checklists (se abren solos desde cada pantalla) |
| `/resumen` | Todas las líneas del turno, checklists y descarga de Excel |
| `/menu` | Códigos QR para abrir las pantallas en las tabletas |
| `/admin` | Líneas, presentaciones, personal, checklists e impresoras (pide contraseña) |

## Arquitectura
```
Tabletas (6 líneas) ──WiFi──► Servidor con la app (python app.py) ──► PostgreSQL
                                     │                                   
                                     ├─► Impresora de etiquetas de cada línea (por red)
                                     └─► Google Sheets (copia para oficina, opcional)
```
Una sola app y una sola base de datos atienden las 6 líneas.

## Instalación

**En Windows (la PC de la planta):** doble clic en `instalacion/instalar.cmd`. Instala todo y deja la app arrancando sola. Ver `instalacion/GUIA_WINDOWS.md`.

Instalación manual (Linux o para desarrollo):

### 1. PostgreSQL
Lo ideal es que TI lo instale en un servidor de la empresa. Para una prueba se puede instalar en la misma
computadora (en Windows: instalador de postgresql.org; en Linux: `sudo apt install postgresql`).

Crear el usuario y la base (en la consola `psql` como administrador):
```sql
CREATE USER tarimas WITH PASSWORD 'una-contrasena-segura';
CREATE DATABASE tarimas OWNER tarimas;
```

### 2. La app
```bash
pip install -r requirements.txt
```
Configurar la conexión, ya sea en `config.py` o con variables de entorno (recomendado para no dejar contraseñas en el código):
```bash
export DATABASE_URL="postgresql://tarimas:una-contrasena-segura@SERVIDOR:5432/tarimas"
export ADMIN_CONTRASENA="contrasena-para-admin"
```
Crear las tablas (da de alta las líneas L1–L6 y la presentación de 4 lb):
```bash
python init_db.py
```
Si usaban la versión anterior con CSV, pasar esos registros:
```bash
python init_db.py --importar datos/registro_tarimas.csv
```
Arrancar (uso diario):
```bash
python servidor.py
```
(`python app.py` es el servidor de pruebas.)
En cada tablet abrir `http://IP-DEL-SERVIDOR:5000/linea/L4` (o la línea que corresponda) y guardarla como acceso directo.

### 3. Dar de alta las presentaciones
Entrar a `/admin` (usuario `admin` y la contraseña configurada) y por cada presentación capturar:
clave, nombre, descripción, libras por bolsa, bolsas por fardo, fardos por tarima y **en qué líneas se produce**.
Cada tablet solo muestra las presentaciones de su línea.

Si una presentación se modifica después, las tarimas ya registradas conservan los datos con que se imprimieron.
Si se deja de producir, se marca como inactiva (no se borra).

## Impresoras
En `/admin`, al editar cada línea, se captura la IP de su impresora de etiquetas (Zebra o compatible ZPL).
- **Con IP**: la etiqueta sale directo, sin ventanas.
- **Sin IP**: la tablet abre la etiqueta (4×6") y se imprime con cualquier impresora.

## Control de producción en Google Sheets (opcional)
Cada tarima se escribe sola en la pestaña de su producto del Control de producción, como si la
hubieran llenado en el formulario. La pestaña se busca por el código SAP de su nombre (la Línea 6 va a
«DP LINE 6") y cada columna se llena por su encabezado. Las correcciones actualizan su mismo renglón y
las anuladas se pintan de rojo. Se agrega una columna «Folio app» al final de cada pestaña.

**Primero en una copia de prueba**:
1. Abre el Control de producción → **Archivo → Hacer una copia** (ponle «PRUEBA …»).
2. En la copia: **Extensiones → Apps Script**. Pega el contenido de `instalacion/control_produccion_apps_script.gs`.
3. Cambia `const CLAVE = 'cambia-esta-clave';` por una palabra secreta.
4. **Implementar → Nueva implementación → Aplicación web**: ejecutar como **Yo**, acceso **Cualquier persona**.
5. En la app: **Administración → Control de producción**: pega la URL (termina en `/exec`) y la clave.
   «Revisar pestañas y columnas» muestra en qué pestaña cae cada producto.

Cuando todo esté bien, se repite en la hoja real y solo se cambia la URL en Administración.
Las líneas que usen la app deben dejar de llenar el formulario (si no, cada tarima sale dos veces).

**Si se cae el internet**: la etiqueta se imprime igual y la tarima queda en PostgreSQL. Los envíos pendientes
se guardan en la tabla `sheets_pendientes` y se suben solos cuando regresa la conexión (se revisa cada minuto).
En `/resumen` y `/operador` se ve si hay tarimas "por subir".

> El acceso debe ser "Cualquier usuario" porque la app no inicia sesión en Google; la palabra secreta impide que otros
> escriban en la hoja. Si en Google Workspace de la empresa no aparece esa opción, hay que pedir permiso a TI.

## Respaldos
Toda la información está en PostgreSQL. Para un respaldo:
```bash
pg_dump -U tarimas -h SERVIDOR tarimas > respaldo_tarimas.sql
```
Conviene programarlo diario (TI normalmente ya lo hace con sus bases de datos).

## Turnos
Los horarios de los turnos están en `config.py` (`TURNOS`).
