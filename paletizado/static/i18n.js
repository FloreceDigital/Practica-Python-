/* Español / English.
 * La app está escrita en español. Si la persona escogió English (cookie "idioma=en"),
 * este archivo traduce lo que se ve en pantalla: textos, botones, avisos y mensajes
 * que llegan después (por ejemplo errores del servidor).
 * Para agregar una traducción: ponla en EN (texto exacto) o en PATRONES (con números).
 */
(function () {
  const idioma = (document.cookie.match(/(?:^|; )idioma=(\w+)/) || [])[1] || "es";
  window.IDIOMA = idioma;

  const EN = {
    // --- Barra, navegación y comunes ---
    "Registro de tarimas": "Pallet registry",
    "Tablero": "Dashboard", "Asignar líneas": "Assign lines", "Tarimas": "Pallets", "Gráficas": "Charts",
    "Desempeño": "Performance", "Indicadores": "Metrics", "📈 Producción": "📈 Production", "👷 Operadores": "👷 Operators", "Checklists del turno": "Shift checklists", "Resumen y Excel": "Summary & Excel", "Pantallas de línea": "Line screens",
    "Administración": "Administration", "Mis líneas": "My lines", "Montacargas": "Forklift", "Operador": "Operator",
    "Supervisor": "Supervisor", "Cierre de turno": "Shift close", "Inicio": "Home", "Secciones": "Sections",
    "Cambiar de puesto": "Change role", "Cambiar mi contraseña": "Change my password",
    "Quién entró a la app": "Who signed in", "Cubrir un puesto": "Cover a role",
    "Trabajar como operador": "Work as line operator", "Trabajar como montacarguista": "Work as forklift driver",
    "Volver a supervisor": "Back to supervisor", "Códigos QR para las tabletas": "QR codes for tablets",
    "Salir": "Sign out", "← Volver": "← Back", "Volver": "Back", "Cancelar": "Cancel", "Guardar": "Save",
    "GUARDAR": "SAVE", "Sí": "Yes", "No": "No", "Línea": "Line", "Líneas": "Lines", "Turno": "Shift",
    "Producto": "Product", "Lote": "Lot", "Color": "Color", "Fecha": "Date", "Hora": "Time", "Fardos": "Bales",
    "Libras": "Pounds", "Bolsas": "Bags", "Cajas": "Cases", "Meta": "Goal", "Motivo": "Reason", "Estado": "Status",
    "Incompletas": "Incomplete", "Anuladas": "Voided", "Toneladas": "Tons", "Ton": "Tons", "Paquetes": "Packages",
    "Auxiliar": "Helper", "Auxiliares": "Helpers", "End line operator": "End line operator", "SAP": "SAP",
    "Sin conexión": "Offline", "Hoy": "Today", "Día": "Day", "Pallet": "Pallet", "Sello": "Seal",
    "Imprimir": "Print", "Reimprimir": "Reprint", "Menos": "Less", "Más": "More", "Descargar": "Download",
    "Buscar": "Search", "Editar": "Edit", "Borrar": "Delete", "Agregar": "Add", "Desde": "From", "Hasta": "To",
    "Checklist": "Checklist", "Checklists": "Checklists", "Arranque": "Start-up", "Cierre": "Close",
    "Cualquier turno": "Any shift", "Los 3 turnos": "All 3 shifts", "Todos": "All", "Todas": "All",

    // --- Entrar y contraseña ---
    "Entra con tu usuario": "Sign in with your user", "Usuario": "User", "Contraseña": "Password",
    "ENTRAR": "SIGN IN",
    "¿No tienes usuario o se te olvidó la contraseña? Pídeselo a tu supervisor o a Administración.":
      "No user, or forgot your password? Ask your supervisor or Administration.",
    "Contraseña actual": "Current password",
    "Contraseña nueva (mínimo 4 caracteres; puede ser un PIN de números)": "New password (at least 4 characters; it can be a number PIN)",
    "Cambiar contraseña": "Change password",
    "Usuario o contraseña incorrectos.": "Wrong user or password.",
    "Tu sesión terminó (el supervisor cerró el turno o cambiaron tu usuario). Vuelve a entrar.":
      "Your session ended (the supervisor closed the shift or your user changed). Sign in again.",
    "Tu sesión terminó. Vuelve a entrar con tu usuario.": "Your session ended. Sign in again with your user.",
    "Esta pantalla no es para tu puesto": "This screen is not for your role",
    "Tu usuario solo puede entrar a las pantallas de tu puesto.": "Your user can only open the screens for your role.",
    "IR A MI PANTALLA": "GO TO MY SCREEN",
    "No hay conexión con la base de datos": "No connection to the database",
    "Avisa a TI. Esta pantalla vuelve a intentar sola cada 20 segundos.": "Tell IT. This screen retries by itself every 20 seconds.",
    "No hay conexión con la base de datos. Avisa a TI.": "No connection to the database. Tell IT.",
    "Tu usuario no tiene permiso para esto.": "Your user is not allowed to do this.",

    // --- Elegir puesto y línea ---
    "¿Qué vas a hacer?": "What will you do?",
    "Tienes varios puestos. Escoge el de ahorita; lo puedes cambiar después con «Cambiar puesto».":
      "You have several roles. Pick the one for now; you can change it later with «Change role».",
    "Checklist del montacargas y etiquetas": "Forklift checklist and labels",
    "Arranque y cierre de línea, color y lotes": "Line start-up and close, color and lots",
    "Tablero, asignación de líneas y checklists": "Dashboard, line assignment and checklists",
    "Pantalla del operador": "Operator screen", "Pantalla del montacargas": "Forklift screen",
    "¿Qué línea quieres ver?": "Which line do you want to see?", "¿En qué línea estás?": "Which line are you on?",
    "● Lista": "● Ready", "● Esperando supervisor": "● Waiting for supervisor", "● Cerrada": "● Closed",
    "● Esperando operador": "● Waiting for operator", "● Sin productos": "● No products",
    "Entrar a mi línea →": "Go to my line →", "Tu línea en este turno": "Your line this shift",
    "Tus líneas en este turno": "Your lines this shift", "Otras líneas": "Other lines",
    "El supervisor todavía no te asigna una línea en este turno. Si ya sabes en cuál estás, escógela abajo.":
      "The supervisor has not assigned you a line this shift yet. If you know which one, pick it below.",
    "No hay líneas dadas de alta. Entra a": "There are no lines set up. Go to",

    // --- Montacargas ---
    "Se está corriendo": "Now running", "1 tote por etiqueta": "1 tote per label",
    "Para imprimir con tu usuario primero haz el": "To print with your user, first do the",
    "checklist de arranque del montacargas": "forklift start-up checklist",
    "Cuando se llene una tarima, toca el producto:": "When a pallet is full, tap the product:",
    "¿No es este producto? Avisa al supervisor para que lo cambie.": "Wrong product? Tell the supervisor to change it.",
    "Tarimas que dejó incompletas el turno anterior": "Pallets left incomplete by the previous shift",
    "Al completarla se reimprime su etiqueta con la cantidad completa. Lo que se agrega cuenta para este turno.":
      "When completed, its label is reprinted with the full quantity. What you add counts for this shift.",
    "¿Se llenó un bin con las bolsas de los fardos rotos?": "Did a bin fill up with bags from broken bales?",
    "Esperando al supervisor": "Waiting for the supervisor", "Esperando al operador": "Waiting for the operator",
    "Todavía no se puede imprimir en esta línea.": "This line cannot print yet.",
    "Esta pantalla se actualiza sola en cuanto esté lista.": "This screen updates by itself as soon as it is ready.",
    "¿La tarima va completa?": "Is the pallet complete?", "¿El bin va completo?": "Is the bin complete?",
    "Número de sello (Seal No.)": "Seal number (Seal No.)", "No, pesa otra cantidad": "No, it weighs something else",
    "Peso real (lb)": "Actual weight (lb)", "IMPRIMIR INCOMPLETA": "PRINT INCOMPLETE",
    "IMPRIMIR CON ESTE PESO": "PRINT WITH THIS WEIGHT", "No, me equivoqué": "No, my mistake",
    "Sí, es otra tarima": "Yes, it is another pallet", "+ Agregar nota": "+ Add note", "Nota (opcional)": "Note (optional)",
    "Pega la etiqueta en la tarima y toca": "Stick the label on the pallet and tap", "LISTO": "DONE",
    "Escribe el número de sello.": "Type the seal number.", "Escribe el peso del tote.": "Type the tote weight.",
    "Error al registrar": "Could not register", "No se pudo completar": "Could not complete",
    "Etiqueta enviada otra vez a la impresora. No se registró ninguna tarima nueva.":
      "Label sent to the printer again. No new pallet was registered.",
    "Etiqueta enviada otra vez. No se registró ninguna tarima nueva.": "Label sent again. No new pallet was registered.",

    // --- Operador ---
    "Tarimas del turno": "Pallets this shift",
    "El supervisor todavía no asigna esta línea en este turno (producto, operador y auxiliares). En cuanto lo haga, aquí te pide el checklist de arranque de línea.":
      "The supervisor has not assigned this line this shift yet (product, operator and helpers). As soon as they do, the line start-up checklist will show here.",
    "Línea cerrada": "Line closed",
    ". El montacargas no puede imprimir hasta que se haga un nuevo arranque.": ". The forklift cannot print until a new start-up is done.",
    "ARRANQUE DE LÍNEA": "LINE START-UP", "Asignado por el supervisor": "Assigned by the supervisor",
    "Meta del turno": "Shift goal", "Arranque de línea": "Line start-up", "Cierre de línea": "Line close",
    "Si algo de esto está mal, avisa al supervisor: él lo cambia en su pantalla.": "If any of this is wrong, tell the supervisor: they change it on their screen.",
    "Color y lotes": "Color and lots",
    "Cámbialos cuando cambien. Las siguientes tarimas ya salen con lo que guardes.": "Change them when they change. The next pallets use what you save.",
    "Datos guardados. Las siguientes tarimas ya salen con ellos.": "Saved. The next pallets use them.",
    "El montacargas todavía no puede imprimir. Falta:": "The forklift cannot print yet. Missing:",
    "Falta:": "Missing:", "Color del laboratorio": "Lab color",
    "Se pone solo en la línea cada vez que el laboratorio sube una lectura nueva.": "It is set on the line automatically every time the lab uploads a new reading.",
    "Todavía no llega el color del laboratorio.": "The lab color has not arrived yet.",
    "Mientras, escríbelo a mano.": "Meanwhile, type it by hand.",
    "Lot Packaging Material / Box (caja)": "Lot Packaging Material / Box",
    "Guardar color y lotes": "Save color and lots", "Últimas tarimas de la línea": "Latest pallets on the line",
    "Descargar Excel de hoy": "Download today's Excel", "Ver más tarimas": "See more pallets",
    "Resumen por turno (últimos 7 días)": "Summary by shift (last 7 days)", "Toneladas métricas": "Metric tons",
    "Sin tarimas en los últimos 7 días.": "No pallets in the last 7 days.",
    "¿Terminó la corrida o el turno?": "Is the run or shift over?",
    "Haz el cierre de línea. Después el montacargas ya no puede imprimir en esta línea hasta un nuevo arranque.":
      "Do the line close. After that the forklift cannot print on this line until a new start-up.",
    "Cierre de línea (checklist)": "Line close (checklist)", "ej. 985": "e.g. 985",
    "Escribe otro lote solo si es diferente": "Type another lot only if it is different",
    "Línea parada": "Line stopped", "escrito a mano": "typed by hand", "automático": "automatic", "del laboratorio": "from the lab",
    "corregida": "corrected", "etiqueta": "label", "Etiqueta": "Label", "OK": "OK",
    "Marca las tarimas que salieron con un dato equivocado. Conservan su mismo número.": "Select the pallets that came out with wrong data. They keep their number.",
    "Llena solo lo que hay que cambiar; lo vacío se queda igual.": "Fill in only what must change; empty fields stay the same.",
    "Guardar corrección": "Save correction", "Corregir tarimas": "Correct pallets", "Corregir seleccionadas": "Correct selected",
    "Motivo (obligatorio)": "Reason (required)", "Corregidas": "Corrected", "Anular": "Void", "Folio": "Folio",
    "Completa": "Complete", "Incompleta": "Incomplete", "ANULADA": "VOIDED", "Bale": "Bale", "Bag film": "Bag film", "tarimas ·": "pallets ·", "totes ·": "totes ·", "de la meta ·": "of goal ·", "por hora": "per hour",
    "tarimas": "pallets", "tarima": "pallet", "Tarima": "Pallet", "bolsas": "bags", "fardos": "bales", "cajas": "cases",
    "por tarima": "per pallet", "Super sack": "Super sack", "Bin": "Bin", "Operador:": "Operator:", "Montacargas:": "Forklift:",
    "Producto:": "Product:", "Lote:": "Lot:", "Meta:": "Goal:", "Operador de línea": "Line operator", "Montacarguista": "Forklift driver",

    // --- Checklists ---
    "Lo llena:": "Filled in by:",
    "Hasta que guardes este checklist, la tablet del montacargas de esta línea no imprime.": "Until you save this checklist, this line's forklift tablet will not print.",
    "Revisa el montacargas antes de empezar. Sin este checklist no se pueden imprimir etiquetas.": "Check the forklift before starting. Without this checklist labels cannot be printed.",
    "Al guardar el cierre, la línea queda cerrada y el montacargas ya no puede imprimir hasta el siguiente arranque.": "When you save the close, the line is closed and the forklift cannot print until the next start-up.",
    "¿Qué está mal? (se le avisa al supervisor)": "What is wrong? (the supervisor is notified)",
    "Este checklist todavía no tiene puntos. Se agregan en Administración → Checklists.": "This checklist has no items yet. Add them in Administration → Checklists.",
    "Comentarios (opcional)": "Comments (optional)",
    "Contesta Sí o No en todos los puntos (los marcados en rojo).": "Answer Yes or No on every item (the ones in red).",
    "No se pudo guardar": "Could not save",
    "Arranque de turno": "Shift start-up", "Arranque (revisión del montacargas)": "Start-up (forklift inspection)",
    "Cierre del turno": "Shift close",
    // Puntos de ejemplo de los checklists
    "Personal completo y con su equipo de protección (EPP)": "Full crew wearing their protective equipment (PPE)",
    "Revisé los pendientes que dejó el turno anterior": "I reviewed what the previous shift left pending",
    "Producto, operador y auxiliares de cada línea definidos": "Product, operator and helpers set for each line",
    "Áreas en orden de limpieza e inocuidad (BPM)": "Areas clean and food-safe (GMP)",
    "Todas las líneas hicieron su cierre o quedaron entregadas": "Every line closed or was handed over",
    "Revisé la producción del turno en el resumen": "I reviewed the shift's production in the summary",
    "Entregué el turno con sus pendientes al siguiente supervisor": "I handed the shift and its pending items to the next supervisor",
    "Línea limpia y sin material del producto anterior": "Line clean, with no material from the previous product",
    "Detector de metales probado con los patrones": "Metal detector tested with the test pieces",
    "Báscula verificada": "Scale verified",
    "Material de empaque correcto y lotes anotados": "Correct packaging material and lots written down",
    "Codificador imprimiendo el lote y la fecha correctos": "Coder printing the correct lot and date",
    "Guardas en su lugar y paros de emergencia funcionando": "Guards in place and emergency stops working",
    "Línea limpia": "Line clean",
    "Material de empaque sobrante regresado o identificado": "Leftover packaging returned or labeled",
    "Tarimas incompletas identificadas": "Incomplete pallets identified",
    "Novedades del turno avisadas al supervisor": "Shift issues reported to the supervisor",
    "Llantas en buen estado": "Tires in good condition", "Frenos y freno de mano funcionan": "Brakes and parking brake work",
    "Claxon, luces y alarma de reversa funcionan": "Horn, lights and backup alarm work",
    "Horquillas y cadenas sin daño": "Forks and chains undamaged",
    "Batería o gas sin fugas y con carga suficiente": "Battery or gas with no leaks and enough charge",
    "Cinturón de seguridad funciona": "Seat belt works",
    "Montacargas estacionado en su lugar con las horquillas abajo": "Forklift parked in its spot with forks down",
    "Puesto a cargar o con gas para el siguiente turno": "Charging or with gas for the next shift",
    "Reporté cualquier falla al supervisor": "I reported any fault to the supervisor",

    // --- Cierres ---
    "Tu turno en números": "Your shift in numbers", "Para el SAP (toneladas métricas)": "For SAP (metric tons)",
    "(entrada)": "(receipt)", "(salida)": "(issue)", "Sin producción en este turno.": "No production this shift.",
    "Tarimas incompletas:": "Incomplete pallets:", "el siguiente turno las completa.": "the next shift completes them.",
    "No se llegó a la meta: ¿cuál fue el motivo principal?": "The goal was not met: what was the main reason?",
    "Escoge el motivo…": "Pick the reason…", "Sin producción registrada en este turno.": "No production recorded this shift.",
    "Reporte final del turno": "Final shift report", "Falta cerrar:": "Still open:",
    "Pide que hagan su cierre. Si no se puede, explica en comentarios por qué.": "Ask them to close. If they can't, explain why in the comments.",
    "Todas las líneas y montacargas ya hicieron su cierre.": "All lines and forklifts have closed.",
    "Desempeño por línea y operador": "Performance by line and operator", "Tarimas/h": "Pallets/h",
    "Incompl.": "Incompl.", "sin cierre": "not closed", "del turno anterior": "from the previous shift",
    "Entrega del turno anterior": "Previous shift handover", "el supervisor no hizo su cierre": "the supervisor did not close",
    "Pendientes que dejó:": "Pending items left:", "Quedaron sin cierre:": "Left without closing:",
    "Tarimas incompletas que le toca completar a este turno": "Incomplete pallets this shift has to complete",
    "que el supervisor la asigne en «Asignar líneas»": "the supervisor assigns it in «Assign lines»",
    "Para volver a correr: checklist de arranque de línea": "To run again: line start-up checklist",
    "darle productos en Administración": "add products in Administration", "El montacargas ya puede imprimir": "The forklift can print now",
    "supervisor": "supervisor", "operador": "operator", "checklist de arranque": "start-up checklist", "poner el color": "enter the color",
    "asignar el operador": "assign the operator", "asignar el end line operator": "assign the end line operator", "escoger el producto": "pick the product",
    "Todos": "All", "Todas las líneas": "All lines", "Buscar pallet, folio, lote, SAP o nombre": "Search pallet, folio, lot, SAP or name",
    "Buscar": "Search", "Día de producción": "Production day", "Hoy": "Today", "Lote · Color": "Lot · Color",
    "Fardos · lb": "Bales · lb", "Bolsas · lb": "Bags · lb", "Cajas · lb": "Cases · lb", "Totes · lb": "Totes · lb", "Hora": "Time",
    "Montacargas": "Forklift", "Pallet": "Pallet", "OK": "OK", "Incompleta": "Incomplete", "Corregida": "Corrected", "Anulada": "Voided",
    "Etiqueta": "Label", "Quitar": "Clear", "Corregir": "Correct", "Ver o reimprimir la etiqueta": "View or reprint the label",
    "Fardos / cajas": "Bales / cases", "Bolsas": "Bags", "Libras": "Pounds", "Toneladas métricas": "Metric tons",
    "Día anterior": "Previous day", "Día siguiente": "Next day", "Corregir tarimas": "Correct pallets", "Quitar selección": "Clear selection",
    "El día de producción empieza con el turno 1; el turno 3 de la madrugada cuenta en el día anterior.": "The production day starts with shift 1; the early-morning shift 3 counts toward the previous day.",
    "No hay tarimas con esos filtros.": "No pallets match these filters.",
    "Llena solo lo que hay que cambiar; lo vacío se queda igual. Conservan su mismo número y sale etiqueta nueva.": "Fill in only what needs to change; empty fields stay the same. They keep their number and a new label prints.",
    "Lote correcto": "Correct lot",
    "Color correcto": "Correct color",
    "Fardos correctos": "Correct bales",
    "Bag film correcto": "Correct bag film",
    "Bale correcto": "Correct bale",
    "Sin cambio": "No change",
    "ej. Lote mal capturado": "e.g. Lot entered wrong",
    "Meta del turno": "Shift goal", "Por hora": "Per hour", "Toneladas": "Tons", "Incompletas": "Incomplete",
    "Para capturar en el SAP": "To enter in SAP", "Entrada": "Receipt", "Salida": "Issue", "paquetes": "packages",
    "toneladas": "tons", "Copiar": "Copy", "Copiado": "Copied", "Copiado ✓": "Copied ✓",
    "Entrada = paquetes · Salida = toneladas métricas.": "Receipt = packages · Issue = metric tons.",
    "Entrada = paquetes · Salida = toneladas métricas": "Receipt = packages · Issue = metric tons",
    "Toca «Copiar» y pégalo en el SAP.": "Tap «Copy» and paste it in SAP.", "Tarimas incompletas": "Incomplete pallets",
    "El siguiente turno las completa": "The next shift completes them", "Todo cerrado": "All closed",
    "Líneas en meta": "Lines on goal", "Cumplimiento": "Goal %", "Por línea": "By line", "Cerrada": "Closed",
    "Sin cierre": "Not closed", "Sin operador": "No operator", "Sin meta asignada": "No goal set",
    "Paro mecánico o eléctrico": "Mechanical or electrical stop", "Falta de material de empaque": "No packaging material",
    "Falta de azúcar (silo bajo)": "No sugar (low silo)", "Cambio de producto o ajustes": "Product change or adjustments",
    "Limpieza o sanitización": "Cleaning or sanitation", "Falta de personal": "Short-staffed",
    "Calidad (fuera de peso, producto retenido)": "Quality (off weight, product on hold)",
    "Arranque tardío": "Late start", "Otro": "Other",
    "No se llegó a la meta: escoge el motivo principal.": "The goal was not met: pick the main reason.",
    "Escribe en comentarios cuál fue el motivo.": "Write the reason in the comments.",
    "Quedan líneas o montacargas sin cierre: explica en comentarios por qué.": "Some lines or forklifts are not closed: explain why in the comments.",

    // --- Mensajes del servidor ---
    "El supervisor no ha asignado este producto a la línea.": "The supervisor has not assigned this product to the line.",
    "Falta el checklist de arranque del montacargas de este turno.": "The forklift start-up checklist for this shift is missing.",
    "Presentación no válida para esta línea": "Product not valid for this line", "Línea no válida": "Invalid line",
    "Cantidad de bolsas no válida": "Invalid number of bags", "Cantidad de fardos no válida": "Invalid number of bales",
    "Peso no válido": "Invalid weight", "Peso del tote no válido": "Invalid tote weight",
    "La tarima no existe o está anulada": "The pallet does not exist or is voided", "Esa tarima ya está completa": "That pallet is already complete",
    "Los totes no se completan": "Totes are not completed", "Esa tarima es de este turno; corrígela desde Tarimas": "That pallet is from this shift; correct it from Pallets",
    "La línea no está corriendo ese producto en este turno": "The line is not running that product this shift",
    "Tarima no encontrada": "Pallet not found", "Tu usuario no puede llenar este checklist.": "Your user cannot fill in this checklist.",
    "Que el supervisor asigne la línea en este turno (producto, operador y auxiliares)": "The supervisor must assign the line this shift (product, operator and helpers)",
    "Producto (lo escoge el supervisor)": "Product (chosen by the supervisor)",
    "Operador de la línea (lo asigna el supervisor)": "Line operator (assigned by the supervisor)",
    "End line operator (lo asigna el supervisor)": "End line operator (assigned by the supervisor)",
    "La línea está cerrada: el operador tiene que hacer el arranque de línea": "The line is closed: the operator must do the line start-up",
    "Arranque de línea (checklist del operador)": "Line start-up (operator checklist)",
    "Color (lo pone el operador o el laboratorio)": "Color (set by the operator or the lab)",
  };

  // Textos con números o nombres. Se prueban en orden; el primero que coincide gana.
  const PATRONES = [
    [/^Turno (\d)$/, "Shift $1"], [/^Línea (\d+)$/, "Line $1"], [/^Último: (.+)$/, "Last: $1"],
    [/^(\d+) tarimas?$/, (m, n) => `${n} pallet${n === "1" ? "" : "s"}`],
    [/^(.+) · (\d+) tarimas?$/, (m, p, n) => `${tr(p)} · ${n} pallet${n === "1" ? "" : "s"}`],
    [/^Falta cerrar: (\d+)$/, "Still open: $1"],
    [/^(\d+) seleccionadas?$/, (m, n) => `${n} selected`], [/^SAP (.+)$/, "SAP $1"],
    [/^(\d+) incompletas?$/, (m, n) => `${n} incomplete`], [/^(\d+) corregidas?$/, (m, n) => `${n} corrected`],
    [/^(\d+) anuladas? · no cuentan$/, (m, n) => `${n} voided · not counted`],
    [/^(\d+) tarimas? · ([\d.,]+) t$/, (m, n, t) => `${n} pallet${n === "1" ? "" : "s"} · ${t} t`],
    [/^Falta: (.+)$/, (m, x) => "Missing: " + x.split("; ").map(p => { const [q, c] = p.split(" — ");
      return c === undefined ? tr(p) : `${tr(q)} — ${c.split(" y ").map(tr).join(" and ")}`; }).join("; ")], [/^\/(\d+) (tarimas|totes)$/, (m, n, u) => `/${n} ${tr(u)}`],
    [/^Línea (\d+) · (.+)$/, "Line $1 · $2"], [/^Montacargas · (.+)$/, "Forklift · $1"], [/^(\d+) productos?$/, (m, n) => `${n} product${n === "1" ? "" : "s"}`],
    [/^(\d+) (totes?|bins?)$/, (m, n, u) => `${n} ${u}`],
    [/^Incluye (\d+) completadas? del turno anterior$/, (m, n) => `Includes ${n} completed from the previous shift`],
    [/^(.+) · tarima (\d+)$/, (m, p, n) => `${p} · pallet ${n}`],
    [/^(\d+) de (\d+) (fardos|cajas|bolsas)$/, (m, a, b, u) => `${a} of ${b} ${tr(u)}`],
    [/^Tarima (\d+) lista$/, "Pallet $1 done"], [/^Bin (\d+) listo$/, "Bin $1 done"], [/^Super sack (\d+) listo$/, "Super sack $1 done"],
    [/^SÍ, IMPRIMIR · (\d+) (\w+)$/, (m, n, u) => `YES, PRINT · ${n} ${tr(u)}`], [/^SÍ, IMPRIMIR$/, "YES, PRINT"],
    [/^No, le faltan (\w+)$/, (m, u) => `No, it is missing ${tr(u)}`],
    [/^¿El tote pesa ([\d,]+) lb\?$/, "Does the tote weigh $1 lb?"],
    [/^¿Cuánt[oa]s (\w+) lleva\? \(completa lleva (\d+)\)$/, (m, u, n) => `How many ${tr(u)} does it have? (full has ${n})`],
    [/^Escribe el peso que marca la báscula \(normal: ([\d,]+) lb\)$/, "Type the weight on the scale (normal: $1 lb)"],
    [/^Acabas de imprimir (?:la tarima|el bin|el super sack) (\d+) hace (\d+) segundos?\. ¿Es (?:otra tarima|otro)\?$/, "You just printed #$1 $2 seconds ago. Is this a different one?"],
    [/^No se pudo registrar: (.+)\. Revisa la conexión y vuelve a intentar\.$/, (m, e) => `Could not register: ${tr(e)}. Check the connection and try again.`],
    [/^Todavía no se puede imprimir\. Falta: (.+)$/, (m, f) => "Cannot print yet. Missing: " + f.split("; ").map(tr).join("; ")],
    [/^Falta: (.+)$/, (m, f) => "Missing: " + tr(f)],
    [/^Falta contestar: (.+)$/, (m, p) => "Not answered: " + tr(p)], [/^Escribe qué está mal en: (.+)$/, (m, p) => "Write what is wrong in: " + tr(p)],
    [/^Completar tarima (\d+) \(turno (\d)\) · lleva (\d+) de (\d+) (\w+)$/, (m, n, t, a, b, u) => `Complete pallet ${n} (shift ${t}) · has ${a} of ${b} ${tr(u)}`],
    [/^Reimprimir última etiqueta \(tarima (\d+), (.+)\)$/, "Reprint last label (pallet $1, $2)"],
    [/^(.+) · Lote (\S+) · (.+) · ([\d.,]+) lb$/, (m, p, l, c, lb) => `${tr(p)} · Lot ${l} · ${tr(c)} · ${lb} lb`],
    [/^(\d+) (fardos|cajas|bolsas)$/, (m, n, u) => `${n} ${tr(u)}`],
    [/^(\d+) (fardos|cajas|bolsas|bags) por tarima$/, (m, n, u) => `${n} ${tr(u)} per pallet`],
    [/^(Fardo|Caja|Bin|Bolsa|Tote) · (\d+) bolsas de ([\d.]+) lb$/, (m, t, n, lb) => `${tr(t)} · ${n} bags of ${lb} lb`],
    [/^(Fardo|Caja|Bin|Bolsa|Tote) de ([\d.]+) lb$/, (m, t, lb) => `${tr(t)} of ${lb} lb`],
    [/^Super sack de ([\d,]+) lb$/, "Super sack of $1 lb"],
    [/^⏰ El turno termina a las (.+) \(faltan (\d+) min\)\. Haz (.+)\.$/, (m, h, n, q) => `⏰ The shift ends at ${h} (${n} min left). Do ${tr(q)}.`],
    [/^¿Salir de la app, (.+)\?\n\nTendrás que volver a escribir tu usuario y contraseña\.$/, "Sign out of the app, $1?\n\nYou will have to type your user and password again."],
    [/^(.+)\n\n¿Ya está llena la tarima\?$/, (m, a) => `${tr(a)}\n\nIs the pallet full now?`],
    [/^(.+) hizo el cierre de línea a las (.+)$/, "$1 closed the line at $2"],
    [/^Lectura de las (.+)$/, "Reading at $1"],
    [/^Te (\d+) asignó el supervisor\.$/, "The supervisor assigned you $1."],
    [/^GUARDAR (.+)$/, (m, t) => "SAVE " + tr(t.charAt(0) + t.slice(1).toLowerCase()).toUpperCase()],
    [/^Guardar (Línea \d+)$/, (m, l) => "Save " + tr(l)],
    [/^Ojo: el laboratorio no ha subido color nuevo en (\d+) min\.$/, "Note: the lab has not uploaded a new color in $1 min."],
    [/^Lote de producto: se calcula solo \(hoy$/, "Product lot: calculated automatically (today"],
    [/^(\d+)\/(\d+) (tarimas|totes) · (\d+)% de la meta$/, (m, a, b, u, p) => `${a}/${b} ${u === "tarimas" ? "pallets" : "totes"} · ${p}% of goal`],
    [/^\+(\d+) completadas? del turno anterior$/, (m, n) => `+${n} completed from the previous shift`],
    [/^(.+) · tarima (\d+) · lleva (\d+) de (\d+) (\w+)$/, (m, p, n, a, b, u) => `${tr(p)} · pallet ${n} · has ${a} of ${b} ${tr(u)}`],
    [/^Lo llena: (.+)$/, "Filled in by: $1"],
    [/^(\d+)\/(\d+) (tarimas|totes) · (\d+)%$/, (m, a, b, u, p) => `${a}/${b} ${u === "tarimas" ? "pallets" : "totes"} · ${p}%`],
    [/^(.+) · (Operador|Montacargas)$/, (m, l, p) => `${tr(l)} · ${tr(p)}`],
    [/^(\d+) (fardos|cajas|bolsas) por tarima · ([\d,]+) lb$/, (m, n, u, lb) => `${n} ${tr(u)} per pallet · ${lb} lb`],
    [/^(\d+) bolsas · ([\d,]+) lb$/, "$1 bags · $2 lb"],
    [/^(.+) · (Línea \d+)$/, (m, a, l) => `${tr(a)} · ${tr(l)}`],
    [/^de la meta · ([\d.]+) por hora$/, "of goal · $1 per hour"],
    [/^(\d+)\/(\d+) (tarimas|totes) ·$/, (m, a, b, u) => `${a}/${b} ${u === "tarimas" ? "pallets" : "totes"} ·`],
  ];
  const PALABRAS = { fardos: "bales", cajas: "cases", bolsas: "bags", tarimas: "pallets", Fardo: "Bale", Caja: "Case", Bolsa: "Bag",
                     "el cierre de turno": "the shift close", "tu cierre de línea": "your line close", "el cierre del montacargas": "the forklift close" };

  function tr(texto) {
    if (idioma !== "en" || texto == null) return texto;
    const limpio = String(texto).replace(/\s+/g, " ").trim();
    if (!limpio) return texto;
    if (EN[limpio] !== undefined) return EN[limpio];
    if (PALABRAS[limpio] !== undefined) return PALABRAS[limpio];
    for (const [re, rep] of PATRONES) {
      if (re.test(limpio)) return limpio.replace(re, rep);
    }
    return texto;
  }
  window.tr = tr;
  if (idioma !== "en") return;

  // Traduce un nodo de texto conservando los espacios de los lados
  function traducirTexto(nodo) {
    const original = nodo.nodeValue;
    if (!original || !/[A-Za-zÁÉÍÓÚáéíóúñÑ¿¡]/.test(original)) return;
    const nuevo = tr(original);
    if (nuevo !== original) {
      const ini = original.match(/^\s*/)[0], fin = original.match(/\s*$/)[0];
      nodo.nodeValue = ini + nuevo + fin;
    }
  }
  const ATRIBUTOS = ["placeholder", "title", "aria-label"];
  function traducir(raiz) {
    if (raiz.nodeType === 3) { traducirTexto(raiz); return; }
    if (raiz.nodeType !== 1 || raiz.closest("script, style, .no-traducir")) return;
    const caminante = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => n.parentElement && n.parentElement.closest("script, style, .no-traducir") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
    });
    const nodos = []; while (caminante.nextNode()) nodos.push(caminante.currentNode);
    nodos.forEach(traducirTexto);
    [raiz, ...raiz.querySelectorAll("[placeholder],[title],[aria-label],input[type=submit],input[type=button]")].forEach((el) => {
      if (!el.getAttribute) return;
      ATRIBUTOS.forEach((a) => { const v = el.getAttribute(a); if (v) { const t = tr(v); if (t !== v) el.setAttribute(a, t); } });
      if (el.tagName === "INPUT" && (el.type === "submit" || el.type === "button") && el.value) el.value = tr(el.value);
    });
  }

  // Ventanas de confirmar y avisos
  const confirmar = window.confirm.bind(window), avisar = window.alert.bind(window);
  window.confirm = (m) => confirmar(tr(m));
  window.alert = (m) => avisar(tr(m));

  function arrancar() {
    document.documentElement.lang = "en";
    document.title = tr(document.title);
    traducir(document.body);
    new MutationObserver((cambios) => {
      for (const c of cambios) {
        if (c.type === "characterData") traducirTexto(c.target);
        else c.addedNodes.forEach(traducir);
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
    document.documentElement.classList.remove("traduciendo");
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", arrancar); else arrancar();
})();
