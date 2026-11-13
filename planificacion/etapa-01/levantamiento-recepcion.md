# Etapa 1 · Levantamiento del módulo de recepción

Fecha del levantamiento: 12/10/2026. Solo lectura: no se modificó ningún archivo existente, no se ejecutó `clasp` y no se consultó el SIC para esta Parte A. Las consultas al SIC de la Parte B están en `consultas.sql` y se ejecutan solo con visto bueno.

Marcas: **[HECHO]** se ve en el código o en los datos citados · **[INFERENCIA]** se deduce, no se ve directo · **[NO DETERMINADO]** no se puede saber con lo disponible (se dice por qué).

Citas de código: `WMS - CLON/<archivo>:<línea>` (repositorio del cierre). Para todos los archivos del módulo de recepción, esa copia es **idéntica byte a byte** a la del WMS de producción bajada el 09/10/2026 (ver «Rutas y vigencia»).

---

## Resumen ejecutivo

1. **La ventana de 30 días filtra por la fecha de la línea de la OC (`TsupOrdenesComprasDetalle.FechaInicio`), no por la fecha de la cabecera**, y no filtra el estado de la OC (abierta, cerrada o anulada). La pantalla dice «últimos 90 días». Qué campos cambia el «re-guardado» de Compras se determina con las consultas Q2 y Q3, que esperan visto bueno. [HECHO] `Controller_Recepcion.js:119`, `JS_Recepcion.html:129`
2. **Lo pendiente de una OC solo baja con entradas del SIC ligadas por `OrdenID`.** Una recepción del WMS no lo descuenta, así que la misma OC puede cargarse en varias tareas REC: 69 OC aparecen en más de una REC no cancelada. Una entrada registrada bajo otra OC deja la original pendiente para siempre. [HECHO] `Controller_Recepcion.js:111-123`; instantánea del WMS 12/10
3. **En una REC, el «teórico» del conteo es el stock del SIC al imprimir (101+102 juntos para el 101), no la cantidad de la OC.** La diferencia del conteo mezcla stock y llegada. Lo recibido lo anota Logística aparte (columna Q) y solo se compara con la OC en el correo y en la regla R04 del cierre. [HECHO] `Controller_Inventario.js:601-604`, `:476,498`
4. **El tope de 3 recuentos se guarda en la columna L (`HoraLlegada`), que también escribe Logística.** De 383 tareas con «Reenvío n/3», 218 tienen `HoraLlegada = 1` y 64 la tienen vacía porque Logística la pisó. El contador además arranca en 0 en cada recuento hijo, así que el tope no se cumple. El bloqueo por impacto de 5,000 está solo en el navegador. [HECHO] `Controller_Inventario.js:677,694`, `Controller_Logistica.js:302`, `Global_JS.html:294`
5. **Seguridad.**
   - **`ejecutarConsultaSQL(sql, wsUrlOverride)` es pública** (`Config.js:46`): desde el navegador se puede mandar cualquier SQL al SIC, y desviar la petición, con el identificador de conexión, a otra URL.
   - La web app es `ANYONE_ANONYMOUS`.
   - Otras 38 funciones públicas concatenan sin sanear fechas o nombres de base que llegan del cliente (A15).
   - Las escrituras confían en el `uid` del navegador.
   - Las contraseñas están en texto plano.
   - No hay `LockService`.

   [HECHO] por lectura, sin pruebas. `appsscript.json` de producción, `Auth.js:38-46`, `Controller_Inventario.js:756`

Además, el «ID Entrada SIC» que teclea Compras no se valida contra el SIC en el WMS; lo valida después el cierre (R04). Y los disparadores instalados no se pueden listar sin la API de Apps Script, que está fuera de las reglas. [HECHO] / [NO DETERMINADO]

---

## Rutas y vigencia de las copias

| Qué | Ruta | Vigencia |
|---|---|---|
| WMS de producción, copia local «oficial» | `C:\Users\Owner\Desktop\WMS` | `.clasp.json` apunta al proyecto de producción (`11tJfL…`). **40 archivos con fecha 09/09/2026; no es git.** Le faltan 9 archivos que producción ya tiene (Expediente, Cartera, ConteosCierre, Exportador, Traslados, Sobreventa, Saldos, AuditoriaRecepciones, IA_Privacidad) y otros 7 difieren. **Está desactualizada.** [HECHO] |
| WMS de producción, copia más reciente | Bajada con `clasp pull` el **09/10/2026 12:46** (antes de este levantamiento) a la carpeta temporal de la sesión | 49 archivos, idéntica al clon salvo `WMS_Setup.js` y `appsscript.json`. Corresponde a la **versión 126** publicada ese día. Si alguien cambió producción después del 09/10: [NO DETERMINADO] sin `clasp pull`. |
| WMS de pruebas (clon) | `C:\Users\Owner\Desktop\App investigacion Productos\WMS - CLON\` | `.clasp.json` apunta al proyecto del clon (`1OnpvQ…`). Versionado **dentro** del repositorio del cierre (git limpio). |
| Repositorio del cierre | `C:\Users\Owner\Desktop\App investigacion Productos\` (git, rama `master`, último commit `766157d` del 09/10) | `cierre_semanal/`, `WMS - CLON/`, `planificacion/` (nuevo). |

**El módulo de recepción es el mismo en las tres copias.** `Controller_Recepcion`, `JS_Recepcion`, `View_Recepcion`, `Modal_PreRecepcion`, `Controller_Inventario`, `JS_Ejecucion`, `View_Ejecucion`, `Modal_Diferencias`, `Controller_Logistica`, `JS_Logistica`, `View_Logistica`, `JS_Tareas`, `Global_JS`, `Controller_Notificaciones`, `Auth` y `Main` son idénticos entre producción (09/10), el clon y `Desktop\WMS` (09/09). [HECHO] comparación byte a byte con `cmp`.

---

## Mapa de componentes

| Componente | Archivo | Funciones o elementos | Hojas que toca |
|---|---|---|---|
| Entrada web | `Main.js:7-18` | `doGet` (HtmlService, `Index`, viewport móvil) | — |
| Sesión | `Auth.js`, `Global_JS.html:29-98` | `verificarCredenciales`, token en `CacheService` (6 h), `getPermisosUsuario`, `getEmailsPorAlmacen` | `WMS_Usuarios` (lee) |
| Búsqueda de OC y traslados | `Controller_Recepcion.js` | `getOrdenesPendientes` → `getOrdenesCompraSQL` (OC) o `getTrasladosEntrantes` (despachos); `getProductosProveedor`; `getSucursalesVirtuales` | — (SIC por SOAP) |
| Pantalla de recepción | `View_Recepcion.html`, `JS_Recepcion.html`, `Modal_PreRecepcion.html` | `cargarOrdenes`, `abrirModalPreRecepcion`, `borrarItemPre`, `agregarExtra`, `crearTareaRecepcion` | — |
| Creación de tareas | `Controller_Recepcion.js:194-198` → `Controller_Inventario.js:189-235` | `crearTareaRecepcion` → `crearTareaConteo('Recepcion', …)` | `WMS_Conteos_Header`, `WMS_Conteos_Detalle` (escribe) |
| Ejecución del conteo | `View_Ejecucion.html`, `JS_Ejecucion.html`, `JS_Tareas.html` | `imprimirHojaConteo` → `registrarImpresionConteo` → `capturarSnapshotSiNoExiste`; `calcTotal` → `guardarAvanceConteo`; `finalizarTarea` → `guardarYFinalizar` | Header y Detalle |
| Diferencias y recuento | `Modal_Diferencias.html`, `Global_JS.html:167-374`, `Controller_Inventario.js:576-783` | `calcularDiferencias`, `cerrarConRecuento` → `crearTareaRecuentoInterno`, `cerrarConAjuste`, `guardarReferenciaSIC`, `cancelarConteo` | Header y Detalle |
| Logística y Compras | `View_Logistica.html`, `JS_Logistica.html`, `Controller_Logistica.js` | `getRecepcionesPendientesLogistica`, `obtenerDetalleCierreLogistico`, `guardarLogisticaAlmacen` (almacén), `cerrarConciliacionCompras` (Compras), `procesarArchivosLogistica` (Drive) | Header, Detalle, `WMS_Logistica_Historial` |
| Correos | `Controller_Notificaciones.js` | `notificarCreacionTarea:10`, `notificarCierreConteo:58`, `notificarRecepcionFisica:450`, `notificarCierreFinalRecepcion:568`, `enviarReporteTransito` (en `Controller_Recepcion.js:203`) | `WMS_Usuarios` (lee los correos) |
| Vencimientos | `Controller_Automation.js:229-299` | `verificarVencimientoConteos` (72 h aviso, 120 h cancelación) | Header (escribe estado) |
| Exportación al cierre | `Controller_Exportador.js` | `exportarInstantaneaADrive`, `instalarDisparadorExportacion` | Lee todas las `WMS_*` |
| Auditoría en el WMS | `Controller_AuditoriaRecepciones.js` | Reporte «Auditoría Entradas ERP» (misma lógica que R04, paridad con `pareo.py`) | Lee Header y Detalle |
| Cierre (Python) | `cierre_semanal/cargar.py:1110-1294`, `reglas.py:586,766-872`, `pareo.py:386-751`, `operativo.py:323-341` | `cargar_recepciones`, `cargar_recepciones_wms`, `r04`, `conciliar_recepciones`, `filas_recepcion` | `mod.fct_recepcion_erp`, `mod.fct_recepcion_wms`, `mod.der_recepcion_conc`, `aud.hallazgo` |

---

## Modelo de datos de recepción

Esquema declarado en `WMS - CLON/WMS_Setup.js:124-170` [HECHO]; uso real según el código citado.

### `WMS_Conteos_Header` (una fila por tarea; 17 columnas A–Q)

| Col | Campo | Qué guarda en una REC | Quién lo escribe |
|---|---|---|---|
| A | ConteoID | `REC-aaaammdd-HHmm-NNN` (NNN aleatorio 0–998). Clave **sin** control de unicidad. | `crearTareaConteo` `Controller_Inventario.js:195` |
| B | FechaCreacion | `new Date()` | `:197` |
| C | TipoOrigen | `Recepcion`; los hijos, `Recuento` | `:197` |
| D | ReferenciaOrigen | `REC - <nombre proveedor> - dd/MM` | `Controller_Recepcion.js:195` |
| E | AlmacenID | almacén activo del usuario | `:197` |
| F | Estado | estado operativo (ver diagrama) | varias |
| G | UsuarioAsignado | `uid` del creador | `:197` |
| H | Prioridad | `Alta` | `:197` |
| I | FechaCierre | al `Finalizado`, cancelar o vencer; **no** al `Cerrado` ni al `Cerrado con Ajuste` | `:653`, `:773`, `Controller_Automation.js:260` |
| J | MotivoCierre | `Reenvío n/3: Decisión Usuario`, motivo de ajuste o de cancelación | `:693`, `:723`, `:774` |
| K | ReferenciaERP_Cierre | referencia del ajuste del SIC (opcional) | `guardarReferenciaSIC` `:742` |
| L | HoraLlegada | hora de llegada **y también el contador de reenvíos** (conflicto) | `Controller_Logistica.js:302`, `Controller_Inventario.js:694` |
| M | HoraSalida | hora de salida del camión | `Controller_Logistica.js:303` |
| N | Transporte_Datos | JSON `{placa, chofer, docs[], fotos[]}` | `Controller_Logistica.js:305-311` |
| O | ConteoPadreID | en el recuento, la tarea padre | `crearTareaConteo` (parámetro `parentId`) |
| P | EntradaERP_Datos | JSON `[{doc, entryID, fileUrl}]` que teclea Compras | `Controller_Logistica.js:423` |
| Q | Estado_Logistica | vacío o `Exportado ERP` | `Controller_Logistica.js:427` |

Ejemplo (REC real del 29/09/2026, sin datos sensibles) [HECHO, instantánea del WMS 12/10]: `REC-20260929-1200-961 | 2026-09-29 12:00:06 | Recepcion | REC - PLASTIFAR SA - 29/09 | 101 | Cerrado | 7 | Alta | (vacío) | Reenvío 1/3: Decisión Usuario | (vacío) | (vacío) | (vacío) | {"placa":"no tiene","chofer":"no tiene","docs":["90540204","90540203"],"fotos":[]} | (vacío) | (vacío) | (vacío)`.

### `WMS_Conteos_Detalle` (una fila por artículo de la tarea; 17 columnas A–Q)

| Col | Campo | Qué guarda | Fuente |
|---|---|---|---|
| A | DetalleID | UUID | `Controller_Inventario.js:226` |
| B | ConteoID | clave hacia la cabecera | |
| C | ArticuloID | el **master** (con `'` delante); las presentaciones se consolidan al master | `:204-221` |
| D | Descripcion | nombre del master | |
| E | UMB_Principal | UMB del master | |
| F | Cantidad_Esperada | pendiente de la OC × factor; 0 en EXTRA y en recuento | `:219` |
| G | Stock_Snapshot | existencia del SIC al imprimir | `:417` |
| H | Costo_Snapshot | último costo consolidado al imprimir | `:418` |
| I | Conteo_Cajas | sin uso (legado) | — |
| J | Conteo_Unidades | lo que se teclea en el campo del master | `:541` |
| K | Cantidad_Averiada | avería (Logística) | `Controller_Logistica.js:333` |
| L | Comentario_Linea | `Extra Manual` si se agregó después | `:571` |
| M | Total_Convertido | físico total (master + presentaciones × factor) | `:542` |
| N | Factor_Caja | 1 | |
| O | Diferencia | `M − G` | `:604-606` |
| P | Metadata_Ordenes | JSON `[{orden}]` con las OC de origen | `:220,227` |
| Q | Cantidad_Recibida_Logistica | lo recibido según Logística | `Controller_Logistica.js:332` |

### `WMS_Logistica_Historial` (16 columnas, una fila por cada guardado de Logística)

Fecha registro, Conteo ID, Referencia, Proveedor, Almacén, Usuario, Placa, Chofer, Hora llegada, Hora salida, Documentos, Total esperado, Total recibido, Diferencia global, Total averías, URLs de fotos. Se agrega una fila **cada vez** que se guarda, sin reemplazar: la REC del 29/09 tiene dos. [HECHO] `Controller_Logistica.js:356-373`; instantánea.

### Otras hojas que usa la recepción

- `WMS_Usuarios`: ID, nombre, contraseña, almacenes, rol, activo, vistas, correo, VerMoneda, VerIA.
- `WMS_Maestro_Proveedores`: lista de proveedores para el buscador.
- `WMS_Maestro_Productos`: snapshot de maestros, ya no usado por recepción: `getProductosProveedor` lee el catálogo en vivo.

[HECHO] `WMS_Setup.js:85-110`, `Controller_Recepcion.js:175-192`

**Volumen** [HECHO, instantánea 12/10]: 351 tareas REC (31/12/2025 → 09/10/2026), 1,245 líneas, de las cuales 198 no traen OC (EXTRA o traslados).
- Estado operativo: Cerrado 221 · Finalizado 75 · Cerrado con Ajuste 37 · Cancelado 10 · Cancelado - No Cumplimiento 8.
- Estado logístico: Exportado ERP 319 · vacío 32.

---

## Diagrama de estados

```mermaid
stateDiagram-v2
    [*] --> Abierto: crearTareaConteo (REC)
    Abierto --> ConteoIniciado: registrarImpresionConteo → capturarSnapshotSiNoExiste (foto de stock y costo del SIC)
    ConteoIniciado --> Finalizado: guardarYFinalizar sin diferencias (|dif| ≤ 0.001)
    ConteoIniciado --> Cerrado: cerrarConRecuento (crea RCT hijo en Abierto)
    ConteoIniciado --> CerradoConAjuste: cerrarConAjuste (el ajuste se hace a mano en el SIC)
    Abierto --> CanceladoNoCumplimiento: verificarVencimientoConteos (≥ 120 h desde la creación)
    ConteoIniciado --> CanceladoNoCumplimiento: verificarVencimientoConteos (≥ 120 h)
    Abierto --> Cancelado: cancelarConteo (uid 1)
    ConteoIniciado --> Cancelado: cancelarConteo (uid 1)
    Finalizado --> Cancelado: cancelarConteo (uid 1, cualquier estado)
    Cerrado --> Cancelado: cancelarConteo
    CerradoConAjuste --> Cancelado: cancelarConteo
    state "Estado logístico (columna Q, independiente)" as Log {
        [*] --> SinCerrarCompras: Logística guarda placa, docs y recibido (guardarLogisticaAlmacen, no cambia estado)
        SinCerrarCompras --> ExportadoERP: cerrarConciliacionCompras (Compras teclea el ID de entrada)
    }
```

Notas [HECHO]:
- Los estados `En Recuento`, `Alta`, `Completado` y `Ajustado` aparecen en la interfaz y en listas (`JS_Ejecucion.html:51`, `JS_Tareas.html:79-82`), pero **ninguna función los escribe** (búsqueda de `setValue('…')` en los controladores).
- «Recepción sin cerrar por Compras» y «Recepción cerrada sin confirmar por Logística» **no son estados del WMS**: son rótulos del cierre (`operativo.py:338-340`), derivados de los estados `PENDIENTE DE COMPRAS` y `SIN CONFIRMAR EN WMS` de R04.

---

## Tabla de cobertura: los 18 pasos

El encargo pide 18 pasos pero no los enumera. La lista sale de descomponer los 6 puntos de «Cómo funciona hoy la recepción»; **hay que confirmarla con el negocio**.

| # | Paso | Existe | Dónde | Qué registra | Qué falta |
|---|---|---|---|---|---|
| 1 | Compras registra la OC en el SIC | Sí (fuera del WMS) | SIC `TsupOrdenesCompras` + `Detalle` | OC por almacén, línea con `FechaInicio` y `SucursalID` | Fecha esperada de entrega [HECHO: el WMS no lee ninguna] |
| 2 | Aviso previo de llegada | No | — | — | Todo: no hay agenda ni aviso al almacén |
| 3 | Llegada del proveedor (hora de llegada) | Parcial | Logística, `HoraLlegada` (col L) | Hora tecleada a mano, opcional | Se carga después, no al llegar; la columna la pisa el contador de recuentos |
| 4 | Buscar proveedor o sucursal | Sí | `JS_Recepcion.html:32-85` | — | — |
| 5 | Descargar las OC del proveedor (30 días) | Sí | `getOrdenesCompraSQL` | Nada: se consulta en vivo | OC de más de 30 días; las OC de Optimar (102) no se leen [HECHO: solo `dbDpe`] |
| 6 | Seleccionar las OC que llegaron | Sí | checkboxes `JS_Recepcion.html:162` | — | — |
| 7 | Marcar productos que llegaron | Parcial | El modal muestra la consolidación; no se «marca», se borra lo que no llegó | — | No hay casilla «llegó»; la cantidad que llegó no se registra aquí |
| 8 | Quitar lo que no llegó (solo WMS) | Sí | `borrarItemPre` `JS_Recepcion.html:256-259` | **No queda registro** de lo quitado | Bitácora de líneas eliminadas |
| 9 | Agregar lo que viene en la factura y no en la OC | Sí | `agregarExtra` `:290-302`; después de crear, `agregarProductoExtraConteo` | La línea queda con esperado 0 y sin OC; si se agrega después, comentario `Extra Manual` | Quién y por qué; en el modal no deja marca de «extra» en la hoja |
| 10 | Crear la tarea REC | Sí | `crearTareaConteo` | Cabecera y líneas (ver modelo) | Control de duplicados por OC |
| 11 | Imprimir la hoja de conteo | Sí | `imprimirHojaConteo` | Responsable (correo, no hoja), foto de stock y costo, estado `Conteo Iniciado` | El nombre del responsable no se guarda en la hoja [HECHO: solo va en el correo `:437-444`] |
| 12 | Contar en papel | Fuera del sistema | — | — | — |
| 13 | Digitar el conteo | Sí | `calcTotal` → `guardarAvanceConteo` (guardado por línea) | Col J y M | — |
| 14 | Finalizar y calcular diferencias | Sí | `guardarYFinalizar` → `calcularDiferencias` | Col O, estado | La diferencia es contra el stock, no contra la OC |
| 15 | Recuento (RCT) | Sí | `cerrarConRecuento` | Hijo con padre en col O; motivo fijo «Decisión Usuario» | Motivo real; el tope no funciona |
| 16 | Investigar si persiste o cerrar con ajuste | Parcial | `cerrarConAjuste`, `guardarReferenciaSIC` (opcional) | Estado y motivo | El ajuste es manual en el SIC; nada exige la referencia |
| 17 | Aviso de recibido y datos de transporte (Logística) | Sí | `guardarLogisticaAlmacen` | Placa (obligatoria), chofer, horas, documentos, fotos, recibido y avería por línea; fila en historial; correo | Recibido contra la factura; la placa «no tiene» pasa la validación |
| 18 | Compras da entrada en el SIC y pone la evidencia en el WMS | Sí | `cerrarConciliacionCompras` | ID de entrada por documento, archivo opcional, `Exportado ERP` | Validar que el ID existe y es de esa OC; lo valida R04 después |

---

## Respuestas A1–A14

### A1. Búsqueda de OC

- **Consulta** [HECHO] `Controller_Recepcion.js:97-148`. Toma `TsupOrdenesComprasDetalle` (`OrdenID`, `SucursalID`, `FechaInicio`, `ArticuloID`, `Cantidad`) y une `TsupOrdenesCompras` (`ProveedorID`, `ReferenciaID`) y `TinvArticulos` (`Nombre`). Lo recibido sale de una subconsulta correlacionada `SUM(TsupRecepcionMercanciasDetalle.Cantidad)` de las entradas cuyo `TsupRecepcionMercancias.OrdenID` es el de la línea. Todo en la base DPE (`config.dbDpe`).
- **Filtros** [HECHO]:
  - Línea con `CAST(FechaInicio AS DATE) > DATEADD(day, -31, GETDATE())`, en `:119`.
  - `Cantidad − Recibido > 0.01`, en `:123`.
  - `ProveedorID` y `SucursalID` de la línea iguales a los elegidos, en `:124-125`.
- **Estados de OC**: no filtra ninguno [HECHO]. Una OC cerrada o anulada con líneas pendientes aparece. Si una OC anulada conserva líneas: [NO DETERMINADO] sin consultar el SIC.
- **Qué fecha usa el filtro** (dato nuevo, punto 2): la de la **línea**, `TsupOrdenesComprasDetalle.FechaInicio`, no la de la cabecera. [HECHO] `:119`. La pantalla muestra esa misma fecha como «fecha de la OC» (`:109`, `JS_Recepcion.html:169`).
- **Qué cambia al re-guardar** (dato nuevo, punto 1): [NO DETERMINADO] hasta correr Q2 y Q3, que comparan `Fecha` y `MODIFICADO` de la cabecera con `FechaInicio`, `MODIFICADO` y `RowID` de las líneas.
  - [INFERENCIA] Si el re-guardado vuelve a aparecer la OC en el WMS, tiene que mover `FechaInicio` de la línea, porque es lo único que el WMS mira.
- **Por qué 30 días**: [NO DETERMINADO] no hay comentario ni documento.
  - [INFERENCIA] Por rendimiento del servicio SOAP: la subconsulta recorre entradas por línea, y el informe de tránsito usa 45 días y luego 31 (`:256,263`).
  - [HECHO] La pantalla dice «últimos 90 días» (`JS_Recepcion.html:129`) y los traslados se buscan a 60 días (`:66`).
- **Lo pendiente no baja con lo recibido en el WMS** [HECHO]: la subconsulta solo mira entradas del SIC. Consecuencias:
  - Hasta que Compras registra la entrada, la misma OC se puede cargar en otra REC. En la instantánea, 69 OC aparecen en más de una REC no cancelada. [HECHO] Si son entregas parciales o cargas repetidas: [NO DETERMINADO].
  - Una entrada registrada bajo otra OC deja la original pendiente. Ejemplo: la OC 10102337 (vasos #7, 20/08) sigue con 100 pendientes porque las 120 cajas del 28/09 entraron bajo la OC 10102360. [HECHO, consulta del 09/10 de esta sesión]

### A2. Edición de líneas

- **Marcar** [HECHO] `JS_Recepcion.html:162,200-229`: se marcan **OC completas**, no productos. Las líneas de las OC marcadas se consolidan por artículo, sumando el pendiente y guardando las OC en `ordenes`.
- **Quitar** [HECHO] `:256-259`: `splice` en memoria del navegador, sin registro.
- **Agregar**:
  - En el modal, `agregarExtra` (`:290-302`), del catálogo vivo del proveedor (`getProductosProveedor`, solo masters activos de ese proveedor), con esperado 0 y tipo `EXTRA`. El tipo no se guarda: en la hoja queda esperado 0 y `Metadata_Ordenes = []`.
  - Ya creada la tarea y solo en estado `Abierto`, `agregarProductoExtraConteo` agrega una fila con `Comentario_Linea = 'Extra Manual'` (`Controller_Inventario.js:548-574`).
- **Registro**: de lo eliminado, ninguno; de lo agregado, solo esperado 0 y sin OC. No queda quién ni cuándo. [HECHO]
- **Quién puede**: cualquier usuario con la vista `recepcion` (`Global_JS.html:73-90`); no hay control en el servidor. [HECHO]

### A3. Creación de la tarea REC

[HECHO] `Controller_Inventario.js:189-235`.

- **Cabecera**: ID `REC-…`, fecha, tipo, referencia, almacén, `Abierto`, `uid`, `Alta`.
- **Líneas**: se agrupan por **master**: cada presentación se convierte con su factor (`getDatosArticulosBatch`). La línea lleva esperado = pendiente de la OC × factor y `Metadata_Ordenes` con las OC.
- **«Teórico» de la diferencia**: `Stock_Snapshot`, la existencia del SIC tomada **al imprimir**. No es la cantidad de la OC ni la editada.
  - Para el 101 es la suma 101+102 (`Controller_Inventario.js:476,498`).
  - El costo es el «consolidado»: el de Optimar si el artículo tiene liquidación allí, si no el de DPE (`:461-468`).
- **Al imprimir se toma del SIC** existencia y costo por master (`getStocksBatch`), solo para las líneas sin foto.
- [INFERENCIA] Como la entrada del SIC se registra casi siempre después de imprimir, contar estante + camión da una diferencia ≈ lo recibido. Contar solo el estante da diferencia ≈ 0. Los datos muestran las dos prácticas: en la REC del 28/09, vasos #7 contado 92 = sistema 92 con 120 recibidas; en la del 08/10, contado 387 contra 167.

### A4. Hoja de conteo

[HECHO] `View_Ejecucion.html:3-27`, `JS_Ejecucion.html:386-496`.

- **Encabezado**: ID de tarea, referencia, fecha de impresión, responsable (se pide con `prompt`).
- **Columnas**: `#`, `DESCRIPCIÓN / SKU`, `UMB`, `CONTEO` (casilla en blanco). En la versión «detallada» se agregan las presentaciones con su factor.
- **No muestra la cantidad esperada** (conteo ciego), ni el stock, ni la OC.
- Se imprime una sola vez: después de imprimir queda bloqueada (`:388`; `Controller_Inventario.js:392`).

### A5. Captura

[HECHO] Es una web app HtmlService (`Main.js:7-18`, modo IFRAME, viewport móvil) con inputs `inputmode="decimal"` (`JS_Ejecucion.html:258-260,285-287`).

- Cada cambio se guarda solo, línea por línea (`calcTotal` → `guardarAvanceConteo`, `:365-371`).
- Acepta operaciones (`12*4+3`) (`:319-320`).
- **Se puede capturar desde el celular**; no hay barra lateral ni edición de hojas pensada para el operador.
- Si en la práctica se digita después: [NO DETERMINADO]; es pregunta para el negocio.

### A6. Estados

Ver el diagrama. Transiciones y funciones [HECHO]:

- `Abierto`, en `crearTareaConteo:197`.
- `Conteo Iniciado`, en `capturarSnapshotSiNoExiste:422`.
- `Finalizado`, en `guardarYFinalizar:652`.
- `Cerrado`, en `cerrarConRecuento:692`.
- `Cerrado con Ajuste`, en `cerrarConAjuste:722`.
- `Cancelado`, en `cancelarConteo:772`.
- `Cancelado - No Cumplimiento`, en `verificarVencimientoConteos` (`Controller_Automation.js:259`).
- Estado logístico `Exportado ERP`, en `cerrarConciliacionCompras` (`Controller_Logistica.js:427`).

«Recepción sin cerrar por Compras» y «Recepción cerrada sin confirmar por Logística» son rótulos del cierre, no del WMS (ver nota del diagrama). Huecos del servidor [HECHO]:
- `guardarAvanceConteo` bloquea `Finalizado`, `Cerrado` y `Cerrado con Ajuste`, pero no `Cancelado` (`:527`).
- `capturarSnapshotSiNoExiste` tampoco bloquea `Cancelado` (`:392`). Desde la pantalla no se puede (la tarea cancelada se abre en solo lectura), pero sí con una llamada directa.

### A7. Pasos posteriores

[HECHO] `Controller_Logistica.js`, `JS_Logistica.html`.

- **Bandeja**: la pantalla «Centro de Recepción & Cierre» lista las REC sin `EntradaERP_Datos` y sin `Exportado ERP`, no canceladas, del almacén activo (`:104-125`). La misma bandeja sirve a Logística y a Compras: el rol oculta la otra mitad (`JS_Logistica.html:91-106`).
- **Almacén** (`guardarLogisticaAlmacen`):
  - Placa **obligatoria** (3 caracteres o más, solo en el navegador, `JS_Logistica.html:291`).
  - Chofer, horas de llegada y salida, documentos y fotos son opcionales.
  - Recibido y avería por línea (col Q y K).
  - Agrega una fila al historial y manda el correo «Recepción física» a los usuarios del almacén.
- **Compras** (`cerrarConciliacionCompras`): por cada documento, «ID Entrada SIC» **obligatorio** (2 caracteres o más, solo en el navegador, `:283`) y archivo opcional (Drive, compartido «cualquiera con el enlace», `Controller_Logistica.js:468`). Escribe col P y `Exportado ERP`, y manda el correo de cierre.
- **El WMS no valida el ID contra el SIC.** Lo valida el cierre: «la entrada tecleada … no existe en el ERP», `pareo.py:493`.
- En los datos [HECHO, instantánea]:
  - 327 de 351 REC tienen placa, 322 tienen chofer y documentos, y 97 tienen fotos.
  - Hay placas con el texto «no tiene».
  - 320 tienen `EntradaERP_Datos`.

### A8. Diferencias y recuentos

[HECHO] `Controller_Inventario.js:576-733`, `Global_JS.html:167-374`.

- **Cálculo**: `Diferencia = Total_Convertido − Stock_Snapshot`; hay diferencia si es mayor que 0.001; el impacto es la diferencia × `Costo_Snapshot`.
- **Recuento**: se eligen los artículos y nace un `RCT-…` hijo (esperado 0, padre en col O). El padre queda `Cerrado` con «Reenvío n/3: Decisión Usuario»; el motivo está fijo en `Global_JS.html:346`.
- **Tope de recuentos**: `MAX_REENVIOS = 3`, con el contador en la col L (`HoraLlegada`).
  - El contador se lee de la tarea que se cierra. El recuento hijo nace con col L vacía, así que **cada recuento vuelve a empezar en 0**: el tope no limita la cadena.
  - Logística escribe la hora en la misma columna: «08:30» se leería como 8 (tope alcanzado) y vacío como 0.
  - En los datos, de 383 tareas con «Reenvío», col L = `1` en 218 y vacía en 64. [HECHO, instantánea]
- **Cierre con ajuste**: solo cambia el estado y el motivo. El ajuste se hace **a mano en el SIC**, y la referencia es opcional (`vincularAjusteSIC`, `JS_Ejecucion.html:523-544`).
- **Límite de impacto 5,000**: solo en el primer conteo (sin padre), si algún artículo pasa de 5,000 de impacto se **desactiva el botón** «Ajustar Todo» (`Global_JS.html:20,294-303`). Es solo en el navegador: `cerrarConAjuste` no lo verifica.

### A9. Disparadores

[HECHO] código; [NO DETERMINADO] lo instalado.

**Instalados por código:**
- `instalarTriggers` (`Controller_Automation.js:211-222`): seguimiento semanal (sábados, 7 h) y mensual (día 1, 7 h).
- `instalarDisparadorExportacion` (`Controller_Exportador.js:214-217`): diario a las 19 h.

**«Para vincular al reloj» a mano** (comentarios, `Controller_Automation.js:33-93`):
- `triggerReporteMatutino`: stock y auditoría de entradas.
- `triggerReporteVespertino`: ajustes y packing.
- `triggerReporteCalidadSemanal` y `triggerReporteCalidadMensual`.
- `triggerReporteSemanalConteos`.
- `triggerVerificarVencimientoConteos`, «cada 4 horas».
- `ejecutarReporteSemanalAutomatico` (tránsito, `Controller_Recepcion.js:290`).

**Simple:** `onOpen`, menú del libro (`WMS_Setup.js:17`). No hay `onEdit`.

**Lo instalado de verdad:** [NO DETERMINADO]. Listarlo exige la API de Apps Script o `clasp`, que están fuera de las reglas.
- [HECHO] Las instantáneas llegan a Drive **cada ~10 minutos** (14 archivos por día; última 12/10 10:03). El disparador real **no** es el diario de las 19 h que instala el código.

**Vencimientos:** horas de calendario desde `FechaCreacion` (no días hábiles). Cubre **todas** las tareas no cerradas, recepciones incluidas: una REC sin terminar se cancela a las 120 h.

### A10. Permisos

**Despliegue** [HECHO] `appsscript.json` de producción (09/10): `executeAs: USER_DEPLOYING`, `access: ANYONE_ANONYMOUS`; alcances de Sheets, Drive, correo, peticiones externas y proyectos. El clon usa `MYSELF`.

**Inicio de sesión** [HECHO] `Auth.js:17-100`:
- Usuario y contraseña contra `WMS_Usuarios`, col C, **en texto plano** (el exportador la excluye: `Controller_Exportador.js:39`).
- Roles en col E: `ADMIN`, `COMPRAS`, `ALMACEN`; para moneda, también `GERENCIA` y `FINANZAS`.
- Vistas por usuario en col G.
- Token en caché 6 h, usado **solo por los reportes**.

**Lo que no se valida en el servidor** [HECHO]:
- Las funciones que escriben reciben el `uid` del navegador y no lo validan: crear tarea, guardar, cerrar con ajuste, cancelar (`cancelarConteo` compara el parámetro con `'1'`, `:756`) y Logística (`validarPermisoLogistica` busca el rol del `uid` recibido, `Controller_Logistica.js:36-75`).
- El rol `COMPRAS` y el almacén se validan en el servidor, pero sobre ese mismo `uid`.

**Quién puede editar las hojas a mano:** [NO DETERMINADO], porque el uso compartido del libro no está en el código.

**Concurrencia** [HECHO]:
- Sin `LockService` en recepción y conteos (`LockService` solo aparece en `Controller_Expediente.js:2675,2708`).
- Las escrituras buscan la fila por ID y escriben celda por celda.
- **Duplicados:** el ID va por minuto más un aleatorio de 0 a 998 (REC y RCT) o solo por minuto (CIC). En la cabecera hay 2 `ConteoID` repetidos (`CIC-20260319-1025`, `CIC-20260417-1439`). Nada impide crear dos REC con la misma OC.

### A11. Escrituras al SIC

[HECHO] Ninguna cadena SQL del WMS contiene `INSERT`, `UPDATE`, `DELETE`, `MERGE` ni `EXEC` (búsqueda en todos los `.js`). El WMS solo lee.
- El servicio expone `ExecSpDataSet`, que ejecuta el SQL que reciba (`Config.js:46-90`).
- Si la cuenta `WS_CONN` puede escribir: [NO DETERMINADO], porque está fuera del código.
- Los ajustes y las entradas se registran a mano en el SIC.

### A12. Exportación a Drive

[HECHO] `Controller_Exportador.js:33-43,68-75`.
- **Exporta** todas las hojas `WMS_*` menos `WMS_Dashboard_Cache` y `WMS_Motor_*`, y menos la columna `Password` de `WMS_Usuarios`. Guarda las últimas 14 copias.
- **De recepción van completas:** `WMS_Conteos_Header` (17 col), `WMS_Conteos_Detalle` (17 col) y `WMS_Logistica_Historial` (16 col).
- Las horas de solo hora (`HoraLlegada`, `HoraSalida`) se escriben como se ven (`:53-67`).
- **Frecuencia real:** ~10 min (ver A9).
- **El cierre usa:**
  - `cargar_recepciones_wms`, que lleva a `mod.fct_recepcion_wms` (`cierre_semanal/cargar.py:1212-1294`): tareas `Recepcion`, `EntradaERP_Datos`, `Transporte_Datos` (placa, chofer, docs, fotos) y, por tarea, sumas de esperado, recibido y avería, y las OC de `Metadata_Ordenes`.
  - Los conteos (`mod.fct_conteo_wms`), que R12 lee aparte.

### A13. Cierre

[HECHO] `reglas.py:766-872`, `pareo.py:386-751`.

**Qué cruza R04:** la tarea REC del WMS por artículo (recibido de Logística, esperado, OC, entradas tecleadas, documentos) contra la entrada de compra del SIC: cantidad + oferta, o el movimiento de kardex clase 2 si existe. La cuenta es por edificio, con el 102 como 101.

**Pases de pareo, en orden:**
1. Entrada tecleada y cantidad exacta.
2. Entrada tecleada y suma de varias entradas.
3. Misma OC y cantidad exacta.
4. Mismo artículo y cantidad, dentro de −3/+30 días.
5. Brecha por la entrada tecleada.
6. Brecha por la OC.

Constantes: tolerancia 0.01; 3 días para un número tecleado sin respaldo; 7 días para que Compras cierre (`pareo.py:27-30`).

**Categorías y severidad** (`reglas.py:768-769`):

| Categoría | Severidad |
|---|---|
| `BRECHA` | B |
| `EN WMS SIN ERP` | B |
| `SIN REGISTRO WMS` | B |
| `CANCELADA CON ENTRADA ERP` | B |
| `PENDIENTE DE COMPRAS` | A (7 días o menos) |
| `SIN CONFIRMAR EN WMS` | A |
| `RECIBIDO EN CERO` | A |
| `CONCILIADO` | — |
| `REGISTRADA ANTES DE LLEGAR` | A, aunque concilie (`:856-861`) |
| `TRASPASO DE OPTIMAR` | no es hallazgo (`:838-845`) |

**Dónde se usa:**
- El reporte operativo convierte `SIN CONFIRMAR EN WMS` y `PENDIENTE DE COMPRAS` en «Recepción … sin confirmar por Logística» y «Recepción sin cerrar por Compras» (`operativo.py:327-341`).
- R12 juzga los conteos, incluidos los recuentos de recepciones.
- Volúmenes de 2026 en `DICCIONARIO_DATOS.md:702-718`.

### A14. Clon contra producción

[HECHO] Comparación byte a byte con la copia de producción del 09/10.
- **Módulo de recepción:** idéntico.
- **Diferencias del proyecto:**
  - `WMS_Setup.js`: menú de pruebas del clon.
  - `appsscript.json`: el clon usa `MYSELF` y no declara alcances.
  - `Setup_Clon.js`: solo en el clon.
- Lo que el clon agregó en septiembre y octubre (Expediente, Control de Ajuste, auditorías, exportador, «Mandar a contar») ya está en producción (versiones 124 a 126) y no toca el flujo de recepción.
- La copia `Desktop\WMS` (09/09) tampoco difiere en recepción.

### A15. Funciones llamables desde el navegador que arman SQL con datos del cliente

**Método** [HECHO]: solo lectura del código del WMS (`WMS - CLON/*.js`, idéntico a producción del 09/10). No se probó nada.
- Son «llamables» todas las funciones de primer nivel cuyo nombre **no termina en `_`**. En Apps Script, `google.script.run` puede invocar cualquiera de ellas, empiecen o no con `_`.
- Se revisó cada función que arma SQL: qué parámetro entra, cómo se sanea y en qué línea se concatena.
- Escaneo de apoyo (fuera del repositorio): `a15_scan.py` y `a15_detalle.py`.

**Contexto que agrava todo** [HECHO]:
- La web app de producción es `ANYONE_ANONYMOUS`.
- El inicio de sesión del WMS es solo de pantalla: `google.script.run` no lo exige.
- `getReporteSeguro` filtra por lista blanca, pero las funciones de la lista se pueden llamar directo, sin pasar por él.

**1 · Ejecución directa de SQL (crítico)**

| Función | Parámetro | Saneado | Consecuencia |
|---|---|---|---|
| `Config.js:46` `ejecutarConsultaSQL(sql, wsUrlOverride)` | `sql` completo (`:61`) y `wsUrlOverride` (`:49`) | No: es el SQL mismo | Cualquier SQL con la cuenta del servicio SOAP. Si esa cuenta puede escribir: [NO DETERMINADO]. `wsUrlOverride` manda el sobre, con el valor de `WS_CONN` (`:60`), a la URL que se indique. [INFERENCIA sobre la explotación; no probado] |

**2 · Funciones auxiliares públicas que reciben `config` (nombre de base) o fragmentos del llamador**

Llamadas desde otra función, reciben valores ya saneados. Llamadas desde el navegador, el llamador decide `config.dbDpe` y `config.dbSic`, que se concatenan como prefijo de tabla sin sanear: con eso se reescribe la consulta. [HECHO] concatenación; [INFERENCIA] consecuencia.

| Función | Lo que entra sin sanear |
|---|---|
| `Controller_Dashboard.js:535` `_biInventario(config)` | `config.dbDpe`, `config.dbSic` |
| `Controller_Dashboard.js:696` `_biVentas(config)` | `config` |
| `Controller_Dashboard.js:746` `_biMerma(config)` | `config` |
| `Controller_Dashboard.js:785` `_biTransito(config)` | `config` |
| `Controller_Dashboard.js:836` `_biAuditoria(config)` | `config` |
| `Controller_Expediente.js:281` `_expFicha(codigo, config)` | `config` (`codigo` va por `_expSqlLista`) |
| `Controller_Expediente.js:308` `_expMaster(codigo, config)` | `config` |
| `Controller_Expediente.js:329` `_expLeerERP(desde, hasta, familia, almacenes, config, avisos)` | `desde`, `hasta` (`:335-336`), `almacenes.join(',')` (`:331-332`), `config` |
| `Controller_Expediente.js:1087` `_expFichasLote(codigos, config)` | `config` |
| `Controller_Expediente.js:1252` `_expFamiliaYGrupo(master, config)` | `config` (`master` con comillas dobladas, `:1253`) |
| `Controller_Reportes.js:1908` `_reconMasterInfo(codigos, config)` | `config` (`codigos` con comillas dobladas) |
| `Controller_Reportes.js:3469` `_seguimientoNoContados(codigosContados, almacenes, config)` | `config` |
| `Controller_Reportes.js:3529` `_seguimientoNoContadosGeneral(…, fechaCorte, config)` | `fechaCorte` (`:3538`), `config` |
| `Controller_Reportes.js:3585` `_seguimientoSaldoBatch(…, fechaCorte, existNow, config)` | `fechaCorte` (`:3596`), `config` |
| `Controller_Reportes.js:3627` `_seguimientoExistenciaBatch(codigos, almacenes, config)` | `config` |
| `Controller_Reportes.js:3663` `_seguimientoJerarquiaBatch(codigos, config)` | `config` |
| `Controller_Reportes.js:3700` `_seguimientoAjustesERP(fIni, fFin, sucF, config)` | `fIni`, `fFin` (`:3719-3720`), `config` |
| `Controller_Cartera.js:314` `_carteraLeerERP(ini, fin, almacenes, avisos)` | `almacenes` |
| `Controller_Sobreventa.js:158` `_sobreventaReconstruir(fIni, fFin, almacenes, config)` | `fIni`, `fFin` (10 caracteres, `:159` → `:248`), `almacenes.join(',')` (`:247`), `config` |

**3 · Puntos de entrada de reportes con fechas del cliente sin sanear dentro de comillas**

Patrón: `fIni = filtros.fechaInicio || …` y luego `"… '" + fIni + " 00:00:00' …"`. Un valor con comilla cierra el literal. [HECHO]

| Función | Parámetro → línea donde entra al SQL |
|---|---|
| `Controller_Monitor.js:339` `getReporteKardex(sku, sucursal, fechaInicio, fechaFin)` | `fechaInicio` (`:350` → `:365, 372, 417, 426`), `fechaFin` (`:346` → `:418, 427`). `sku` quita `' " ;` (`:342`); `sucursal` usa `parseInt` |
| `Controller_Reportes.js:585` `getReportePackingList(filtros)` | `fechaInicio` y `fechaFin` (`:589-590` → `:624-625` y a sobreventa `:248`); **`sucursal` fuera de comillas y sin `parseInt`** (`:600` → `:605`) |
| `Controller_Reportes.js:843` `getReporteAjustes` | `fechaInicio`, `fechaFin` (`:846-847` → `:877-878`) |
| `Controller_Reportes.js:1030` `getReporteMermaClase` | `:1033-1034` → `:1061-1062` |
| `Controller_Reportes.js:1131` `getReporteTransito` | `:1134-1135` → `:1172-1173` |
| `Controller_Reportes.js:1352` `getReporteKardexDiario` | `:1355-1356` → `:1383-1384` |
| `Controller_Reportes.js:1478` `getReporteKardexSemanal` | `:1481-1482` → `:1512-1513` |
| `Controller_Reportes.js:1588` `getReporteCierresVsERP` | `:1591-1592` → `:1683-1684` |
| `Controller_Reportes.js:1767` `getReporteReconciliacionConteoERP` | `fechaInicio` (`:1770` → `:1842`); el fin se recalcula con `Date` y queda saneado |
| `Controller_Reportes.js:2111` `getReporteAverias` | `:2114-2115` → `:2134-2135` |
| `Controller_Reportes.js:2173` `getReportePrestamos` | `:2176-2177` → `:2196-2197` |
| `Controller_Reportes.js:2254` `getReporteAuditMovimientos` | `:2257-2258` → `:2281-2282` |
| `Controller_Reportes.js:2338` `getReporteDevolucionesRetro` | `:2341-2342` → `:2363-2364` |
| `Controller_Reportes.js:2428` `getReporteNotasRetro` | `:2431-2432` → `:2449-2450` |
| `Controller_Reportes.js:2575` `getReporteFugaABC` | `fechaInicio` y `fechaFin` recortados a 7 caracteres (`:2588-2589`) |
| `Controller_Reportes.js:2778` `getReporteAuditoriaFacturacion` | `:2781-2782` → `:2814-2815` |
| `Controller_Reportes.js:2923` `getReporteKardexDetalle` | `:2926-2927` → `:2956-2957` |
| `Controller_Reportes.js:3056` `getReporteSeguimientoConteos` | `conteoInicio` (`:3086` → `_seguimientoNoContadosGeneral` y `_seguimientoSaldoBatch`); `ajusteInicio` y `ajusteFin` (`:3065-3068` → `_seguimientoAjustesERP :3719-3720`) |
| `Controller_ConteosCierre.js:233` `getReporteConteosCierre` | `fechaInicio` y `fechaFin` recortados a 10 caracteres sin validar (`:237-238` → `_ccSqlAjustes :171`) |

**4 · Saneados** (para que la lista sea completa) [HECHO]:
- **`parseInt`:** `Controller_Recepcion.js:41` `getTrasladosEntrantes`, `:97` `getOrdenesCompraSQL`, `:231` `getReporteTransitoGlobal`; `Controller_Inventario.js:785` `crearTareaInventarioGeneral`; `Controller_Monitor.js:114` `getDashboardCalidad`; `Controller_Reportes.js:1941` `getReporteExposicionClase`; `Controller_Automation.js:880` `generarYEnviarReporteSemanalConteos` (fechas con `formatDate`).
- **Quitan o doblan comillas dentro de literales:** `Controller_Inventario.js:297/334/452` (`cleanID`); `Controller_Monitor.js:586` `buscarProductosSQL`; `Controller_Reportes.js:33` `getReporteStock`, `:185` `getReporteRotacion`, `:698` `getReporteHuesos`, `:1237` `getReporteObsoletos`.
- **Fechas validadas con expresión regular o recalculadas:** `Controller_AuditoriaRecepciones.js:430` (`_recepFecha :41-45`); `Controller_Expediente.js` `getReporteExpediente` (`_expFechaISO :2731-2735`); `Controller_Cartera.js` (`_carteraFecha`/`_carteraISO :1379-1388`); `Controller_Saldos.js:372` (`_saldosIso :72`); `Controller_Traslados.js` (`_trasSumar`, `:58-60`).
- Estos puntos de entrada están bien, pero sus auxiliares que reciben `config` siguen expuestos (grupo 2).

---

## Riesgos técnicos y deuda

1. **Contador de recuentos en `HoraLlegada`** (A8): el tope no funciona y se pierde la hora de llegada. [HECHO]
2. **Pendiente de OC calculado solo con entradas del SIC** (A1): cargas repetidas y OC «eternas» cuando la entrada se registra con otra OC. [HECHO]
3. **Diferencia de recepción contra stock, no contra lo recibido** (A3). La señal mezcla dos cosas; la práctica de conteo es inconsistente. [HECHO] / [INFERENCIA]
4. **Validaciones solo en el navegador**: placa, ID de entrada, límite de 5,000 y bloqueo de impresión del lado de la pantalla. [HECHO]
5. **`uid` confiado al cliente y web app anónima**: cualquiera con el enlace y una herramienta puede llamar funciones de escritura con cualquier `uid`. [HECHO] / [INFERENCIA sobre la explotabilidad]
6. **Contraseñas en texto plano** en `WMS_Usuarios`. [HECHO]
7. **Sin bloqueo de concurrencia ni ID únicos garantizados** (2 duplicados reales). [HECHO]
8. **Lecturas completas de hoja** (`getDataRange().getValues()`) en cada operación: el costo crece con las 1,085 cabeceras y 4,765 líneas, que no se archivan. [HECHO] / [INFERENCIA sobre el impacto]
9. **Vencimiento a 120 h de calendario** también para recepciones: un fin de semana largo cancela tareas. [HECHO]
10. **Archivos de Drive compartidos «cualquiera con el enlace»** (fotos y facturas). [HECHO]
11. **Disparadores no visibles desde el código** y exportador con cadencia distinta a la de su instalador. [HECHO] / [NO DETERMINADO]
12. **OC de Optimar (102) invisibles para el WMS**: solo se consulta `dbDpe`. [HECHO]
13. **Mensajes engañosos**: «últimos 90 días» cuando son 30; «Impacto $» cuando el costo es en RD$. [HECHO]
14. **SQL arbitrario desde el navegador** (`ejecutarConsultaSQL` pública) y **concatenación sin sanear** en 38 funciones públicas más (A15). Es el riesgo más alto de la lista. [HECHO] lectura; sin pruebas.
15. **Supuesto a corregir del encargo: «la OC no tiene fecha esperada»**. `TsupOrdenesCompras` sí tiene la columna `FechaEntrega` (datetime). Si Compras la llena, lo dirá Q2. [HECHO] Q1a, 13/10

---

## Preguntas que solo puede responder el negocio

1. ¿Por qué 30 días? ¿Quién lo decidió y qué pasa si se amplía?
2. En una REC, ¿qué se cuenta: solo lo que llegó, o el estante más lo que llegó? Hoy se hace de las dos formas.
3. ¿Se digita desde el celular durante el conteo o después, en el escritorio?
4. ¿Cuál es el «aviso de recibido»: el correo de Logística, otro mensaje o algo fuera del sistema?
5. ¿Qué incluye «investigar» cuando un recuento persiste, y quién decide el ajuste?
6. ¿La hora de llegada debe ser obligatoria y registrarse al llegar el camión?
7. ¿Las compras de Optimar (102) se reciben en el WMS? ¿Con qué OC?
8. Cuando la factura trae algo que no está en la OC, ¿Compras modifica la OC en el SIC o lo deja como extra?
9. ¿Quién debe poder cancelar, ajustar y cerrar recepciones?
10. ¿Compras puede capturar una fecha esperada de entrega en la OC?
11. Para el re-guardado: ¿qué usuario y qué pantalla del SIC usan, y qué tocan exactamente?
12. ¿Hay un calendario de feriados oficial para los plazos en días hábiles?
13. ¿La lista de 18 pasos de la tabla de cobertura coincide con la que se usa en la planificación?
