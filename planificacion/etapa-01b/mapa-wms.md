# Etapa 1b · Mapa del WMS y de la infraestructura para un bot

Fecha: 13/10/2026. Solo lectura:
- No se modificó ningún archivo existente.
- No se ejecutó `clasp`, no se consultó el SIC y no se usaron las API de Sheets ni de Apps Script.
- No se llamó a n8n ni a Telegram.
- Los comandos del sistema fueron solo de consulta.

Complementa `planificacion/etapa-01/levantamiento-recepcion.md` (en adelante «E1»). Lo que ya está allí se cita y no se repite.

**Marcas.**
- **[HECHO]** se ve en el código, en la instantánea o en la salida de un comando.
- **[INFERENCIA]** se deduce, no se ve directo.
- **[NO DETERMINADO]** no se puede saber con lo permitido; se dice por qué.

**Fuentes.**
- **Código del WMS:** `<archivo>:<línea>` dentro de `WMS - CLON/`.
  - Es idéntico byte a byte a la copia de producción bajada el 09/10/2026 (versión 126). Las únicas diferencias son `appsscript.json`, `WMS_Setup.js` y `Setup_Clon.js` (E1, «Rutas y vigencia»).
  - El bloque del esquema de `WMS_Setup.js` es idéntico; en producción está 10 líneas antes (`'WMS_Conteos_Header'`: línea 124 en el clon, 114 en producción).
  - `Setup_Clon.js` no existe en producción y queda fuera de los conteos.
- **Cierre:** `cierre_semanal/<archivo>:<línea>`.
- **Instantánea:** `wms_instantanea_20261013_1253.json.gz`, la más reciente de la carpeta que lee el cierre (`WMS_INSTANTANEAS` en `.env`). Se generó el 13/10/2026 a las 12:53:36, del libro «APP - Registro Compras y Conteo Cíclicos».
- **Scripts de apoyo** (fuera del repositorio, en la carpeta temporal de la sesión): `hojas.py`, `funciones.py`, `pantallas.py`, `apendice_a4.py`, `checkin_datos.py`.

---

## 1. Resumen ejecutivo

1. **Pestañas:** la instantánea trae 7 `WMS_*`: Usuarios 23, Config 0, Maestro_Proveedores 104, Maestro_Productos 1,429, Conteos_Header 1,096, Conteos_Detalle 4,802 y Logistica_Historial 434. Producción no tiene las dos pestañas del Expediente ni las columnas `VerMoneda` y `VerIA`. [HECHO]
2. **Entradas:** el WMS no tiene `doPost`, ni Telegram, ni n8n. Solo `doGet` (devuelve la página) y `google.script.run`: 425 funciones llamables, 37 escriben en pestañas y 81 las usa alguna pantalla. [HECHO]
3. **Cierre:** lee la instantánea por nombre de encabezado y acepta columnas nuevas al final. Una pestaña `WMS_*` nueva que no esté declarada en `extraer_wms.py` detiene la carga. [HECHO]
4. **Opción (a), historial:** es una bitácora con hasta 8 filas por REC, y el cierre no la usa. [HECHO]
5. **Opción (b), cabecera o JSON:** Logística rehace `Transporte_Datos` con 4 claves y pisa la hora de llegada, así que una clave nueva se perdería. [HECHO]
6. **Opción (c), pestaña nueva:** es la única que admite rechazos sin REC y una llave proveedor+NCF, pero hay que declararla en el cierre antes de crearla. [HECHO]
7. **Datos de hoy:** no se captura NCF (7 de 508 documentos lo parecen) ni motivo de falta de placa. En 150 de 324 REC, la placa es un texto como «no tiene» o «no se visualiza». [HECHO]
8. **n8n** vive en un servidor de la empresa (HTTPS) y el cierre le hace POST con `X-Cierre-Token`. No hay flujos de n8n en el repositorio. Esta PC tiene Node 24.19.0 y Python 3.14.7, sin n8n ni Docker. [HECHO]
9. **Para que un bot escriba falta la entrada.** Producción declara acceso `ANYONE_ANONYMOUS` y respondió sin sesión el 02/10, pero el dominio rechazó otra Web App pública. Si una entrada nueva sería alcanzable: [NO DETERMINADO].

---

## 2. Pestañas (A1) y columnas (A2)

### 2.1 Tabla de pestañas

| Pestaña | Para qué sirve | Filas | Columnas | Columnas clave | Funciones que escriben | Quién la lee |
|---|---|---|---|---|---|---|
| `WMS_Usuarios` | Acceso: usuario, contraseña, rol, almacenes, vistas, correo | 23 | 7 exportadas; 8 en el libro (`Password` no sale) | `UsuarioID`, `Rol`, `Almacenes`, `PermisosVista`, `EmailNotificacion` | Ninguna: se edita a mano | `verificarCredenciales` `Auth.js:17`, `getPermisosUsuario` `:180`, `getEmailsPorAlmacen` `:208`, `validarPermisoLogistica` `Controller_Logistica.js:36`, `getNombreUsuario` `:13`, otras 5. Exportador. Cierre: solo `stg` |
| `WMS_Config` | Clave/valor reservada | 0 | 3 | `Clave` | Solo `crearEstructuraBaseDatos` (crea la pestaña) | Ningún controlador (`cierre_semanal/extraer_wms.py:90-93`). Exportador |
| `WMS_Maestro_Proveedores` | Lista de proveedores del buscador | 104 | 2 | `ProveedorID` | `sincronizarMaestrosDesdeSQL` `Controller_Maestros.js:443` (menú del libro) | `getProveedoresCache` `Controller_Maestros.js:410`, al entrar (`Global_JS.html:136`). Exportador. Cierre: solo `stg` |
| `WMS_Maestro_Productos` | Copia del catálogo del SIC | 1,429 | 10 | `ArticuloID`, `MasterID` | `sincronizarMaestrosDesdeSQL` | `getCatalogoDesdeHoja_` (respaldo del catálogo). Recepción ya no la usa (E1, «Otras hojas»). Cierre: solo `stg` |
| `WMS_Conteos_Header` | Una fila por tarea: Recepcion 352, Recuento 531, Ciclico 211, General 2 | 1,096 | 17 | `ConteoID`, `TipoOrigen`, `Estado`, `AlmacenID` | 14. En `Controller_Inventario.js`: `crearTareaConteo` `:189`, `crearTareaCiclico` `:26`, `crearInventarioPorClase` `:71`, `crearInventarioGeneral` `:124`, `capturarSnapshotSiNoExiste` `:377`, `guardarYFinalizar` `:628`, `cerrarConRecuento` `:667`, `cerrarConAjuste` `:714`, `guardarReferenciaSIC` `:735`, `cancelarConteo` `:755`. Además: `crearCiclicoDesdeConteosCierre` `Controller_ConteosCierre.js:645`, `verificarVencimientoConteos` `Controller_Automation.js:229`, `guardarLogisticaAlmacen` `Controller_Logistica.js:274` y `cerrarConciliacionCompras` `Controller_Logistica.js:397` | Pantallas: Mis tareas, Ejecución, Logística, Monitor. 21 funciones. Exportador. Cierre: `mod.fct_conteo_wms`, `mod.fct_recepcion_wms`, R12 |
| `WMS_Conteos_Detalle` | Una fila por artículo de la tarea | 4,802 | 17 | `DetalleID`, `ConteoID`, `ArticuloID` | 10: las 5 que crean tareas, más, en `Controller_Inventario.js`, `capturarSnapshotSiNoExiste` (col G y H), `guardarAvanceConteo` `:518`, `agregarProductoExtraConteo` `:548` y `calcularDiferencias` `:576` (solo la col O, `:606`). También `guardarLogisticaAlmacen` (col Q y K) | Las mismas pantallas, 18 funciones. Exportador. Cierre: igual que la cabecera |
| `WMS_Logistica_Historial` | Bitácora: una fila por cada guardado de Logística | 434 | 16 | `Conteo ID` + `Fecha Registro` (llave del cierre, `extraer_wms.py:84`) | `guardarLogisticaAlmacen` `Controller_Logistica.js:356` | `getReporteRecepcionProveedor` `Controller_Reportes.js:2020` (Monitor). Exportador. Cierre: solo `stg` |

Estados en la cabecera:

| Estado | Tareas |
|---|---|
| Cerrado | 531 |
| Cerrado con Ajuste | 290 |
| Finalizado | 129 |
| Cancelado - No Cumplimiento | 116 |
| Cancelado | 26 |
| Abierto | 2 |
| Conteo Iniciado | 2 |

[HECHO] instantánea; escritores y lectores por búsqueda de `getSheetByName` y de escrituras (`setValue`, `setValues`, `appendRow`, `insertSheet`, `clear*`) en el cuerpo de cada función.

**Pestañas que el código nombra pero no están en la instantánea:**
- `WMS_Dashboard_Cache`:
  - El exportador la excluye a propósito (`Controller_Exportador.js:34`).
  - La escribe `actualizarCacheDashboard` (`Controller_Dashboard.js:483`) y la lee `getDashboardBI` (`:420`).
  - [INFERENCIA] Existe en producción porque el Dashboard la usa. Verlo exige abrir el libro: [NO DETERMINADO].
- `WMS_Motor_*`:
  - Excluidas por prefijo (`Controller_Exportador.js:35-38`). Según el comentario, son lo que «el motor local publica en el libro».
  - Ningún archivo del WMS ni del repositorio las escribe hoy (búsqueda de `WMS_Motor_`).
  - Si existen: [NO DETERMINADO].
- `WMS_Expediente_Acciones` y `WMS_Cruces_Frecuentes`:
  - Las crea el Expediente la primera vez que alguien registra una acción o un cruce (`_expHoja`, `Controller_Expediente.js:2410-2414`; encabezados en `:2406` y `:2598-2599`).
  - No están en la instantánea de producción. [HECHO] [INFERENCIA: nadie las ha usado en producción]
- **Pestañas sin el prefijo `WMS_`:** el exportador no las copia (`Controller_Exportador.js:68-75`). Si el libro tiene otras: [NO DETERMINADO]. La regla 5 no permite abrir el libro.

### 2.2 Columnas

Tipos inferidos de los valores de la instantánea. «Llenas» = celdas no vacías. Los ejemplos sensibles (nombres de personas, placas, correos, contraseñas, URL) se omiten. El significado de las columnas de recepción ya está en E1 («Modelo de datos de recepción»); aquí se agrega tipo, ocupación y ejemplo.

**`WMS_Usuarios`.** Las letras son las del libro, según el esquema (`WMS_Setup.js:95-106`).

| Col | Nombre | Tipo | Llenas | Ejemplo / nota |
|---|---|---|---|---|
| A | UsuarioID | número/texto | 23/23 | (omitido) |
| B | NombreCompleto | texto | 23/23 | (omitido) |
| C | Password | texto plano | no se exporta | Se lee por posición `r[2]` (`Auth.js:38`) |
| D | Almacenes | número/texto | 23/23 | Dos formatos: `101,102` o el número `101102` (`Auth.js:52-61`) |
| E | Rol | texto | 23/23 | ADMIN 14 · ALMACEN 6 · COMPRAS 3 |
| F | Activo | booleano | 23/23 | TRUE en los 23 |
| G | PermisosVista | texto CSV | 23/23 | dashboard 16 · recepcion 17 · ciclico 17 · conteo 17 · monitor 23 · logistica 20 · compras 3 |
| H | EmailNotificacion | texto | 23/23 | (omitido). Se busca por nombre de encabezado (`Auth.js:72-73`) |
| I, J | VerMoneda, VerIA | — | no existen | Están en el esquema (`WMS_Setup.js:104-105`) pero no en producción. El exportador copia toda columna con encabezado (`Controller_Exportador.js:92`), así que **el libro no las tiene**. Moneda e IA se deciden por rol (`Auth.js:107-135`). [HECHO] |

[HECHO] `Auth.js:26-65` lee de la A a la G por posición. Una columna insertada antes de la H cambia contraseña, almacenes, rol, activo o vistas.

**`WMS_Config`**: A `Clave`, B `Valor`, C `Descripción`. Sin filas.

**`WMS_Maestro_Proveedores`**: A `ProveedorID`, número, 104/104, ej. `13`. B `Nombre`, texto (razón social).

**`WMS_Maestro_Productos`** (todas llenas 1,429/1,429 salvo `MasterID`):

| Col | Nombre | Tipo | Ejemplo |
|---|---|---|---|
| A | ArticuloID | número | `1652` |
| B | Nombre | texto | (nombre del artículo) |
| C | Linea | texto | `PLASTIFAR` |
| D | Clase | texto | `VASOS DESECHABLES` |
| E | SubClase | texto | `VASOS PET` |
| F | ProveedorID | número | `8` |
| G | Activo | número 0/1 | `1` |
| H | EsDependiente | número 0/1 | `1` |
| I | MasterID | número, 587/1,429 | `1651` |
| J | UMB | texto | `PAQUETES ` (con espacio al final) |

**`WMS_Conteos_Header`** (17 columnas):

| Col | Nombre | Tipo | Llenas | Ejemplo |
|---|---|---|---|---|
| A | ConteoID | texto | 1,096 | `RCT-20261013-1204-579` |
| B | FechaCreacion | fecha `aaaa-mm-dd hh:mm:ss.mmm` | 1,096 | `2026-10-13 12:04:41.673` |
| C | TipoOrigen | texto | 1,096 | `Recuento` |
| D | ReferenciaOrigen | texto | 1,096 | `REC - BURDIEZ Y COMPANIA SRL - 13/10` |
| E | AlmacenID | número | 1,096 | `101` |
| F | Estado | texto | 1,096 | `Abierto` |
| G | UsuarioAsignado | número/texto | 1,096 | (omitido) |
| H | Prioridad | texto | 1,096 | `Alta` |
| I | FechaCierre | fecha | 273 | `2026-10-13 10:01:26.571` |
| J | MotivoCierre | texto | 847 | `Reenvío 1/3: Decisión Usuario` |
| K | ReferenciaERP_Cierre | número/texto | 24 | `1.01028731010287e+23`: dos números pegados que Sheets pasó a notación científica, con los dígitos perdidos |
| L | HoraLlegada | hora/número | 455 | `0:00`. Mezcla la hora y el contador de recuentos (E1, A8). En las REC: hora 216, vacía 128, número 8 |
| M | HoraSalida | hora | 212 | `11:30` |
| N | Transporte_Datos | **JSON** | 328 | `{"placa":"…","chofer":"","docs":["A31-006168"],"fotos":[]}` |
| O | ConteoPadreID | texto | 569 | `RCT-20261008-1129-787` |
| P | EntradaERP_Datos | **JSON** | 321 | `[{"doc":"A31-006168","entryID":"20300256","fileUrl":null}]` |
| Q | Estado_Logistica | texto | 320 | `Exportado ERP` |

**`WMS_Conteos_Detalle`** (17 columnas):

| Col | Nombre | Tipo | Llenas | Ejemplo |
|---|---|---|---|---|
| A | DetalleID | texto UUID | 4,802 | `3988ef04-…` |
| B | ConteoID | texto | 4,802 | `RCT-20261013-1204-579` |
| C | ArticuloID | número (en la hoja, con `'` delante) | 4,802 | `1589` |
| D | Descripcion | texto | 4,802 | `PAPEL D/H ROSADO FORMOSA 1X30 - FARDOS` |
| E | UMB_Principal | texto | 4,802 | `FARDO` |
| F | Cantidad_Esperada | número | 4,802 | `0` |
| G | Stock_Snapshot | número | 4,376 | `128.28000000000011` |
| H | Costo_Snapshot | número | 4,376 | `1876.110368` |
| I | Conteo_Cajas | vacía | 0 | — |
| J | Conteo_Unidades | número | 3,607 | `127` |
| K | Cantidad_Averiada | número | 4,802 | `0` |
| L | Comentario_Linea | texto | 98 | `Extra Manual` |
| M | Total_Convertido | número | 3,607 | `128.42` |
| N | Factor_Caja | número | 4,802 | `1` |
| O | Diferencia | número | 4,802 | `0` |
| P | Metadata_Ordenes | **JSON** | 4,802 | `[]` (sin OC) o `[{"orden":"10102360"}]` |
| Q | Cantidad_Recibida_Logistica | número | 1,120 | `50` |

**`WMS_Logistica_Historial`** (16 columnas; se escribe con `appendRow` de 16 valores, `Controller_Logistica.js:356-373`):

| Col | Nombre | Tipo | Llenas | Ejemplo |
|---|---|---|---|---|
| A | Fecha Registro | fecha | 434 | `2026-10-13 10:12:51.640` |
| B | Conteo ID | texto | 434 | `REC-20261013-0959-690` |
| C | Referencia | texto | 434 | `REC - BURDIEZ Y COMPANIA SRL - 13/10` |
| D | Proveedor | texto (sale de partir C) | 434 | `BURDIEZ Y COMPANIA SRL` |
| E | Almacén | número | 434 | `203` |
| F | Usuario | texto (nombre, no ID) | 434 | (omitido) |
| G | Placa Vehículo | número/texto | 434 | (omitido) |
| H | Nombre Chofer | texto; a veces booleano | 422 | (omitido) |
| I | Hora Llegada | hora | 259 | `11:00` |
| J | Hora Salida | hora | 254 | `11:30` |
| K | Documentos | texto (lista unida por comas) | 386 | `A31-006168` |
| L | Total Esperado | número | 434 | `50` |
| M | Total Recibido | número | 434 | `50` |
| N | Diferencia Global | número | 434 | `0` |
| O | Total Averías | número | 434 | `0` |
| P | URLs Fotos | texto (URL separadas por salto de línea) | 150 | (omitido) |

**Columnas JSON** [HECHO, claves que aparecen en la instantánea]:

| Columna | Forma | Claves y tipos | Quién la escribe |
|---|---|---|---|
| `Transporte_Datos` (cabecera N) | objeto | `placa` (texto), `chofer` (texto), `docs` (lista de textos), `fotos` (lista de URL). No aparece ninguna otra clave | `guardarLogisticaAlmacen`, que **arma el objeto desde cero con esas 4 claves** y solo conserva las fotos anteriores (`Controller_Logistica.js:291-311`) |
| `EntradaERP_Datos` (cabecera P) | lista | `doc` (texto), `entryID` (texto), `fileUrl` (URL o `null`) | `cerrarConciliacionCompras` `Controller_Logistica.js:423` |
| `Metadata_Ordenes` (detalle P) | lista | `orden` (texto) | `crearTareaConteo` `Controller_Inventario.js:220,227` |

---

## 3. Pantallas, funciones públicas y puntos de entrada (A3–A5)

### 3.1 Pantallas (A3)

`Index.html:75-104` incluye todas las vistas en una sola página. El menú muestra cada botón según `PermisosVista` (`Global_JS.html:73-90`). El Dashboard no tiene permiso propio: siempre se ve.

| Vista | Archivos | Funciones de servidor que llama | Quién la ve (vista · usuarios) |
|---|---|---|---|
| Inicio de sesión | `Modal_Login.html`, `Global_JS.html:29-98` | `verificarCredenciales`. Al entrar: `getFiltrosDisponibles`, `getProveedoresCache` | Todos |
| Dashboard | `View_Dashboard.html`, `JS_Dashboard.html` | `getDashboardBI(token)` | Siempre visible · 23 |
| Recepción | `View_Recepcion.html`, `JS_Recepcion.html`, `Modal_PreRecepcion.html` | `getOrdenesPendientes`, `getProductosProveedor`, `getSucursalesVirtuales`, `crearTareaRecepcion`, `enviarReporteTransito` | `recepcion` · 17 |
| Conteo cíclico | `View_Ciclico.html`, `JS_Ciclico.html` | `buscarProductosAvanzadoEx`, `crearTareaCiclico`, `crearInventarioPorClase`, `crearInventarioGeneral` | `ciclico` · 17 |
| Mis tareas | `View_Tareas.html`, `JS_Tareas.html` | `obtenerMisConteos` | `conteo` · 17 |
| Ejecución (se abre desde Mis tareas) | `View_Ejecucion.html`, `JS_Ejecucion.html`, `Modal_Diferencias.html`, `Modal_ExtraEjecucion.html`, `Global_JS.html:167-374` | `obtenerDetalleConteo`, `registrarImpresionConteo`, `guardarAvanceConteo`, `guardarYFinalizar`, `calcularDiferencias`, `cerrarConRecuento` o `cerrarConAjuste` (`Global_JS.html:345`), `guardarReferenciaSIC`, `cancelarConteo`, `getEstadoLogistico`, `getHeaderInfoRapido`, `enviarHojaConteoManual`, `agregarProductoExtraConteo`, `buscarProductosAvanzado` | `conteo` · 17 |
| Monitor global | `View_Monitor.html`, `JS_Monitor.html` | `getReporteSeguro` con lista blanca de 30 reportes (`Controller_Reportes.js:2508-2530`), `getReporteKardex`, `getDashboardCalidad`, `getTrazabilidadJerarquica`, `buscarProductosSQL`, `crearCiclicoDesdeConteosCierre`, cuatro `expediente*`, `iaSugerenciasReporte`, seis `exportarExcel*`, `enviarReportePDF`, `enviarSeguimientoPDF`, `enviarKardexPDF` | `monitor` · **23, todos** |
| Logística & Cierre | `View_Logistica.html`, `JS_Logistica.html` | `getRecepcionesPendientesLogistica`, `obtenerDetalleCierreLogistico`, `guardarLogisticaAlmacen`, `cerrarConciliacionCompras`. El rol decide qué mitad se ve (`JS_Logistica.html:91-106`) | `logistica` · 20 |

[HECHO]
- La vista `compras` existe en los datos (3 usuarios), pero ningún botón la usa (`Global_JS.html:80-86`).
- Las vistas solo ocultan botones en el navegador.
- En el servidor:
  - El **rol** se verifica en Logística (`validarPermisoLogistica`, `Controller_Logistica.js:36-75`), pero sobre el `uid` que manda el navegador (E1, A10).
  - **Moneda e IA** se verifican con el token de sesión (`Auth.js:107-164`, `Controller_Reportes.js:2532-2539`).

### 3.2 Funciones públicas (A4)

**Método** [HECHO]: son «llamables» todas las funciones de primer nivel cuyo nombre no termina en `_` (E1, A15). La lista completa, con archivo:línea, qué leen y qué escriben, está en el **Apéndice A**.

**Totales por archivo** (producción, sin `Setup_Clon.js`). «Escriben» incluye las que escriben a través de otra función del proyecto.

| Archivo | Llamables | Escriben en pestañas | Tocan el SIC | Las usa una pantalla |
|---|---|---|---|---|
| `Controller_Expediente.js` | 109 | 5 | 7 | 5 |
| `Controller_Reportes.js` | 43 | 0 (6 escriben en libros temporales) | 31 | 34 |
| `Controller_Cartera.js` | 31 | 0 | 2 | 1 |
| `Controller_Automation.js` | 26 | 2 | 11 | 0 |
| `Controller_Inventario.js` | 23 | 16 | 14 | 14 |
| `Controller_AuditoriaRecepciones.js` | 21 | 0 | 1 | 0 (la llama `getReporteAuditoriaERP`, de la lista blanca) |
| `Controller_IA.js` | 18 | 0 | 0 | 1 |
| `Controller_ConteosCierre.js` | 16 | 1 | 3 | 2 |
| `Controller_Dashboard.js` | 15 | 3 (caché) | 8 | 2 |
| `Controller_Saldos.js` | 14 | 0 | 2 | 1 |
| 14 archivos más | 109 | 10 | 27 | 21 |
| **Total** | **425** | **37** | **106** | **81** (51 directo, 30 solo por la lista blanca) |

[HECHO] `apendice_a4.py`. Las cifras de «escriben» y «SIC» siguen las llamadas dentro del proyecto, sin contar nombres en comentarios ni en textos.

**SQL con datos del cliente:** ya respondido en E1, A15. Son 39 funciones, marcadas en el apéndice:
- `ejecutarConsultaSQL`;
- 19 auxiliares que reciben `config`;
- 19 reportes que concatenan fechas.

**Hallazgos de A4 que no estaban en E1** [HECHO por lectura; nada se probó]:

1. **`_expHoja(nombre, encabezado, crear)` es llamable** y crea una pestaña con el nombre que se le pase (`Controller_Expediente.js:2410-2414`). Empieza con `_` pero no termina en `_`.
   - [INFERENCIA] Una pestaña `WMS_…` creada así detendría el cierre (sección 5).
2. **`exportarInstantanea()` y `exportarHoja(nombre, desde, cantidad)` son llamables** (`Controller_Exportador.js:143,167`). Devuelven todas las pestañas `WMS_*` con correos, roles y almacenes; solo quitan `Password`.
3. **Cinco funciones mandan correo, desde la cuenta del WMS, a la dirección que pase el llamador:**
   - `enviarHojaConteoManual(conteoId, targetEmail)` `Controller_Notificaciones.js:78`;
   - `enviarReporteTransito(sucursalId, emailOpcional)` `Controller_Recepcion.js:203`;
   - `enviarKardexPDF(dataReporte, emailDestino)` `Controller_Monitor.js:609`;
   - `enviarReportePDF(payload, email)` `Controller_Reportes.js:4251`;
   - `enviarSeguimientoPDF(payload, email)` `:4295`.
4. **También son llamables funciones de mantenimiento:**
   - `crearEstructuraBaseDatos` (crea pestañas y columnas, `WMS_Setup.js:84`);
   - `sincronizarMaestrosDesdeSQL` (reescribe los dos maestros, `Controller_Maestros.js:443`);
   - `verificarVencimientoConteos` (cancela tareas de más de 120 h, `Controller_Automation.js:229`);
   - `configurarConexionSIC` (reescribe propiedades con valores fijos del archivo, `Setup_Conexion.js:47`).
5. **Escrituras que confían en el `uid` del navegador:** ver E1, A10. Las únicas escrituras que exigen el token de sesión son las cuatro del Expediente (`_expUsuarioToken`, `Controller_Expediente.js:2650-2655`). Dos de ellas usan además `LockService` (`:2675`, `:2708`).

**Las funciones que crean una REC** (lo que el check-in tendría que reproducir) [HECHO]:
- `crearTareaRecepcion(items, provNombre, suc, uid)` (`Controller_Recepcion.js:194-198`) arma la referencia `REC - <nombre> - dd/MM` y llama a `crearTareaConteo('Recepcion', …)`.
- `crearTareaConteo` (`Controller_Inventario.js:189-235`):
  - escribe la cabecera con `appendRow` (`:197`) y las líneas con `setValues` (`:231`);
  - consulta el SIC para los factores de las presentaciones;
  - manda el correo de creación (`notificarCreacionTarea`).
- El proveedor viaja como **nombre**, no como ID.

### 3.3 Puntos de entrada web (A5)

| Entrada | Dónde | Parámetros | Responde | Autenticación |
|---|---|---|---|---|
| `doGet(e)` | `Main.js:7-18` | No lee `e` | La página `Index` (HtmlService, modo IFRAME, viewport móvil) | Ninguna. El inicio de sesión es una pantalla (`verificarCredenciales`, `Auth.js:17-100`) |
| `doPost` | **No existe** | — | — | — |
| `google.script.run` | Las 425 funciones llamables | Los que reciba cada función | Su valor de retorno | Ninguna propia. El token de sesión (UUID en `CacheService` 6 h, `Auth.js:82-83`) solo lo usan `getReporteSeguro` (para quitar montos), `getDashboardBI`, la IA y las escrituras del Expediente |

[HECHO] La búsqueda de `doPost`, `ContentService`, `e.parameter` y `e.postData` en los `.js` del WMS da 0 resultados.

**Implementación y alcance** (copia de producción, `appsscript.json`, 09/10):
- [HECHO] `executeAs: USER_DEPLOYING`, `access: ANYONE_ANONYMOUS` y zona `America/Santo_Domingo`.
- [HECHO] Alcances declarados a mano: `script.projects`, `script.external_request`, `spreadsheets`, `drive` y `script.send_mail`.
- [INFERENCIA] Falta el alcance de disparadores (`script.scriptapp`), así que el código de producción no puede crear ni listar disparadores. Lo advierte el propio exportador (`Controller_Exportador.js:246-248`).
- [HECHO, prueba de esta sesión, archivo de trabajo fuera del repositorio] El 02/10/2026 a las 11:33, una petición sin sesión de Google (`curl`) a la URL `/exec` de la implementación de producción devolvió la página del WMS (título «WMS DPE Unified v10.1»). Minutos antes había respondido «Acceso denegado» dos veces.

---

## 4. Integraciones, propiedades y disparadores (A6–A8)

### 4.1 Integraciones (A6)

**SIC.** Todo pasa por `ejecutarConsultaSQL` (`Config.js:46-90`):
- Es un POST SOAP `ExecSpDataSet` a `WS_URL_DPE`, o a la URL que se pase (la de Optimar).
- El sobre lleva `WS_CONN`, y el nombre de base va como prefijo de tabla.
- Solo lectura (E1, A11).

Tablas por módulo [HECHO, búsqueda de `.dbo.T…`]:

| Módulo | Tablas del SIC |
|---|---|
| Recepción | `TsupOrdenesCompras`, `TsupOrdenesComprasDetalle`, `TsupRecepcionMercancias`, `TsupRecepcionMercanciasDetalle`, `TsupProveedores`, `TinvArticulos`, `TinvLineas`, `TinvDespachoMercancias`, `TinvDespachoMercanciasDetalle` |
| Inventario (conteos) | `TinvArticulos`, `TinvArticulosAlmacenes`, `TinvArticulosDependientes`, `TinvMedidas`, `TsupLiquidacionMercanciasDetalle` |
| Maestros | `TinvArticulos`, `TinvArticulosAlmacenes`, `TinvArticulosDependientes`, `TinvClases`, `TinvClasesSub`, `TinvLineas`, `TinvMedidas`, `TsupProveedores` |
| Reportes, Monitor, Dashboard, Expediente, Cartera, Saldos, Sobreventa, Traslados, Conteos y cierre, Auditoría de recepciones | Además: `TinvMovimientos`, `TinvMovimientosDetalle`, `TinvTransacciones`, `TinvClaseMovimientos`, `TinvTomaFisica` y su detalle, `TvenFacturas` y su detalle, `TvenFacturasEnvios` y su detalle, `TvenPedidos` y relacionadas, `TvenDevoluciones` y su detalle, `TcliClientes`, `TcliMovimientosCuentas`, `TsupChoferes`, `TsupVehiculos`, `TsysUsuarios`, `TinvArticulosMargenes` |

Los 14 controladores que consultan el SIC usan las dos bases. La recepción de OC usa solo DPE (E1, A1).

**Drive** [HECHO]:

| Carpeta (propiedad) | Qué se guarda | Dónde |
|---|---|---|
| `DRIVE_FOLDER_ID` | Fotos de Logística y facturas de Compras, con nombre `LOG_<fecha>_<n>_<archivo>` y **compartidas «cualquiera con el enlace»** | `procesarArchivosLogistica` `Controller_Logistica.js:446-479` (`:468`) |
| `EXPORT_FOLDER_ID` | La instantánea `wms_instantanea_aaaammdd_hhmm.json.gz`; se conservan 14 | `exportarInstantaneaADrive` `Controller_Exportador.js:184-211` |
| (ninguna) | Excel: un libro temporal que se baja como xlsx con el token OAuth y luego se manda a la papelera | `exportarTablaExcel` y otras 5, `Controller_Reportes.js:3784-4235` |

**Correos** (`MailApp`). [INFERENCIA] Salen de la cuenta que implementa, porque `executeAs: USER_DEPLOYING`.

| Función | Cuándo | Destinatarios |
|---|---|---|
| `notificarCreacionTarea` `Controller_Notificaciones.js:10` (envío `:46`) | Al crear una tarea | Usuarios del almacén (`getEmailsPorAlmacen`, `Auth.js:208`) |
| `notificarCierreConteo` `Controller_Notificaciones.js:58` (`:69`) | Al cerrar un conteo | Usuarios del almacén |
| `notificarRecepcionFisica` `Controller_Notificaciones.js:450` (`:556`) | Al guardar Logística | Usuarios del almacén |
| `notificarCierreFinalRecepcion` `Controller_Notificaciones.js:568` (`:661`) | Al cerrar Compras | Usuarios del almacén |
| `registrarImpresionConteo` `Controller_Inventario.js:428` (`:439`) | Al imprimir la hoja | Destino calculado en la función |
| `verificarVencimientoConteos` `Controller_Automation.js:229` (`:265`, `:280`) | Aviso a 72 h y cancelación a 120 h | Usuarios del almacén |
| `procesarEnvioReporte` `Controller_Automation.js:415` (`:552`), `generarYEnviarReporteSemanalConteos` `:880` (`:1130`) | Reportes programados | `EMAIL_NOTIFICATIONS` y usuarios |
| `enviarHojaConteoManual`, `enviarReporteTransito`, `enviarKardexPDF`, `enviarReportePDF`, `enviarSeguimientoPDF` | A pedido desde una pantalla | **La dirección que pasa el llamador** (ver 3.2) |

**Otras salidas** [HECHO]:
- La IA llama a `https://integrate.api.nvidia.com/v1/chat/completions` (`Controller_IA.js:28,245`).
- `probarNuevoWebService` (`Auth.js:265`) prueba el servicio SOAP.

**Exportador:** E1, A12. Este documento agrega que `exportarInstantanea` es llamable (3.2) y la cadencia real observada (4.3).

### 4.2 Script Properties (A7)

Solo nombres [HECHO, búsqueda de `getProperty` y `setProperty`]. Cuáles están cargadas en producción: [NO DETERMINADO]; las reglas 2 y 5 impiden mirarlo.

| Propiedad | Para qué | Dónde |
|---|---|---|
| `WS_URL_DPE` | URL del servicio SOAP de DPE | `Config.js:22`, `Auth.js:268`, `Setup_Conexion.js:86` |
| `WS_URL_SIC` | URL del servicio de Optimar | `Config.js:23` |
| `WS_URL_OPTIMAR` | Alternativa a la anterior, solo en la verificación | `Setup_Conexion.js:87` |
| `WS_CONN` | Identificador de conexión que viaja en el sobre SOAP | `Config.js:24,50,60` |
| `DB_NAME_DPE`, `DB_NAME_SIC` | Prefijo de base en el SQL (tienen valor por defecto en el código) | `Config.js:25-26` |
| `DRIVE_FOLDER_ID` | Carpeta de fotos y facturas | `Config.js:27`, usada en `Controller_Logistica.js:450` |
| `EMAIL_NOTIFICATIONS` | Destinatarios fijos de reportes | `Config.js:28` |
| `EXPORT_FOLDER_ID` | Carpeta de instantáneas | `Controller_Exportador.js:40,186` |
| `WARNED_72H` | Estado: tareas ya avisadas a 72 h | `Controller_Automation.js:236,296` |
| `NVIDIA_API_KEY` | Clave de la IA | `Controller_IA.js:42,48` |
| `IA_MODELO`, `IA_ACTIVA`, `IA_PENSAMIENTO` | Modelo, interruptor y modo de la IA | `Controller_IA.js:43-45` |

[HECHO] `configurarConexionSIC` (`Setup_Conexion.js:47-75`) reescribe `WS_URL_*` y `WS_CONN` con valores fijos del archivo.

Fuera de Script Properties [HECHO]: la sesión vive en `CacheService` con la clave `wms_tok_<uuid>` (`Auth.js:82`).

### 4.3 Disparadores (A8)

Lo declarado en el código está en E1, A9. Esta etapa agrega:

**Funciones manejadoras** (nombres que empiezan con `trigger`, más dos):
- `Controller_Automation.js`:
  - `triggerReporteMatutino` `:37`;
  - `triggerReporteVespertino` `:48`;
  - `triggerReporteCalidadSemanal` `:59`;
  - `triggerReporteSemanalConteos` `:69`;
  - `triggerVerificarVencimientoConteos` `:87`;
  - `triggerReporteSeguimientoSemanal` `:163`;
  - `triggerReporteSeguimientoMensual` `:186`;
  - `triggerReporteCalidadMensual` `:395`.
- `Controller_Dashboard.js`: `triggerRefreshDashboardCache` `:34` y `triggerRefreshDashboardBI` `:523`.
- `exportarInstantaneaADrive` `Controller_Exportador.js:184`.
- `ejecutarReporteSemanalAutomatico` `Controller_Recepcion.js:290`.

**Creación desde el código:**
- [HECHO] Solo dos funciones crean disparadores:
  - `instalarTriggers` (`Controller_Automation.js:211-222`): sábados y día 1, a las 7 h;
  - `instalarDisparadorExportacion` (`Controller_Exportador.js:214-219`): diario a las 19 h.
- [INFERENCIA] Sin el alcance de disparadores en producción (3.3), los disparadores reales se instalaron a mano desde el editor.

**Cadencia observada del exportador** [HECHO, nombres de archivo en la carpeta]:
- 14 instantáneas del 13/10, de las 10:44 a las 12:53: una cada 9 a 12 minutos.
- La carpeta guarda solo las últimas 14, unas 2 h 20 min de historia.

**Simple:** `onOpen` agrega el menú «WMS Admin V15»: Actualizar estructura, Sincronizar maestros y Ver versión (`WMS_Setup.js:17`). No hay `onEdit`.

---

## 5. Lectura del cierre (A9)

**Camino** [HECHO]:
1. Drive para escritorio deja la carpeta `WMS_INSTANTANEAS` en esta PC.
2. `instantanea_nueva` (`cierre_semanal/cargar.py:288-336`) elige la más reciente del libro registrado (`ctl.parametro wms.libro_id`).
3. `extraer` (`extraer_wms.py:274-341`) revisa cada pestaña y la guarda en `stg.wms_hoja` como diccionario {encabezado: valor} (`_empacar`, `:253-265`).
4. `cargar_conteos` (`cargar.py:794`), `cargar_recepciones_wms` (`:1212`) y R12 (`regla_r12.py:80-92`) leen desde `stg` **por nombre de encabezado**:
   - `dict(zip(cabecera, fila))` en `cargar.py:383-385`;
   - `json.loads(valores)` en `:785-792`;
   - `v.get("ConteoID")` en `regla_r12.py:85`.

En el cierre no hay ninguna lectura por posición.

**Pero la revisión es estricta con el orden y con las pestañas** [HECHO, `extraer_wms.py:226-250`]. Una pestaña con reparos deja la extracción en `error` (`extraer_wms.py:335`) y la carga se detiene con «la instantánea llegó con reparos» (`cargar.py:334-335`).

| Cambio en el libro | Qué pasa en el cierre | Fuente |
|---|---|---|
| Columna nueva **al final**, con encabezado | Pasa: solo se exige que las primeras columnas sean las declaradas. Se guarda en `stg`, pero ningún módulo la usa | `extraer_wms.py:239` |
| Columna nueva **sin encabezado** | El exportador la descarta | `Controller_Exportador.js:92` |
| Columna insertada en medio, renombrada o movida | Reparo «las columnas no cuadran» → error → **se detiene** | `extraer_wms.py:239-244` |
| Pestaña `WMS_*` nueva no declarada en `ESQUEMA` (`extraer_wms.py:55-79`) ni en `OPCIONALES` (`:94`) | Reparo «hoja no declarada en el diccionario» → error → **se detiene** | `extraer_wms.py:236-238` |
| Pestaña declarada en `ESQUEMA` que llega sin filas | Reparo «la hoja vino vacía» → error | `extraer_wms.py:248-249` |
| Falta una pestaña del `ESQUEMA` | Reparo → error | `extraer_wms.py:311-313` |
| Instantánea de más de 36 h | Reparo → error | `cargar.py:253`, `extraer_wms.py:318-327` |
| Pestaña sin el prefijo `WMS_` | No llega: el exportador no la copia | `Controller_Exportador.js:68-75` |

**Qué columnas usa el cierre** [HECHO]:

| Pestaña | Columnas que pasan a `mod` | Dónde |
|---|---|---|
| `WMS_Conteos_Header` | ConteoID, FechaCreacion, TipoOrigen, AlmacenID, Estado, FechaCierre, ConteoPadreID, ReferenciaOrigen, Estado_Logistica, Transporte_Datos (`placa`, `chofer`, `docs`, `fotos`, con `.get`: una clave nueva se ignora), EntradaERP_Datos | `cargar.py:794-900` (conteos), `:1250-1290` (recepciones). R12 la recorre completa |
| `WMS_Conteos_Detalle` | DetalleID, ConteoID, ArticuloID, Cantidad_Esperada, Stock_Snapshot, Conteo_Unidades, Conteo_Cajas, Total_Convertido, Diferencia, Cantidad_Averiada, Cantidad_Recibida_Logistica, Metadata_Ordenes (`orden`) | `cargar.py:847-870`, `:1232-1248` |
| `WMS_Logistica_Historial`, `WMS_Usuarios`, `WMS_Maestro_*`, `WMS_Config` | Ninguna: quedan solo en `stg` | Búsqueda de su nombre en `cierre_semanal/*.py`. `cargar.py:377-379` solo cuenta filas |

[HECHO] El proveedor de una REC no sale de un ID. El cierre lo toma partiendo `ReferenciaOrigen` por `" - "` y usando el segundo trozo (`cargar.py:1258-1259`), igual que Logística (`Controller_Logistica.js:350-351`).

**Respuesta a A9:** se pueden **agregar columnas al final** de una pestaña existente sin romper el cierre, siempre que tengan encabezado [HECHO]. El propio WMS sí lee por posición: `Auth.js:26-65`, `Controller_Logistica.js:285-311` y `getReporteRecepcionProveedor` con `r[0]` a `r[15]` (`Controller_Reportes.js:2039-2057`). Por eso una columna **en medio** rompe a la vez el WMS y el cierre [HECHO].

---

## 6. Opciones para guardar el check-in (B1–B3)

### 6.1 Comparación (B1 y B2)

Opciones:
- **(a)** `WMS_Logistica_Historial`.
- **(b)** Columnas nuevas en `WMS_Conteos_Header` o claves nuevas en `Transporte_Datos`.
- **(c)** Una pestaña nueva en el mismo libro.

En cada celda: **Existe**, **Parcial** o **Falta** hoy, con la fuente. Los datos son de la instantánea del 13/10 salvo que se cite código.

| Campo o criterio | (a) Historial | (b) Cabecera / `Transporte_Datos` | (c) Pestaña nueva |
|---|---|---|---|
| **Proveedor** | Parcial: col D, texto partido de la referencia, sin ID | Parcial: col D `REC - <nombre> - dd/MM`, texto, sin ID (`Controller_Recepcion.js:195`) | Falta; se define |
| **OC** | Falta: solo se llega por `Conteo ID` → detalle P | Parcial: no está en la cabecera; está por línea en el detalle P (`Metadata_Ordenes`) | Falta; se define |
| **Almacén** | Existe: col E | Existe: col E | Falta; se define |
| **Hora de llegada** | Existe: col I (259 de 434 llenas) | Parcial: col L, que también guarda el contador de recuentos (E1, A8). Logística la **pisa con vacío** si no la teclea (`Controller_Logistica.js:302`) | Falta; se define |
| **Placa** | Existe: col G | Existe: `Transporte_Datos.placa`. En 150 de 324 REC vivas con datos de transporte no hay placa real: 148 sin ningún dígito y 2 con un solo carácter repetido | Falta; se define |
| **Motivo si no hay placa** | Falta como campo. [HECHO] Hoy el motivo se teclea **en el lugar de la placa**: «no tiene» 83, «no se visualiza» 45, «no se ve» 7, «no visualiza» 4, «error» 2, «prueba» 2… La placa es obligatoria solo en el navegador (`JS_Logistica.html:291`) | Igual que (a): el motivo queda dentro de `placa` | Falta; se define |
| **Chofer** | Existe: col H | Existe: `Transporte_Datos.chofer` | Falta; se define |
| **Número de factura** | Parcial: col K, lista unida por comas, sin distinguir factura de NCF | Parcial: `Transporte_Datos.docs`, lista de textos. 15 REC vivas sin documentos | Falta; se define |
| **NCF** | Falta | Falta. Una clave nueva en el JSON **se perdería** al guardar Logística, que lo rehace con 4 claves (`Controller_Logistica.js:305-311`) | Falta; se define |
| **Foto de la factura** | Existe: col P, URL separadas por salto de línea | Existe: `Transporte_Datos.fotos`. Logística conserva las anteriores y agrega (`Controller_Logistica.js:291-299`) | Falta; se define |
| **Productos que trae la factura** | Falta: solo totales (L–O) | Parcial: son las líneas de la REC en el detalle. No hay columna «viene en la factura» ni cantidad facturada; lo que no llegó se borra sin registro (E1, A2) | Falta; se define |
| **Usuario** | Existe: col F, nombre y no ID | Existe: col G `UsuarioAsignado`, el `uid` del creador | Falta; se define |
| **Rechazo sin OC** | Falta. Hoy toda fila apunta a una REC (0 filas sin REC existente) | Falta. Una fila de cabecera es una tarea: un rechazo sería una tarea sin conteo, y la vería el vencimiento de 120 h, la bandeja de Logística, Mis tareas, R04 y R12. Hoy 20 REC vivas no tienen ninguna OC en sus líneas (extras o traslados, E1) | Falta; se define |
| **¿Una sola fila por recepción?** | **No**: es una bitácora. 61 de 328 REC tienen más de una fila, hasta 8. Su llave es `Conteo ID + Fecha Registro` (`extraer_wms.py:84`) | **Sí**: una fila por REC. La unicidad de `ConteoID` no está garantizada (2 duplicados en CIC, E1, A10) | **Sí**, por diseño. Sheets no impone llaves |
| **¿Permite impedir facturas repetidas (proveedor + NCF)?** | No hay NCF. Documentos es texto libre concatenado. Sin `LockService` | No hay NCF. Habría que recorrer y parsear el JSON de todas las filas. Sin `LockService` en recepción (E1, A10). Hoy hay 15 pares proveedor+documento repetidos entre REC vivas | Sí es posible verificarlo antes de escribir, leyendo la pestaña. Sin `LockService` dos escrituras simultáneas pasan las dos. Precedente con bloqueo: Expediente (`Controller_Expediente.js:2675-2685`) |
| **Impacto en el exportador** | Ninguno: ya se exporta. Las columnas nuevas salen si tienen encabezado (`Controller_Exportador.js:92`) | Ninguno para claves del JSON. Las columnas nuevas al final salen si tienen encabezado | Con prefijo `WMS_` se exporta sola cada ~10 min, con todo su contenido (solo se excluye `Password`). Sin prefijo, no llega al cierre |
| **Impacto en el cierre (R04)** | Ninguno: el cierre no la usa más allá de `stg` (sección 5). Por lo mismo, **un check-in guardado aquí no llegaría a R04** | R04 vería la REC igual que hoy, si la referencia mantiene el formato `REC - <nombre> - dd/MM`: el proveedor sale de partirla (`cargar.py:1258-1259`). Las claves nuevas del JSON se ignoran (`:1261-1278`). Las columnas al final pasan | **Detiene la carga** hasta que la pestaña se declare en `extraer_wms.py` (`ESQUEMA` u `OPCIONALES`). Si se declara en `ESQUEMA` y nace vacía, también da error (`:248`). Precedente: las dos del Expediente están en `OPCIONALES` (`:90-94`). R04 no la leería sin cambios en `cargar.py` |
| **Impacto en las pantallas** | `getReporteRecepcionProveedor` deduplica por `Conteo ID` y se queda con la fila **más reciente** (`Controller_Reportes.js:2039-2046`). [INFERENCIA] Una fila de check-in desplazaría a la de Logística, o al revés, y un rechazo sin REC contaría como recepción | La bandeja de Logística lee y **reescribe** L, M y N (`Controller_Logistica.js:302-311`). El código lee por posición, así que columnas al final no lo desplazan. Columnas en medio sí | Ninguna pantalla la lee. Las pantallas actuales no cambian, salvo lo que el check-in escriba en la cabecera y el detalle al crear la REC |

### 6.2 Notas de la comparación

- **Ninguna opción evita escribir en la cabecera y el detalle.** El check-in «crea la tarea REC como hoy», y la REC vive en `WMS_Conteos_Header` y `WMS_Conteos_Detalle` (`crearTareaConteo`). Las tres opciones son sobre dónde va **lo demás**: transporte, factura, NCF, foto y rechazo. [HECHO]
- **(b) choca con Logística.** La pantalla de Logística sigue escribiendo placa, chofer, documentos, horas y fotos sobre la misma REC. Lo que ponga el check-in en L, M o N lo puede reemplazar el guardado posterior de Logística. [HECHO] `Controller_Logistica.js:302-311`
- **(c) depende del cierre.** Su compatibilidad con el cierre requiere tocar `extraer_wms.py` **antes** de que la pestaña aparezca en el libro. [HECHO]
- **Un nombre sin `WMS_` evitaría la parada del cierre pero lo dejaría a ciegas.** [INFERENCIA]

### 6.3 Otras pestañas que pueden servir (B3)

- **`WMS_Maestro_Proveedores`** (104 filas, ID y nombre): ya es la lista del buscador de proveedores (`getProveedoresCache`). Es la única fuente de `ProveedorID` dentro del libro; la REC guarda solo el nombre. [HECHO]
- **`WMS_Usuarios`:**
  - Es la identidad del encargado (rol, almacenes, correo).
  - No tiene ningún vínculo con Telegram.
  - Una columna con encabezado propio **al final** no altera el inicio de sesión, que lee de la A a la G por posición y lo demás por nombre. [HECHO lectura de `Auth.js:26-73`; INFERENCIA sobre el efecto]
- **`WMS_Conteos_Detalle`:** guarda los productos de la REC con su OC (col P), pero no tiene dónde marcar «viene en la factura» ni la cantidad facturada. [HECHO]
- **`WMS_Config`:** clave/valor, vacía y sin lectores. Sirve para parámetros, no para registros. [HECHO]
- **`WMS_Expediente_Acciones`:** no sirve por contenido. Es el precedente más cercano de pestaña nueva bien resuelta: se crea al usarla, exige token, usa bloqueo y el cierre la tiene como opcional. [HECHO] `Controller_Expediente.js:2597-2685`, `extraer_wms.py:90-94`

---

## 7. Infraestructura para el bot (C1–C5)

### C1. Flujos de n8n en el repositorio

**No hay.** La búsqueda de `*n8n*`, `*workflow*.json` y `*flujo*.json` en el repositorio, sin `data/`, `.git/` ni `.claude/`, da 0 archivos. [HECHO]

Lo que se sabe del flujo sale del lado del cierre [HECHO del cierre; el flujo en sí: NO DETERMINADO]:
- Recibe paquetes con `"tipo"`: `resumen`, `paquete`, `pulso`, `ejecutivo`, `escalamiento` y `documento`.
- Reparte por Telegram según `"audiencia"` (`gerencia`, `operacion`…).
- Guarda el último paquete y contesta los botones de un teclado fijo, cuyas claves están en `pulso.py:110-113` (`pulso.py:69-74`).

### C2. Cómo llama hoy el cierre a n8n

[HECHO]
- **Función:** `notificar.enviar(url, token, cuerpo, espera=40)` (`cierre_semanal/notificar.py:163-178`).
  - POST con JSON UTF-8 (`default=str` para fechas).
  - Cabeceras:
    - `Content-Type: application/json; charset=utf-8`;
    - `X-Cierre-Token: <N8N_CIERRE_TOKEN>`;
    - `User-Agent: cierre-semanal/1.0`, porque n8n rechaza con 403 el agente por defecto de Python (`:170`).
  - Éxito = HTTP 2xx. Solo entonces se marca `aud.notificacion` (`:212-216`).
- **Variables de `.env`:** `N8N_CIERRE_WEBHOOK` y `N8N_CIERRE_TOKEN` (`notificar.py:29-30,187`).
  - La URL es `https`, con ruta `/webhook/…`, en un host bajo `dplasticosedison.com`. No es local. El valor no se muestra.
- **Quién llama:**

  | Archivo | Paquetes |
  |---|---|
  | `notificar.py:187-216` | `resumen` |
  | `pulso.py:1210-1266` | `paquete`, `pulso`/`ejecutivo`, `escalamiento` |
  | `entrega.py:81-118` | `documento`: el PDF en base64 con `caption` y `audiencia` |

- **Sentido:** la PC empuja. n8n «vive en un servidor y no puede leer el ERP ni esta base» (`ciclo.py:5-6`).

### C3. Esta máquina

| Herramienta | Estado | Comando |
|---|---|---|
| n8n | **No instalado**. No hay `~/.n8n` y nada escucha en 5678 | `where n8n`, `Get-Command n8n`, `netstat -ano` |
| Docker | **No instalado** | `docker --version`, `Get-Command docker` |
| Node | v24.19.0 (npm 11.17.0) | `node -v`, `npm -v` |
| Python | 3.14.7. Paquetes relevantes: `pyodbc` 5.3.0, `pandas` 3.0.5, `reportlab` 5.0.1, `matplotlib` 3.11.1. **Sin** librerías de Telegram, ni `requests` o `httpx`, ni marco web | `python --version`, `python -m pip list` |
| clasp | Instalado, global por npm | `Get-Command clasp` |
| git | 2.55.0 | `git --version` |
| ngrok, cloudflared, pm2 | No instalados | `Get-Command` |

**Telegram en el código** [HECHO]:
- No hay ninguna variable de bot ni de chat. La búsqueda de `TELEGRAM`, `BOT_TOKEN`, `CHAT_ID`, `chat_id` y `api.telegram` en `.py`, `.js`, `.gs` y `.ps1` da 0 resultados.
- Nombres de variables del `.env`:
  - `SQL_SERVER`, `SQL_DATABASE`, `OPT_DATABASE`, `SQL_USE_WINDOWS_AUTH`, `SQL_USER`, `SQL_PASSWORD`, `SQL_DRIVER`;
  - `KARDEX_DIAS`;
  - `TABLERO_TOKEN`, `TABLERO_URL`;
  - `WMS_INSTANTANEAS`;
  - `N8N_CIERRE_WEBHOOK`, `N8N_CIERRE_TOKEN`.
- El bot «Cierre Diario DPE» vive en n8n.

### C4. ¿El WMS ya habla con Telegram o n8n?

**No.** La búsqueda de `telegram`, `n8n` y `webhook` en los `.js` y `.html` del WMS da 0 resultados. Las únicas salidas del WMS por `UrlFetchApp` son tres [HECHO]:
- el servicio SOAP del SIC (`Config.js:78`, `Auth.js:287`, `Setup_Conexion.js:141`);
- la IA (`Controller_IA.js:245`);
- la exportación a xlsx de Google (`Controller_Reportes.js:3813-4235`).

La relación con n8n es indirecta: el WMS deja la instantánea en Drive, el cierre la lee en esta PC y el cierre empuja a n8n.

### C5. Qué tendría que existir para que un bot externo escriba en el WMS

Solo se describe; no se diseña.

1. **Una entrada que acepte peticiones de fuera.**
   - Hoy no existe: no hay `doPost` (3.3).
   - El repositorio ya tiene un precedente de entrada con clave: el `doPost` del tablero, con `TOKEN` en Propiedades (`apps_script/Codigo.gs:72-84`). Quedó descartado porque el dominio no lo dejó usar (`apps_script/README.md:20-25,50-68`). [HECHO]
2. **Que esa entrada sea alcanzable sin una sesión de Google.** La evidencia se contradice:
   - **A favor:**
     - la implementación de producción declara `ANYONE_ANONYMOUS` y `USER_DEPLOYING`;
     - el 02/10 respondió la página a una petición anónima (3.3).
   - **En contra:**
     - el administrador de `optimarrd.com` «tiene desactivado el acceso "cualquier persona"», y `clasp deploy` lo rechazó;
     - además fuerza «ejecutar como el usuario que accede» (`apps_script/README.md:20-25,52-58`);
     - el cierre lo tiene anotado igual (`extraer_wms.py:214-219`).
   - **Sin resolver:**
     - si la implementación de producción conserva el acceso anónimo porque es anterior a la política;
     - de qué dominio es la cuenta dueña;
     - si una entrada nueva en ese mismo proyecto heredaría ese acceso.

   [NO DETERMINADO]: saberlo exige probar un despliegue, y la regla 2 lo prohíbe.
3. **Una clave secreta guardada como Script Property.** Hoy no hay ninguna para escritura externa (4.2). [HECHO]
4. **Una identidad del usuario del bot.** Las escrituras actuales confían en el `uid` del llamador (E1, A10), y `WMS_Usuarios` no tiene vínculo con Telegram (6.3). [HECHO]
5. **El camino de la foto.** Hoy los archivos llegan al servidor como base64 dentro de `filesData` (`{data, mimeType, fileName}`). Van a `DRIVE_FOLDER_ID` con enlace público (`Controller_Logistica.js:446-470`). [HECHO]
6. **Las OC del proveedor.** Se consultan en vivo desde el WMS (`getOrdenesPendientes`, E1, A1). [INFERENCIA]
   - Un bot en n8n no puede leer el SIC directo (`ciclo.py:5-6`): tendría que pedírselas al WMS.
   - Un bot en esta PC sí podría leerlo, con la conexión de solo lectura del cierre.
7. **Concurrencia.** El bot sería un escritor más, en paralelo con las pantallas. Recepción no usa `LockService` y los ID se arman por minuto más un aleatorio (E1, A10). [HECHO]
8. **Dónde corre el bot.**
   - **En n8n:** ya existe el servidor y ya habla con Telegram (C1, C2).
   - **En Python en esta PC:** faltan las librerías (C3), y la PC tiene que estar encendida y con sus tareas corriendo. Las dos tareas programadas del cierre terminan con 0x800710E0 desde el 07/10; esto viene de la operación de esta sesión, no de un archivo del repositorio. [HECHO / INFERENCIA]

---

## 8. Riesgos y preguntas para el negocio

### Riesgos

1. **Una pestaña `WMS_*` nueva detiene el cierre** si no se declara antes en `extraer_wms.py`. Y `_expHoja` deja crear una desde el navegador. [HECHO]
2. **El JSON `Transporte_Datos` se rehace en cada guardado de Logística.** Una clave nueva (NCF, motivo, origen) se pierde. [HECHO] `Controller_Logistica.js:305-311`
3. **La hora de llegada no es confiable en la cabecera.** Comparte la col L con el contador de recuentos, y Logística la pisa. [HECHO]
4. **El historial es una bitácora.** El reporte de proveedores toma la última fila de cada REC. [HECHO] [INFERENCIA sobre el efecto de mezclar filas]
5. **No hay unicidad ni bloqueo en recepción.** Ya hay ID duplicados y pares proveedor+documento repetidos. [HECHO]
6. **Superficie pública.**
   - Funciones llamables que crean pestañas, cancelan tareas, mandan correo a cualquier dirección o devuelven el libro entero.
   - La implementación respondió sin sesión el 02/10.

   Se suma a E1, A15. [HECHO]
7. **El exportador copia cada ~10 min, a Drive, toda pestaña `WMS_*`**: placas, choferes y URL de fotos compartidas con cualquiera que tenga el enlace. [HECHO]
8. **El proveedor es texto libre dentro de `ReferenciaOrigen`.** El cierre y Logística lo parten por `" - "`.
   - [INFERENCIA] Un nombre de proveedor que contenga `" - "` se partiría mal.
   - [HECHO] Hoy no hay un ID de proveedor en la REC.
9. **El vencimiento de 120 h** cancela cualquier REC sin terminar (E1, A9). Afectaría también a las que cree el bot. [HECHO]
10. **Producción no tiene `VerMoneda` ni `VerIA`.** El permiso de montos e IA va solo por rol. [HECHO / INFERENCIA]
11. **El NCF no se captura hoy.** Solo 7 de 508 documentos tienen forma de NCF: 2 de serie B y 5 e-CF `E31`. [HECHO]
12. **La placa no es confiable como dato.** En 150 de 324 REC vivas el campo trae un texto en lugar de una placa. [HECHO]

### Preguntas para el negocio

1. **NCF:**
   - ¿Es obligatorio en el check-in?
   - ¿Se aceptan e-CF (`E31…`) y NCF de serie B por igual?
   - ¿Qué número se considera «la factura» cuando el proveedor da los dos?
2. **Factura repetida:** si se repite proveedor + NCF, ¿se bloquea el check-in o solo se avisa?
3. **Sin placa:** hoy casi la mitad de las REC no tienen placa real y el motivo va escrito en su lugar («no tiene», «no se visualiza»). ¿Qué motivos son válidos? ¿Lista cerrada o texto libre?
4. **Rechazo sin OC:**
   - ¿Debe quedar visible para Compras en el WMS? ¿Se cuenta en el cierre?
   - Hoy 20 REC vivas no tienen ninguna OC en sus líneas (extras o traslados). ¿Cuáles de esos casos se rechazarían?
5. **OC que no aparecen hoy:** ¿qué pasa con una OC de más de 30 días, con una OC de Optimar (102), o cuando la mercancía viene bajo otra OC? (E1, A1)
6. **Check-in y Logística:**
   - ¿El check-in reemplaza la parte de transporte de la pantalla de Logística o la complementa?
   - Si los dos registran placa u hora, ¿cuál vale?
7. **Productos de la factura:** ¿basta con marcar los productos, o hay que registrar la cantidad facturada por línea?
8. **Usuarios del bot:** ¿quién puede hacer check-in, en qué almacenes y con qué cuenta de Telegram? ¿Más de una persona por almacén?
9. **Fotos:** ¿la foto de la factura puede quedar con enlace público, como las de hoy?
10. **Dónde corre el bot:** ¿en el servidor de n8n de la empresa o en esta PC?
11. **Dominio:** ¿quién administra `optimarrd.com`? ¿Se puede pedir que permita una Web App con acceso «cualquier persona» o un cliente OAuth? Es la condición de C5, punto 2.

---

## Apéndice A · Funciones llamables desde el navegador (A4)

425 funciones de producción, todas las de primer nivel cuyo nombre no termina en `_`. Líneas del clon, idénticas a producción salvo `WMS_Setup.js` (en producción, 10 líneas antes).

**Columnas:**
- **Lee / Escribe:** pestañas sin el prefijo `WMS_`.
  - «vía `f`» = escribe a través de la función `f` del proyecto.
- **Otros efectos:**
  - SIC;
  - Drive; «Drive (libro nuevo)» = crea un libro temporal;
  - correo;
  - UrlFetch (llamada externa);
  - propiedades (lee Script Properties); «escribe propiedad»;
  - caché, lock, disparador.
- **Pantalla:** la vista que la llama. «Monitor (lista)» = por la lista blanca de `getReporteSeguro`.
- **A15:**
  - A15-1 = ejecuta SQL arbitrario;
  - A15-2 = recibe `config` o fragmentos;
  - A15-3 = concatena fechas sin sanear.

[HECHO] por lectura estática (`apendice_a4.py`). Una función que arma el nombre de la pestaña en tiempo de ejecución puede tocar más de lo que se ve aquí.

Cuando una función abre dos pestañas y escribe en una, «Escribe» muestra las dos. La columna exacta de las escrituras de recepción está en la sección 2.1 y en E1.

| Función | Línea | Lee | Escribe | Otros efectos | Pantalla | A15 |
|---|---|---|---|---|---|---|
| **Auth.js** | | | | | | |
| `verificarCredenciales` | 17 | Usuarios |  | caché |  |  |
| `_calcularVerMoneda` | 107 |  |  |  |  |  |
| `_calcularVerIA` | 125 |  |  |  |  |  |
| `_tokenPuedeVerMoneda` | 139 |  |  | caché |  |  |
| `_tokenPuedeVerIA` | 151 |  |  | caché |  |  |
| `_tokenAlmacenes` | 164 |  |  | caché |  |  |
| `getPermisosUsuario` | 180 | Usuarios |  |  |  |  |
| `getEmailsPorAlmacen` | 208 | Usuarios |  |  |  |  |
| `probarNuevoWebService` | 265 |  |  | UrlFetch, propiedades |  |  |
| **Config.js** | | | | | | |
| `getDbConfig` | 18 |  |  | propiedades |  |  |
| `ejecutarConsultaSQL` | 46 |  |  | SIC, UrlFetch, propiedades |  | A15-1 |
| `getWmsSheet` | 168 |  |  |  |  |  |
| `limpiarID` | 172 |  |  |  |  |  |
| `formatDateISO` | 176 |  |  |  |  |  |
| `safeFloat` | 181 |  |  |  |  |  |
| `TEST_Config_And_Connection` | 193 |  |  | SIC, UrlFetch, propiedades |  |  |
| **Controller_AuditoriaRecepciones.js** | | | | | | |
| `_recepEdificio` | 38 |  |  |  |  |  |
| `_recepDia` | 39 |  |  |  |  |  |
| `_recepSumarDias` | 40 |  |  |  |  |  |
| `_recepFecha` | 41 |  |  |  |  |  |
| `_recepNum` | 46 |  |  |  |  |  |
| `_recepJson` | 51 |  |  |  |  |  |
| `_recepDigitos` | 52 |  |  |  |  |  |
| `_recepRed` | 53 |  |  |  |  |  |
| `_recepDdMm` | 54 |  |  |  |  |  |
| `_recepUnicos` | 55 |  |  |  |  |  |
| `_recepMismaFactura` | 58 |  |  |  |  |  |
| `_recepLeerWMS` | 74 | Conteos_Detalle, Conteos_Header |  |  |  |  |
| `_recepSqlDonde` | 116 |  |  |  |  |  |
| `_recepSqlListaArt` | 123 |  |  |  |  |  |
| `_recepSqlCabeceras` | 128 |  |  |  |  |  |
| `_recepSqlLineas` | 151 |  |  |  |  |  |
| `_recepConciliar` | 191 |  |  |  |  |  |
| `_recepFilas` | 311 |  |  |  |  |  |
| `getReporteAuditoriaRecepciones` | 426 |  |  | SIC, UrlFetch, propiedades |  |  |
| `_recepDigestoIA` | 486 |  |  | caché |  |  |
| `_recepPromptIA` | 578 |  |  |  |  |  |
| **Controller_Automation.js** | | | | | | |
| `triggerReporteMatutino` | 37 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `triggerReporteVespertino` | 48 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `triggerReporteCalidadSemanal` | 59 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `triggerReporteSemanalConteos` | 69 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `triggerVerificarVencimientoConteos` | 87 |  | vía `verificarVencimientoConteos` | correo, escribe propiedad |  |  |
| `generarYEnviarSeguimientoPeriodo` | 123 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `triggerReporteSeguimientoSemanal` | 163 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `triggerReporteSeguimientoMensual` | 186 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `instalarTriggers` | 211 |  |  | disparador |  |  |
| `verificarVencimientoConteos` | 229 |  | Conteos_Header | correo, escribe propiedad |  |  |
| `generarHtmlAlertaVencimiento` | 308 |  |  |  |  |  |
| `triggerReporteCalidadMensual` | 395 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `ejecutarReporteCalidadMasivo` | 399 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `procesarEnvioReporte` | 415 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `getEmailsDeAlmacen` | 565 | Usuarios |  |  |  |  |
| `getEmailsAdminsOnly` | 588 | Usuarios |  |  |  |  |
| `generarHtmlStock` | 620 |  |  |  |  |  |
| `generarHtmlPacking` | 659 |  |  |  |  |  |
| `generarHtmlAjustes` | 695 |  |  |  |  |  |
| `generarHtmlAuditEntradas` | 735 |  |  |  |  |  |
| `generarHtmlCalidadABC` | 769 |  |  |  |  |  |
| `generarYEnviarReporteSemanalConteos` | 880 | Conteos_Detalle, Conteos_Header |  | SIC, UrlFetch, correo, propiedades |  |  |
| `calcularSemanaISO` | 1144 |  |  |  |  |  |
| `getRangoDeSemana` | 1157 |  |  |  |  |  |
| `formatNum` | 1184 |  |  |  |  |  |
| `formatMoney` | 1185 |  |  |  |  |  |
| **Controller_Cartera.js** | | | | | | |
| `_carteraExcluido` | 179 |  |  |  |  |  |
| `_carteraUnidad` | 199 |  |  |  |  |  |
| `getReporteCarteraReincidente` | 217 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `_carteraLeerERP` | 314 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_carteraAlmacenes` | 392 |  |  |  |  |  |
| `_carteraPerfilar` | 408 |  |  |  |  |  |
| `_carteraCadencia` | 509 |  |  |  |  |  |
| `_carteraMediana` | 528 |  |  |  |  |  |
| `_carteraParesAnulados` | 540 |  |  |  |  |  |
| `_carteraGemelos` | 564 |  |  |  |  |  |
| `_carteraUmbral` | 603 |  |  |  |  |  |
| `_carteraDecidir` | 619 |  |  |  |  |  |
| `_carteraPareto` | 643 |  |  |  |  |  |
| `_carteraBaseFraccion` | 671 |  |  |  |  |  |
| `_carteraConcluir` | 691 |  |  |  |  |  |
| `_carteraFilas` | 783 |  |  |  |  |  |
| `_carteraFiltrar` | 843 |  |  |  |  |  |
| `_carteraKpis` | 859 |  |  |  |  |  |
| `_carteraLimpiarMotivo` | 939 |  |  |  |  |  |
| `_carteraMotivosTop` | 956 |  |  |  |  |  |
| `_carteraDigestoIA` | 976 |  |  | caché |  |  |
| `_carteraPromptIA` | 1073 |  |  |  |  |  |
| `_carteraNormalizar` | 1207 |  |  |  |  |  |
| `_carteraCategoria` | 1213 |  |  |  |  |  |
| `_carteraEvolucion` | 1243 |  |  |  |  |  |
| `_carteraFecha` | 1379 |  |  |  |  |  |
| `_carteraISO` | 1386 |  |  |  |  |  |
| `_carteraRestarAnioISO` | 1392 |  |  |  |  |  |
| `_carteraRestarAnio` | 1398 |  |  |  |  |  |
| `_carteraDiaAntes` | 1402 |  |  |  |  |  |
| `_carteraMinFecha` | 1406 |  |  |  |  |  |
| **Controller_ConteosCierre.js** | | | | | | |
| `_ccRed` | 88 |  |  |  |  |  |
| `_ccDudoso` | 98 |  |  |  |  |  |
| `_ccNum` | 103 |  |  |  |  |  |
| `_ccTxt` | 108 |  |  |  |  |  |
| `_ccMomento` | 120 |  |  |  |  |  |
| `_ccEdificio` | 131 |  |  |  |  |  |
| `_ccDia` | 132 |  |  |  |  |  |
| `_ccSumar` | 133 |  |  |  |  |  |
| `_ccDdMm` | 134 |  |  |  |  |  |
| `_ccHabiles` | 141 |  |  |  |  |  |
| `_ccSqlAjustes` | 156 |  |  |  |  |  |
| `_ccSqlMasters` | 178 |  |  |  |  |  |
| `_ccLeerWMS` | 187 | Conteos_Detalle, Conteos_Header |  |  |  |  |
| `getReporteConteosCierre` | 233 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `crearCiclicoDesdeConteosCierre` | 645 |  | Conteos_Detalle; Conteos_Header | SIC, UrlFetch, correo, propiedades | Monitor |  |
| `verificarConteosCierre` | 717 | Conteos_Detalle, Conteos_Header, todas las pestañas del libro |  | SIC, UrlFetch, propiedades |  |  |
| **Controller_Dashboard.js** | | | | | | |
| `getDashboardKPIs` | 21 |  |  | caché |  |  |
| `triggerRefreshDashboardCache` | 34 |  |  | caché |  |  |
| `_computeAndCacheDashboard` | 50 | Conteos_Detalle, Conteos_Header |  | caché |  |  |
| `getSeguimientoConteos` | 198 | Conteos_Detalle, Conteos_Header |  |  |  |  |
| `obtenerMisConteos` | 300 | Conteos_Detalle, Conteos_Header |  |  | Tareas |  |
| `getDashboardBI` | 420 | Dashboard_Cache | vía `actualizarCacheDashboard` | SIC, UrlFetch, caché, propiedades | Dashboard |  |
| `_stripDashMoney` | 459 |  |  |  |  |  |
| `actualizarCacheDashboard` | 483 |  | Dashboard_Cache | SIC, UrlFetch, caché, propiedades |  |  |
| `triggerRefreshDashboardBI` | 523 |  | vía `actualizarCacheDashboard` | SIC, UrlFetch, caché, propiedades |  |  |
| `_biInventario` | 535 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_biVentas` | 696 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_biMerma` | 746 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_biTransito` | 785 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_biOps` | 822 |  |  | caché |  |  |
| `_biAuditoria` | 836 | Conteos_Header |  | SIC, UrlFetch, propiedades |  | A15-2 |
| **Controller_Expediente.js** | | | | | | |
| `_expCita` | 203 |  |  |  |  |  |
| `_expTodas` | 210 |  |  |  |  |  |
| `_expExtraer` | 221 |  |  |  |  |  |
| `_expTieneOrigen` | 256 |  |  |  |  |  |
| `_expAlmacenes` | 263 |  |  |  |  |  |
| `_expSqlLista` | 276 |  |  |  |  |  |
| `_expFicha` | 281 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_expMaster` | 308 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_expLeerERP` | 329 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_expNormalizar` | 366 |  |  |  |  |  |
| `_expDias` | 386 |  |  |  |  |  |
| `_expSumarDias` | 389 |  |  |  |  |  |
| `_expUnicos` | 393 |  |  |  |  |  |
| `_expPorDocumento` | 396 |  |  |  |  |  |
| `_expParesDesbalanceados` | 409 |  |  |  |  |  |
| `_expParesQueSeAnulan` | 433 |  |  |  |  |  |
| `_expReversoPendiente` | 464 |  |  |  |  |  |
| `_expSinOrigen` | 484 |  |  |  |  |  |
| `_expEvidencia` | 490 |  |  |  |  |  |
| `_expNum` | 510 |  |  |  |  |  |
| `_expCant` | 517 |  |  |  |  |  |
| `_expRd` | 522 |  |  |  |  |  |
| `_expDdMm` | 526 |  |  |  |  |  |
| `_expDdMmAaaa` | 527 |  |  |  |  |  |
| `_expFuerza` | 530 |  |  |  |  |  |
| `_expCoherente` | 536 |  |  |  |  |  |
| `_expNivel` | 540 |  |  |  |  |  |
| `_expSenales` | 547 |  |  |  |  |  |
| `_expHipotesis` | 589 |  |  |  |  |  |
| `_expCombinar` | 674 |  |  |  |  |  |
| `_expExpediente` | 702 |  |  |  |  |  |
| `_expDocsCitados` | 711 |  |  |  |  |  |
| `_expSoporteSistema` | 723 |  |  |  |  |  |
| `_expTemporalidad` | 725 |  |  |  |  |  |
| `_expUnicidad` | 755 |  |  |  |  |  |
| `_expExclusividad` | 772 |  |  |  |  |  |
| `_expReproducibilidad` | 787 |  |  |  |  |  |
| `_expCoherenciaInterna` | 813 |  |  |  |  |  |
| `_expVerificar` | 833 |  |  |  |  |  |
| `_expFraseCausa` | 855 |  |  |  |  |  |
| `_expAfirmada` | 864 |  |  |  |  |  |
| `_expRevisar` | 871 |  |  |  |  |  |
| `_expNarrativa` | 887 |  |  |  |  |  |
| `_expMomento` | 939 |  |  |  |  |  |
| `_expCabecerasWMS` | 952 |  |  |  |  |  |
| `_expLineaWMS` | 972 |  |  |  |  |  |
| `_expConteosWMS` | 992 | Conteos_Detalle, Conteos_Header |  |  |  |  |
| `_expLineasConteo` | 1029 | Conteos_Detalle, Conteos_Header |  |  |  |  |
| `_expUnidades` | 1057 |  |  |  |  |  |
| `_expLeerOtras` | 1072 |  |  |  |  |  |
| `_expMismoCodigo` | 1081 |  |  |  |  |  |
| `_expFichasLote` | 1087 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_expCrucesConteo` | 1115 |  |  |  |  |  |
| `_expSqlFracciones` | 1161 |  |  |  |  |  |
| `_expFracciones` | 1179 |  |  |  |  |  |
| `_expFraccionImposible` | 1190 |  |  |  |  |  |
| `_expSqlUltimos` | 1196 |  |  |  |  |  |
| `_expUltimos` | 1214 |  |  |  |  |  |
| `_expRed` | 1239 |  |  |  |  |  |
| `_expFamiliaYGrupo` | 1252 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_expConciliarInter` | 1299 |  |  |  |  |  |
| `_expSqlTraslados` | 1460 |  |  |  |  |  |
| `_expClaseInter` | 1492 |  |  |  |  |  |
| `_expTraslados` | 1501 |  |  |  |  |  |
| `_expSqlRuta` | 1637 |  |  |  |  |  |
| `_expRuta` | 1663 |  |  |  |  |  |
| `_expConteoRecepcion` | 1715 |  |  |  |  |  |
| `_expRecepciones` | 1734 |  |  | SIC, UrlFetch, propiedades |  |  |
| `_expSqlDevoluciones` | 1780 |  |  |  |  |  |
| `_expDevoluciones` | 1813 |  |  |  |  |  |
| `_expSqlPacking` | 1835 |  |  |  |  |  |
| `_expSqlGemelos` | 1870 |  |  |  |  |  |
| `_expMarcarDuplicados` | 1888 |  |  |  |  |  |
| `_expSqlHistoria` | 1910 |  |  |  |  |  |
| `_expHistoria` | 1942 |  |  |  |  |  |
| `_expPacking` | 1960 |  |  |  |  |  |
| `_expSqlVentas` | 2001 |  |  |  |  |  |
| `_expVentas` | 2020 |  |  |  |  |  |
| `_expSinAcentos` | 2067 |  |  |  |  |  |
| `_expDistancia` | 2070 |  |  |  |  |  |
| `_expParecida` | 2085 |  |  |  |  |  |
| `_expAproximadas` | 2094 |  |  |  |  |  |
| `_expAuditable` | 2142 |  |  |  |  |  |
| `_expFiabilidad` | 2157 |  |  |  |  |  |
| `_expAuditabilidad` | 2170 |  |  |  |  |  |
| `_expTope` | 2212 |  |  |  |  |  |
| `_expListaDocs` | 2217 |  |  |  |  |  |
| `_expHipotesisCerco` | 2222 |  |  |  |  |  |
| `_expHoja` | 2410 |  | la pestaña que indique el llamador (la crea si falta) |  |  |  |
| `_expLeerCruces` | 2416 | Cruces_Frecuentes |  |  |  |  |
| `_expHipotesisCruce` | 2429 |  |  |  |  |  |
| `_expSqlAjustesSocios` | 2462 |  |  |  |  |  |
| `_expCruceAjustes` | 2501 |  |  |  |  |  |
| `_expMejorCruce` | 2556 |  |  |  |  |  |
| `_expCandidatosCruce` | 2566 |  |  |  |  |  |
| `_expDocsHipotesis` | 2631 |  |  |  |  |  |
| `_expCierre` | 2637 |  |  |  |  |  |
| `_expUsuarioToken` | 2650 |  |  | caché |  |  |
| `_expAhora` | 2657 |  |  |  |  |  |
| `_expNuevoId` | 2658 |  |  |  |  |  |
| `_expLeerAcciones` | 2660 | Expediente_Acciones |  |  |  |  |
| `expedienteRegistrarAccion` | 2670 |  | Expediente_Acciones; vía `_expHoja` | caché, lock | Monitor |  |
| `expedienteActualizarAccion` | 2688 |  | Expediente_Acciones | caché | Monitor |  |
| `expedienteGuardarCruce` | 2704 |  | Cruces_Frecuentes; vía `_expHoja` | caché, lock | Monitor |  |
| `expedienteQuitarCruce` | 2717 |  | Cruces_Frecuentes | caché | Monitor |  |
| `_expFechaISO` | 2731 |  |  |  |  |  |
| `getReporteExpediente` | 2744 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `_expDigestoIA` | 3114 |  |  | caché |  |  |
| `_expPromptIA` | 3219 |  |  |  |  |  |
| **Controller_Exportador.js** | | | | | | |
| `_expoTexto` | 53 |  |  |  |  |  |
| `_expoEntra` | 68 |  |  |  |  |  |
| `_expoHojas` | 77 | todas las pestañas del libro |  |  |  |  |
| `_expoLeerHoja` | 82 |  |  |  |  |  |
| `_expoLeerTodo` | 125 |  |  |  |  |  |
| `exportarInstantanea` | 143 |  |  |  |  |  |
| `exportarHoja` | 167 |  |  |  |  |  |
| `exportarInstantaneaADrive` | 184 |  |  | Drive, propiedades |  |  |
| `instalarDisparadorExportacion` | 214 |  |  | disparador |  |  |
| `quitarDisparadorExportacion` | 222 |  |  | disparador |  |  |
| `verificarExportador` | 233 |  |  | Drive, propiedades |  |  |
| **Controller_IA.js** | | | | | | |
| `_iaProps` | 47 |  |  |  |  |  |
| `_iaApiKey` | 48 |  |  | propiedades |  |  |
| `_iaConfigurada` | 49 |  |  | propiedades |  |  |
| `_iaModelo` | 50 |  |  | propiedades |  |  |
| `_iaActiva` | 51 |  |  | propiedades |  |  |
| `_iaPensamiento` | 52 |  |  | propiedades |  |  |
| `iaConfigurarKey_DESDE_EDITOR` | 60 |  |  | escribe propiedad |  |  |
| `_iaBandaMonto` | 75 |  |  |  |  |  |
| `_iaEsMoneyKey` | 96 |  |  |  |  |  |
| `_iaEsIdKey` | 97 |  |  |  |  |  |
| `_iaEsUserKey` | 98 |  |  |  |  |  |
| `_iaVerificarPayload` | 107 |  |  |  |  |  |
| `_iaDigestoReporte` | 133 |  |  | caché |  |  |
| `_iaReVincular` | 199 |  |  |  |  |  |
| `_iaExtraerTexto` | 216 |  |  |  |  |  |
| `_iaLlamar` | 227 |  |  | UrlFetch, propiedades |  |  |
| `iaEstadoWMS` | 275 |  |  | caché, propiedades |  |  |
| `iaSugerenciasReporte` | 296 |  |  | UrlFetch, caché, propiedades | Monitor |  |
| **Controller_IA_Privacidad.js** | | | | | | |
| `_iaClaveNormal` | 70 |  |  |  |  |  |
| `_iaClasificarTexto` | 78 |  |  |  |  |  |
| `_iaMascara` | 102 |  |  | caché |  |  |
| `_iaNombresConocidos` | 353 | Usuarios |  | caché |  |  |
| `_iaVerificarValores` | 397 |  |  |  |  |  |
| `_iaDigestoPropio` | 437 |  |  | caché |  |  |
| **Controller_Inventario.js** | | | | | | |
| `cleanID` | 16 |  |  |  |  |  |
| `crearTareaCiclico` | 26 |  | Conteos_Detalle; Conteos_Header | SIC, UrlFetch, correo, propiedades | Ciclico |  |
| `crearInventarioPorClase` | 71 |  | Conteos_Detalle; Conteos_Header | SIC, UrlFetch, caché, correo, propiedades | Ciclico |  |
| `crearInventarioGeneral` | 124 |  | Conteos_Detalle; Conteos_Header | SIC, UrlFetch, caché, correo, propiedades | Ciclico |  |
| `crearTareaConteo` | 189 |  | Conteos_Detalle; Conteos_Header | SIC, UrlFetch, correo, propiedades |  |  |
| `obtenerDetalleConteo` | 243 | Conteos_Detalle |  | SIC, UrlFetch, propiedades | Ejecucion |  |
| `getDependientesDeMasters` | 297 |  |  | SIC, UrlFetch, propiedades |  |  |
| `getDatosArticulosBatch` | 334 |  |  | SIC, UrlFetch, propiedades |  |  |
| `capturarSnapshotSiNoExiste` | 377 |  | Conteos_Detalle; Conteos_Header | SIC, UrlFetch, propiedades |  |  |
| `registrarImpresionConteo` | 428 |  | vía `capturarSnapshotSiNoExiste` | SIC, UrlFetch, correo, propiedades | Ejecucion |  |
| `getStocksBatch` | 452 |  |  | SIC, UrlFetch, propiedades |  |  |
| `guardarAvanceConteo` | 518 |  | Conteos_Detalle; Conteos_Header |  | Ejecucion |  |
| `agregarProductoExtraConteo` | 548 |  | Conteos_Detalle; Conteos_Header |  | Modal_ExtraEjecucion |  |
| `calcularDiferencias` | 576 |  | Conteos_Detalle; Conteos_Header |  | Ejecucion |  |
| `guardarYFinalizar` | 628 |  | Conteos_Header; vía `calcularDiferencias`, `guardarAvanceConteo` | correo | Ejecucion |  |
| `cerrarConRecuento` | 667 |  | Conteos_Header; vía `calcularDiferencias`, `crearTareaConteo` | SIC, UrlFetch, correo, propiedades | Ejecucion (Global_JS) |  |
| `cerrarConAjuste` | 714 |  | Conteos_Header; vía `calcularDiferencias` | correo | Ejecucion (Global_JS) |  |
| `guardarReferenciaSIC` | 735 |  | Conteos_Header |  | Ejecucion |  |
| `cancelarConteo` | 755 |  | Conteos_Header |  | Ejecucion |  |
| `crearTareaRecuentoInterno` | 780 |  | vía `crearTareaConteo` | SIC, UrlFetch, correo, propiedades |  |  |
| `crearTareaInventarioGeneral` | 785 |  | vía `crearTareaConteo` | SIC, UrlFetch, correo, propiedades |  |  |
| `getEstadoLogistico` | 819 | Conteos_Header |  |  | Ejecucion |  |
| `TEST_Controller_Inventario` | 836 |  |  | SIC, UrlFetch, propiedades |  |  |
| **Controller_Logistica.js** | | | | | | |
| `getNombreUsuario` | 13 | Usuarios |  |  |  |  |
| `validarPermisoLogistica` | 36 | Usuarios |  |  |  |  |
| `getRecepcionesPendientesLogistica` | 84 | Conteos_Header, Usuarios |  |  | Logistica |  |
| `obtenerDetalleCierreLogistico` | 171 | Conteos_Header |  |  | Logistica |  |
| `obtenerDetalleConteoRaw` | 247 | Conteos_Detalle |  |  |  |  |
| `guardarLogisticaAlmacen` | 274 |  | Conteos_Detalle; Conteos_Header; Logistica_Historial | Drive, correo, propiedades | Logistica |  |
| `cerrarConciliacionCompras` | 397 |  | Conteos_Header | Drive, correo, propiedades | Logistica |  |
| `procesarArchivosLogistica` | 446 |  |  | Drive, propiedades |  |  |
| **Controller_Maestros.js** | | | | | | |
| `getCatalogoProductos` | 131 |  |  | SIC, UrlFetch, caché, propiedades |  |  |
| `invalidarCacheCatalogo` | 200 |  |  | caché |  |  |
| `buscarProductosAvanzadoEx` | 293 |  |  | SIC, UrlFetch, caché, propiedades | Ciclico |  |
| `buscarProductosAvanzado` | 348 |  |  | SIC, UrlFetch, caché, propiedades | Modal_ExtraEjecucion |  |
| `getFiltrosDisponibles` | 356 |  |  | SIC, UrlFetch, caché, propiedades | Global |  |
| `getEstadoCatalogo` | 382 |  |  | SIC, UrlFetch, caché, propiedades |  |  |
| `getProveedoresCache` | 410 | Maestro_Proveedores |  | SIC, UrlFetch, propiedades | Global |  |
| `sincronizarMaestrosDesdeSQL` | 443 |  | Maestro_Productos; Maestro_Proveedores | SIC, UrlFetch, caché, propiedades |  |  |
| `TEST_Controller_Maestros` | 504 |  |  | SIC, UrlFetch, caché, propiedades |  |  |
| **Controller_Monitor.js** | | | | | | |
| `getTrazabilidadJerarquica` | 22 | Conteos_Detalle, Conteos_Header |  |  | Monitor |  |
| `getDashboardCalidad` | 114 | Conteos_Detalle, Conteos_Header |  | SIC, UrlFetch, propiedades | Monitor |  |
| `getReporteKardex` | 339 |  |  | SIC, UrlFetch, propiedades | Monitor | A15-3 |
| `buscarProductosSQL` | 586 |  |  | SIC, UrlFetch, propiedades | Monitor |  |
| `enviarKardexPDF` | 609 |  |  | correo | Monitor |  |
| `formatDateISO` | 633 |  |  |  |  |  |
| `getWeekNumber` | 638 |  |  |  |  |  |
| `getNombreUsuarioLocal` | 645 | Usuarios |  |  |  |  |
| `TEST_Controller_Monitor` | 660 |  |  | SIC, UrlFetch, propiedades |  |  |
| **Controller_Notificaciones.js** | | | | | | |
| `notificarCreacionTarea` | 10 |  |  | correo |  |  |
| `notificarCierreConteo` | 58 |  | vía `calcularDiferencias` | correo |  |  |
| `enviarHojaConteoManual` | 78 |  | vía `calcularDiferencias` | correo | Ejecucion |  |
| `construirHiloReportes` | 94 |  | vía `calcularDiferencias` |  |  |  |
| `getHeaderInfoRapido` | 127 | Conteos_Header |  |  | Ejecucion |  |
| `generarHtmlCorreoReporte` | 150 |  |  |  |  |  |
| `formatNum` | 311 |  |  |  |  |  |
| `formatMoney` | 312 |  |  |  |  |  |
| `generarHtmlReporteTransito` | 318 |  |  |  |  |  |
| `notificarRecepcionFisica` | 450 |  |  | correo |  |  |
| `notificarCierreFinalRecepcion` | 568 |  |  | correo |  |  |
| **Controller_Recepcion.js** | | | | | | |
| `getOrdenesPendientes` | 19 |  |  | SIC, UrlFetch, propiedades | Recepcion |  |
| `getTrasladosEntrantes` | 41 |  |  | SIC, UrlFetch, propiedades |  |  |
| `getOrdenesCompraSQL` | 97 |  |  | SIC, UrlFetch, propiedades |  |  |
| `getSucursalesVirtuales` | 153 |  |  |  | Recepcion |  |
| `getProductosProveedor` | 175 |  |  | SIC, UrlFetch, caché, propiedades | Recepcion |  |
| `crearTareaRecepcion` | 194 |  | vía `crearTareaConteo` | SIC, UrlFetch, correo, propiedades | Recepcion |  |
| `enviarReporteTransito` | 203 |  |  | SIC, UrlFetch, correo, propiedades | Recepcion |  |
| `getReporteTransitoGlobal` | 231 |  |  | SIC, UrlFetch, propiedades |  |  |
| `ejecutarReporteSemanalAutomatico` | 290 |  |  | SIC, UrlFetch, correo, propiedades |  |  |
| `TEST_Controller_Recepcion` | 314 |  |  | SIC, UrlFetch, propiedades |  |  |
| **Controller_Reportes.js** | | | | | | |
| `getReporteStock` | 33 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `getReporteRotacion` | 185 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `getReportePackingList` | 585 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteHuesos` | 698 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `getReporteAuditoriaERP` | 834 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `getReporteAjustes` | 843 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteERI` | 944 | Conteos_Detalle, Conteos_Header |  |  | Monitor (lista) |  |
| `getReporteMermaClase` | 1030 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteTransito` | 1131 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteObsoletos` | 1237 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `getReporteKardexDiario` | 1352 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteKardexSemanal` | 1478 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteCierresVsERP` | 1588 | Conteos_Detalle, Conteos_Header |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteReconciliacionConteoERP` | 1767 | Conteos_Detalle, Conteos_Header |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `_reconMasterInfo` | 1908 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `getReporteExposicionClase` | 1941 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| `getReporteRecepcionProveedor` | 2020 | Logistica_Historial |  |  | Monitor (lista) |  |
| `getReporteAverias` | 2111 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReportePrestamos` | 2173 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteAuditMovimientos` | 2254 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteDevolucionesRetro` | 2338 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteNotasRetro` | 2428 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteSeguro` | 2532 |  |  | caché | Monitor |  |
| `_stripMoney` | 2546 |  |  |  |  |  |
| `getReporteFugaABC` | 2575 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteAuditoriaFacturacion` | 2778 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteKardexDetalle` | 2923 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `getReporteSeguimientoConteos` | 3056 | Conteos_Detalle, Conteos_Header |  | SIC, UrlFetch, propiedades | Monitor (lista) | A15-3 |
| `_seguimientoNoContados` | 3469 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_seguimientoNoContadosGeneral` | 3529 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_seguimientoSaldoBatch` | 3585 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_seguimientoExistenciaBatch` | 3627 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_seguimientoJerarquiaBatch` | 3663 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_seguimientoAjustesERP` | 3700 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `exportarExcelSeguimientoInventario` | 3784 |  |  | Drive, Drive (libro nuevo), UrlFetch | Monitor |  |
| `exportarExcelSeguimientoDetalle` | 3837 |  |  | Drive, Drive (libro nuevo), UrlFetch | Monitor |  |
| `exportarTablaExcel` | 3926 |  |  | Drive, Drive (libro nuevo), UrlFetch | Monitor |  |
| `exportarExcelDevolucionesRetro` | 4005 |  |  | Drive, Drive (libro nuevo), UrlFetch | Monitor |  |
| `exportarExcelMovRetro` | 4089 |  |  | Drive, Drive (libro nuevo), UrlFetch | Monitor |  |
| `exportarExcelNotasRetro` | 4172 |  |  | Drive, Drive (libro nuevo), UrlFetch | Monitor |  |
| `enviarReportePDF` | 4251 |  |  | correo | Monitor |  |
| `enviarSeguimientoPDF` | 4295 |  |  | correo | Monitor |  |
| `TEST_Controller_Reportes` | 4558 |  |  | SIC, UrlFetch, propiedades |  |  |
| **Controller_Saldos.js** | | | | | | |
| `_saldosLista` | 68 |  |  |  |  |  |
| `_saldosEdificioDe` | 69 |  |  |  |  |  |
| `_saldosRed` | 70 |  |  |  |  |  |
| `_saldosDias` | 71 |  |  |  |  |  |
| `_saldosIso` | 72 |  |  |  |  |  |
| `_saldosSqlArticulo` | 78 |  |  |  |  |  |
| `_saldosSqlDocs` | 112 |  |  |  |  |  |
| `_saldosSqlListadoTotales` | 129 |  |  |  |  |  |
| `_saldosSqlListadoEpisodios` | 148 |  |  |  |  |  |
| `_saldosSerie` | 177 |  |  |  |  |  |
| `_saldosJuzgar` | 196 |  |  |  |  |  |
| `_saldosFotosWMS` | 204 | Conteos_Detalle, Conteos_Header |  |  |  |  |
| `_saldosAuditarArticulo` | 236 |  |  | SIC, UrlFetch, propiedades |  |  |
| `getReporteSaldos` | 368 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| **Controller_Sobreventa.js** | | | | | | |
| `_sobreventaGrupo` | 94 |  |  |  |  |  |
| `_sobreventaEnriquecer` | 102 |  |  | SIC, UrlFetch, propiedades |  |  |
| `_sobreventaReconstruir` | 158 |  |  | SIC, UrlFetch, propiedades |  | A15-2 |
| `_sobreventaRed` | 215 |  |  |  |  |  |
| `_sobreventaSinDato` | 217 |  |  |  |  |  |
| `_sobreventaAlmacenes` | 224 |  |  |  |  |  |
| `_sobreventaFecha` | 231 |  |  |  |  |  |
| `_sobreventaCabecera` | 245 |  |  |  |  |  |
| `_sobreventaSQLArticulos` | 266 |  |  |  |  |  |
| `_sobreventaSQLExistencia` | 277 |  |  |  |  |  |
| `_sobreventaSQLMovimientos` | 300 |  |  |  |  |  |
| **Controller_Traslados.js** | | | | | | |
| `_trasRed` | 47 |  |  |  |  |  |
| `_trasDia` | 48 |  |  |  |  |  |
| `_trasDias` | 49 |  |  |  |  |  |
| `_trasSumar` | 50 |  |  |  |  |  |
| `_trasDdMm` | 51 |  |  |  |  |  |
| `_trasSql` | 58 |  |  |  |  |  |
| `_trasInternos` | 97 |  |  |  |  |  |
| `_trasEntreEmpresas` | 137 |  |  |  |  |  |
| `getReporteTraslados` | 225 |  |  | SIC, UrlFetch, propiedades | Monitor (lista) |  |
| **Main.js** | | | | | | |
| `doGet` | 7 |  |  |  |  |  |
| `include` | 20 |  |  |  |  |  |
| **Setup_Conexion.js** | | | | | | |
| `configurarConexionSIC` | 47 |  |  | UrlFetch, escribe propiedad, propiedades |  |  |
| `verificarConexionSIC` | 81 |  |  | UrlFetch, propiedades |  |  |
| **WMS_Setup.js** | | | | | | |
| `onOpen` | 17 |  |  |  |  |  |
| `wrapperSincronizacionSQL` | 46 |  | vía `crearEstructuraBaseDatos`, `sincronizarMaestrosDesdeSQL` | SIC, UrlFetch, caché, propiedades |  |  |
| `ejecutarSetupDesdeMenu` | 71 |  | vía `crearEstructuraBaseDatos` |  |  |  |
| `mostrarVersionWms` | 76 |  |  |  |  |  |
| `crearEstructuraBaseDatos` | 84 |  | las 7 del esquema (crea las que falten y agrega al final las columnas que falten) |  |  |  |
