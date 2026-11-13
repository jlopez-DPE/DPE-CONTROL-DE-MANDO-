# Etapa 2 · Corte 1 · Plan de implementación

**Estado:** aprobado el 13/10/2026 con ajustes, que ya están incorporados en este documento (resumen en la sección 0.3).

**Rama:** `corte-1-turnos`, desde `master` (`766157d`).

**Referencias.**
- E1 = `planificacion/etapa-01/levantamiento-recepcion.md`.
- E1b = `planificacion/etapa-01b/mapa-wms.md`.
- `tiempos-proveedor.md` no existe, porque la parte B de la etapa 1 quedó pendiente.

---

## 0. Punto de partida

### 0.1 Valores reales de estado de OC (Q0)

Q0 nunca se había corrido: en la etapa 1 solo se ejecutó Q1. La corrí el 13/10 tal como está en `consultas.sql`: un `SELECT … GROUP BY`, solo lectura, 0.9 s.

| Base | Estado | OC |
|---|---|---|
| DPE | Completa | 2,633 |
| DPE | **Abierta** | 863 |
| DPE | Cancelada | 2 |
| OPT | Completa | 173 |
| OPT | **Abierta** | 20 |

**No existe un estado «parcial».** Una OC con entregas parciales sigue en `Abierta`. La lectura nueva toma `Estado = 'Abierta'` y las líneas con algo pendiente.

**Tamaño sin el límite de 30 días.** Una consulta por base, sin CTE ni `--`, 1.1 s cada una:

| Base | Sucursal | OC abiertas con pendiente | Líneas | Más vieja | De más de 30 días | Proveedores | En el corte |
|---|---|---|---|---|---|---|---|
| DPE | 101 | 363 | 840 | 09/01/2020 | 354 | 30 | Sí |
| DPE | 202 | 173 | 493 | 01/06/2020 | 169 | 9 | Sí |
| DPE | 203 | 72 | 248 | 03/09/2024 | 70 | 12 | Sí |
| DPE | 204 | 26 | 88 | 09/01/2020 | 26 | 3 | No |
| OPT | 102 | 9 | 50 | 25/11/2020 | 9 | 3 | No |

Este conteo no incluía la oferta; con la regla D9 cambia poco. Las OC abiertas de más de 180 días de 101, 202 y 203 se entregan aparte para Compras, en `oc-abiertas-antiguas.csv` (sección 7.2).

### 0.2 Regla 2: el clon y su libro

| Comprobación | Resultado |
|---|---|
| `WMS - CLON/.clasp.json` | `scriptId` `1OnpvQew…`, el proyecto del clon. Producción es `11tJfL…` |
| Libro donde escribe el clon | El que contiene el script: `getWmsSheet()` = `SpreadsheetApp.getActiveSpreadsheet()` (`Config.js:168-170`) |
| Prueba: el exportador del clon informa su libro | `wms_instantanea_20261012_1959.json.gz`, en la carpeta raíz de instantáneas: libro **«WMS - CLON»**, id `‹el ID del libro del clon›`. Producción: **«APP - Registro Compras y Conteo Cíclicos»**, id `‹el ID del libro del clon›` |
| `openById` en el código del clon | Uno solo, `Setup_Clon.js:91`: lee el origen para copiarlo y no escribe en él |
| Manifiesto del clon | `access: MYSELF`, `executeAs: USER_DEPLOYING`: no es público |
| Cuenta de `clasp` | la cuenta que implementa producción (`clasp show-authorized-user`). No puede hacer push al clon; hace falta la cuenta del clon (te aviso en ese momento) |

Antes del primer push te muestro esto otra vez y espero tu visto bueno.

### 0.3 Ajustes aprobados el 13/10

| Tema | Ajuste |
|---|---|
| Alcance | Almacenes 101, 202 y 203. El 102 queda fuera porque solo recibe importaciones, que no se cuentan ni pasan por turnos. El 204 queda fuera. No se lee `dbSICOptimar` ni sus proveedores. La columna `Base` se mantiene, siempre `DPE` |
| D1 | C ahora y B antes de producción. Propiedad `TURNOS_TRANSPORTE` = `HTTP` (por omisión) o `DRIVE`. Con `DRIVE`, la recogida sale con error si el libro no es el del clon: el puente no puede activarse en producción |
| D2 | Un QR por almacén (101, 202 y 203). El código de puerta se mantiene, pero cada puerta cubre un solo almacén |
| D3, D4, D5, D7, D8, D10 | Aprobadas como se propusieron |
| D6 | Umbral en la propiedad `TURNOS_OC_PLEGAR_DIAS`, que empieza en 180. Además se entrega `oc-abiertas-antiguas.csv` |
| D9 | Lo pendiente incluye la oferta, como R04: (Cantidad + CantidadOferta de la línea) − (Cantidad + CantidadOferta de las entradas). Con casos de oferta en las pruebas |
| Horario | No se recibe los sábados: `TURNOS_HORARIO` por omisión es `L-V 07:00-19:00`. Sección 10 recalculada |
| Idempotencia de `turnoCrearREC` | El `ConteoID` se escribe en el turno apenas `crearTareaConteo` lo devuelve, antes de todo lo demás. Es un caso de prueba |
| Librerías | Flask 3.x, Waitress 3.x y segno 1.6.x en `turnos/.venv`, las versiones estables más recientes compatibles con Python 3.14, fijadas en `requirements.txt` (sección 9) |

### 0.4 Ajustes del 14/10, después de probar en el clon

Estos ajustes mandan sobre lo que dicen las secciones de abajo.

| Tema | Ajuste |
|---|---|
| NCF | **Se quita en todo.** El documento (número) de la factura pasa a ser obligatorio, en la página del chofer y en el registro sin QR. La llave de duplicado es `RNC|FACTURA`, con la factura reducida a letras y números. La pestaña ya no tiene la columna `NCF`: en el libro del clon quedó una columna `NCF` vacía, que nadie lee |
| Fotos del QR | Sin tope de cantidad (`TURNOS_FOTOS_MAX=0`). El tope técnico del envío sube a 40 MB |
| OC | Ya no se muestran todas ni hay plegado (sale `TURNOS_OC_PLEGAR_DIAS`). Al elegir el proveedor se ve el último mes. **«Buscar un mes más atrás»** vuelve a buscar en el servidor con un mes más cada vez, y dice cuántas OC abiertas quedan antes |
| Producto no esperado | La lista de resultados pasa a estar dentro del modal, con «Buscando…» y el error a la vista. Antes quedaba fuera de la vista y el error se perdía |
| QR | No funcionaba por tres causas: el servicio estaba apagado; la IP de la PC cambió (`.31` → `.47`); y el firewall dejaba entrar a Python solo en redes públicas, mientras «DPE-OPT» es privada. Ahora `correr.py` avisa del cambio de IP y `preparar.py --actualizar-ip` lo corrige |
| Por definir | Cómo se llena la **hora de salida**. La **pantalla de TV** con una Mini PC, con los turnos y los avisos |

---

## 1. Arquitectura del corte

```
Celular del chofer ──HTTP──► Servicio de turnos (Python, esta PC)
                              SQLite: turnos, fotos, entregas
WMS de pruebas ──cada minuto──► transporte HTTP: API privada (clave en cabecera)
                               transporte DRIVE: puente de prueba (solo en el libro del clon)
  └─ WMS_Recepcion_Llegada ──► cola en Recepción ──► crearTareaConteo('Recepcion')
Cierre: extraer_wms.py declara la pestaña como OPCIONAL
```

**Transporte DRIVE (solo pruebas):**
- `turnos/puente.py` corre en esta PC. Deja cada turno nuevo (JSON y fotos) en una carpeta sincronizada por Drive para escritorio.
- El clon lee esa carpeta con el **mismo** código de recogida y escribe allí la confirmación.
- El puente confirma al servicio. Solo cambia el transporte.

---

## 2. Archivos

### Nuevos

| Archivo | Para qué |
|---|---|
| `turnos/servicio.py` | Aplicación web: página pública y API privada |
| `turnos/almacen.py` | SQLite: esquema, numeración de turnos, fotos, estado de entrega, límites |
| `turnos/validar.py` | Funciones puras: NCF, placa y motivo, fotos, chofer |
| `turnos/config.py` | Lee `turnos/.env` sin librerías externas |
| `turnos/plantillas/turno.html` | Formulario del chofer, todo en línea y sin CDN, con compresión de fotos en el navegador |
| `turnos/qr.py` | Genera el código de cada puerta y su QR en SVG |
| `turnos/correr.py` | Arranca el servicio en la red local con Waitress |
| `turnos/preparar.py` | Crea `turnos/.env` con una clave aleatoria, sin mostrarla, y la dirección local |
| `turnos/puente.py` | Transporte DRIVE de prueba (D1 = C) |
| `turnos/banco_turnos.py` | Banco del servicio, con el patrón `debe(...)` de los `banco_*.py` |
| `turnos/simular_wms.py` | Cliente que hace de WMS contra la API: recoge, baja fotos y confirma dos veces |
| `turnos/casos_validacion.json` | Casos de NCF y placa compartidos por el banco Python y las pruebas Node |
| `turnos/requirements.txt`, `turnos/.env.example` | Versiones fijas; nombres de variables sin valores |
| `WMS - CLON/Turnos_Logica.js` | Funciones puras del WMS. Se exporta a Node con `if (typeof module !== 'undefined')`, que Apps Script ignora |
| `WMS - CLON/Controller_Turnos.js` | Servidor: recogida, transportes, cola, atención, lectura de OC, rechazo, cancelación, registro manual |
| `WMS - CLON/View_Turnos.html`, `JS_Turnos.html` | Cola y modal de atención |
| `pruebas_wms/*.test.js`, `pruebas_wms/gas_falso.js`, `libro_base.js`, `servicio_de_prueba.py` | Pruebas Node, el Apps Script de mentira, el libro de prueba y el servicio real en un puerto libre. Van fuera de `WMS - CLON/` porque `clasp` sube toda subcarpeta (`skipSubdirectories: false`, sin `.claspignore`) |
| `cierre_semanal/banco_llegadas.py` | Banco del cierre con la pestaña y sin ella |
| `planificacion/etapa-02/oc-abiertas-antiguas.sql` y `.csv` | Consulta y listado para Compras (sección 7.2) |
| `planificacion/etapa-02/README.md`, `contrato-api.md`, `subida-produccion.md`, `resultados-pruebas.md` | Entregables finales |

### Modificados

| Archivo | Cambio |
|---|---|
| `WMS - CLON/WMS_Setup.js` | `WMS_Recepcion_Llegada` en el esquema, solo en el clon |
| `WMS - CLON/View_Recepcion.html` | Dos pestañas: «Cola de llegadas» y «Recepción sin turno», que es la pantalla de hoy sin cambios |
| `WMS - CLON/Controller_Logistica.js`, `JS_Logistica.html`, `View_Logistica.html` | REC de turno: transporte en solo lectura; no se rehace `Transporte_Datos` ni se escribe L (sección 6) |
| `cierre_semanal/extraer_wms.py` | `WMS_Recepcion_Llegada` en `OPCIONALES` y su llave `TurnoID` en `LLAVES` |
| `cierre_semanal/DICCIONARIO_DATOS.md` | Una fila para `stg` |
| `.gitignore` | `turnos/datos/` y `turnos/qr/`: base, fotos y QR no se versionan |

### No se tocan

- Producción: el proyecto `11tJfL…`, su libro y `C:\Users\Owner\Desktop\WMS`.
- `Controller_Recepcion.js` (D5).
- `Controller_Inventario.js`: `crearTareaConteo` se reutiliza tal cual.
- R04, `cargar.py` y `pareo.py`.

---

## 3. Pestaña `WMS_Recepcion_Llegada`

Una fila por turno. Se lee y escribe **por encabezado**, no por posición. Los textos que podrían parecer números (placa, NCF, factura, número de turno) se escriben como texto.

| Col | Nombre | Contenido |
|---|---|---|
| A | TurnoID | UUID del WMS (`Utilities.getUuid()`) |
| B | ServicioID | ID del turno en el servicio. Vacío si lo registró el encargado. Llave de idempotencia de la recogida |
| C | Origen | `QR` o `Encargado` |
| D | Puerta | Código de la puerta del QR. Hoy, el mismo almacén (D2) |
| E | Almacen | `101`, `202` o `203` |
| F | NumeroTurno | `12` para los QR; `M3` para los del encargado (serie aparte) |
| G | FechaTurno | `yyyy-MM-dd`, el día de la numeración |
| H | HoraLlegada | Fecha y hora que asigna el servicio al recibir el envío |
| I | Chofer | Texto |
| J | Placa | Mayúsculas y sin espacios; vacía si hay motivo |
| K | PlacaMotivo | Vacío, `No tiene placa`, `No se ve la placa` u `Otro` |
| L | PlacaMotivoTexto | Obligatorio solo con `Otro` |
| M | NCF | Normalizado |
| N | FacturaProveedor | Opcional |
| O | Fotos | JSON `[{id, url, nombre, bytes, sha256}]`; los archivos están en `DRIVE_FOLDER_ID`, sin compartir |
| P | Estado | `En espera`, `En atención`, `Atendido`, `Rechazado sin OC` o `Cancelado` |
| Q | Base | `DPE` (se mantiene para no cambiar el esquema después) |
| R | ProveedorID | ID en DPE |
| S | ProveedorNombre | Tal como va en la referencia de la REC |
| T | ProveedorRNC | De `TsupProveedores.RNC`, para la llave de duplicados |
| U | OC_JSON | `[{orden, fecha, referencia}]` |
| V | Productos_JSON | `[{articuloId, masterId, descripcion, orden, pendiente, vino, noEsperado}]`. Lo no marcado queda con `vino:false`, sin borrarse |
| W | ConteoID | La REC creada |
| X | AtendidoPor | `UsuarioID` del token de sesión |
| Y | AtencionInicio | Fecha y hora en que se tomó el turno |
| Z | AtencionFin | Fecha y hora de la REC, el rechazo o la cancelación |
| AA | MotivoCierre | Motivo de rechazo o de cancelación |
| AB | ClaveDuplicado | `RNC|NCF` normalizados; sin RNC, `DPE:ProveedorID|NCF` |
| AC | RecogidoEn | Fecha y hora en que el WMS lo trajo |
| AD | Actualizado | Última modificación |

**Comportamiento de la pestaña:**
- Solo la crea «Actualizar estructura» en el clon.
- La recogida **no la crea**: si falta, falla con un mensaje claro. Así, en producción no puede aparecer antes de que el cierre la declare.

---

## 4. Servicio de turnos

### 4.1 Página pública

**Dirección:**
- `GET /t/<puerta>-<código>`. El código es aleatorio, de 10 caracteres, uno por puerta, generado por `qr.py`.
- Las puertas son 101, 202 y 203.
- Un código desconocido da 404 sin pistas.

**Campos:**
- chofer;
- placa, o un motivo de la lista cerrada (`Otro` con texto obligatorio);
- NCF;
- factura (opcional);
- de 1 a 5 fotos con `accept="image/*" capture="environment"`.

**Envío:**
- **Fotos:** el navegador las reduce a 1600 px y JPEG 0.7 (entre 150 y 400 KB, y sin metadatos GPS). Si no puede comprimir, envía el original.
- **Un solo POST** multipart, por `fetch`, con progreso y reintento.
- **Sin duplicados:** lleva un `envio_id` (UUID del navegador). Un reintento con el mismo `envio_id` devuelve el **mismo** turno.
- **Respuesta:** «Turno N registrado», con la hora.

**Validaciones del servidor:**

| Regla | Detalle |
|---|---|
| NCF | Mayúsculas y sin espacios, y luego `^B\d{2}\d{8}$` (11) o `^E\d{2}\d{10}$` (13) |
| Placa | Placa no vacía **o** motivo válido. Las dos cosas a la vez no |
| Fotos | De 1 a 5; solo JPEG, PNG o WebP (por los primeros bytes); 3 MB por foto y 12 MB por envío (413) |
| Chofer | De 3 a 80 caracteres |

**Protección:**
- Límites por IP: 6 envíos por minuto y 30 por hora; 60 aperturas del formulario por minuto. Al pasarse → 429 con «intente en N s».
- Campo trampa para bots.
- La IP se guarda como huella (hash).

**Numeración:** por puerta y día local (UTC−4 fija, sin `tzdata`). El contador vive en SQLite, dentro de `BEGIN IMMEDIATE`.

### 4.2 API privada

Detalle en `contrato-api.md`.

- **Cabecera:** `X-Turnos-Clave`, comparada en tiempo constante.
  - Clave inválida o ausente → 401 con el mismo mensaje.
  - 10 fallos por minuto e IP → 429.
- **Formato:** JSON UTF-8, horas ISO con `-04:00`.

| Método y ruta | Qué hace | Respuestas |
|---|---|---|
| `GET /api/v1/turnos?estado=nuevo&puerta=101&limite=20` | Turnos sin confirmar, en orden de llegada. `estado` = `nuevo` (por omisión), `entregado` o `todos` | 200 `{turnos, hay_mas, hora_servidor}` |
| `GET /api/v1/turnos/<id>` | Un turno | 200 · 404 `no_existe` |
| `GET /api/v1/turnos/<id>/fotos/<foto_id>` | La foto en bytes, con `Content-Type` y `X-Sha256` | 200 · 404 |
| `POST /api/v1/turnos/<id>/confirmar` `{wms_id}` | Marca el turno como entregado | 200. Repetido con el mismo `wms_id`: 200 `repetido:true`. Con otro `wms_id`: 409 `ya_confirmado` |
| `GET /api/v1/salud` | Vivo y hora del servidor | 200 |

Turno: `{id, puerta, almacen, numero, fecha, llegada, chofer, placa, placa_motivo, placa_motivo_texto, ncf, factura, fotos:[{id, tipo, bytes, sha256}], estado, entregado_en, wms_id}`.

Errores: `{error:{codigo, mensaje, campos?}}` con 400 `datos_invalidos`, 401 `clave_invalida`, 404 `no_existe`, 409 `ya_confirmado`, 413 `muy_grande`, 415 `no_es_imagen`, 429 `demasiados_intentos` y 500 `error_interno`.

### 4.3 Almacenamiento

SQLite en `turnos/datos/turnos.sqlite`, fuera de git. Tablas:
- `puertas`: puerta, almacén, código, activa;
- `contadores`;
- `turnos`, con `envio_id` único;
- `fotos`: BLOB y sha256;
- `intentos`.

Las fotos se borran del servicio 30 días después de entregadas (configurable).

---

## 5. WMS de pruebas

### 5.1 Recogida automática: `turnosRecoger()`, disparador cada minuto

1. **Condiciones para correr:**
   - `TURNOS_ACTIVO` tiene que ser `SI`;
   - tiene que estar dentro de `TURNOS_HORARIO` (por omisión `L-V 07:00-19:00`). Si no, sale sin llamar a nada.
2. **Transporte** según `TURNOS_TRANSPORTE`:
   - `HTTP` (por omisión): `UrlFetchApp` contra `TURNOS_URL`, con `TURNOS_API_CLAVE`.
   - `DRIVE`: carpeta `TURNOS_PUENTE_CARPETA`. **Si el libro activo no es el del clon** (id fijo en el código), sale con error y no lee nada.
3. **Bloqueos:**
   - la corrida entera toma `LockService.getDocumentLock()` con `tryLock`; si otra sigue en curso, esta sale;
   - las escrituras de filas toman `getScriptLock()` brevemente, el mismo bloqueo que usan las acciones de la pantalla.
4. **Pide hasta 20 turnos.** Para cada uno:
   - si ya hay una fila con ese `ServicioID`, solo confirma;
   - si no: baja las fotos, las guarda en `DRIVE_FOLDER_ID` **sin compartir** y escribe la fila con `TurnoID = Utilities.getUuid()`;
   - la existencia se vuelve a comprobar dentro del bloqueo de escritura;
   - después confirma.
5. **Si falla una foto,** no escribe ni confirma: se reintenta al minuto siguiente.
6. **Si falla la confirmación,** la próxima corrida encuentra la fila y vuelve a confirmar.
7. **Límite de tiempo:** corta a los 4 minutos.
8. **Estado para la cola:** guarda en `CacheService` la última corrida correcta y el último error, para mostrar «servicio sin respuesta desde HH:MM».
9. **Disparador:** `turnosSincronizarDisparador()` deja el disparador como dice `TURNOS_ACTIVO`: lo instala con `SI` y lo quita con cualquier otro valor. Es idempotente. Si alguien la llama desde el navegador, solo puede alinear el disparador con la propiedad.

### 5.2 Lectura de OC (101, 202 y 203; solo DPE)

**Reglas del SIC:** sin CTE ni `--`, subconsultas en el FROM y fechas `'YYYYMMDD'`. Se usa el prefijo `config.dbDpe` del servicio SOAP actual.

**Filtro:**
- `Estado = 'Abierta'`, del proveedor y la sucursal, sin límite de fecha;
- **con oferta (D9):** se toma la línea si (Cantidad + CantidadOferta) − (Cantidad + CantidadOferta de las entradas con ese `OrdenID` y artículo) > 0.01;
- el catálogo y los factores salen de DPE, como en `getDatosArticulosBatch`.

**Proveedor:** la lista de hoy (DPE). El RNC se lee al elegirlo.

**OC antiguas:** las de más de `TURNOS_OC_PLEGAR_DIAS` (180) se muestran plegadas en «OC antiguas (N)».

**Lo pendiente**, por OC y master, en unidades del master (función pura `calcularPendiente`):
- **Pendiente del SIC** = lo de arriba × factor.
- **Menos lo que está en REC no canceladas sin entrada en el SIC**, es decir, con `EntradaERP_Datos` vacío y sin `Exportado ERP`:
  - se cruza por `Metadata_Ordenes` y master;
  - se descuenta lo recibido de Logística (col Q) si existe; si no, lo esperado (col F);
  - las REC nuevas guardan `{orden, cantidad}`, y los lectores actuales solo leen `orden` (`cargar.py:1242-1243`, `Controller_AuditoriaRecepciones.js:99`);
  - en las REC viejas, con varias OC y sin cantidad por OC, el descuento se reparte de la OC más vieja a la más nueva.

### 5.3 Cola y atención

**Ubicación:** en la vista Recepción, pestaña «Cola de llegadas». Usa el permiso `recepcion`.

**Reglas comunes a todas las funciones nuevas:**
- Exigen el token de sesión: el usuario sale del token.
- El almacén se valida contra el token, y la vista contra `WMS_Usuarios`.
- Las internas terminan en `_`.

| Acción | Función | Reglas del servidor |
|---|---|---|
| Ver la cola | `turnosCola(token, almacen)` | En espera y en atención, en orden de llegada, con los minutos de espera y quién atiende, y el estado del servicio |
| Atender | `turnoAtender(token, turnoId)` | Con bloqueo: de `En espera` a `En atención` |
| Ver una foto | `turnoFoto(token, turnoId, i)` | Base64 de la foto en Drive (no es pública) |
| Soltar | `turnoSoltar(token, turnoId)` | De `En atención` a `En espera`. Solo quien atiende, o un ADMIN |
| Ver OC | `turnoOCs(token, turnoId, proveedorId)` | Sección 5.2 |
| Crear la REC | `turnoCrearREC(token, turnoId, selección)` | Detalle debajo |
| Rechazar | `turnoRechazarSinOC(token, turnoId, nota)` | A `Rechazado sin OC`. Correo a los activos con rol `COMPRAS` y ese almacén, con datos, enlace y foto adjunta |
| Cancelar | `turnoCancelar(token, turnoId, motivo)` | Desde `En espera` o `En atención`, con motivo |
| Registrar sin QR | `turnoRegistrarManual(token, almacen, datos)` | Origen `Encargado`, serie `M`, mismas validaciones |

**`turnoCrearREC`, en este orden:**
1. **Lectura de OC** en el servidor, fuera del bloqueo. Los productos marcados tienen que pertenecer a las OC elegidas.
2. **Dentro del bloqueo:** el turno tiene que estar `En atención` por ese usuario.
   - Si ya tiene `ConteoID`, no se crea otra REC: se termina lo que falte con la existente.
   - Se busca un duplicado: si otro turno no cancelado tiene la misma `ClaveDuplicado`, se bloquea y se devuelve el existente.
3. **Ítems** (función pura `armarItemsREC`):
   - solo los marcados, con esperado = lo pendiente y `ordenes: [{orden, cantidad}]`;
   - los no esperados, con esperado 0.
4. **Creación:** `crearTareaConteo('Recepcion', 'REC - <nombre> - dd/MM', ítems, almacén, uid)`.
5. **El `ConteoID` se escribe en el turno de inmediato,** con `flush`, antes de todo lo demás. Un reintento nunca crea una segunda REC.
6. **Transporte:** `Transporte_Datos` = `{placa, chofer, docs:[NCF, factura], fotos:[url…], turno, llegada, placa_motivo}`.
7. **No esperados:** comentario en la col L de sus líneas: «No esperado – pendiente de autorización de Compras». Si comparten master con un producto de la OC: «Incluye no esperado: <código>».
8. **Cierre del turno:** `Atendido`, con proveedor, OC, productos (incluidos los «no vino») y hora.

**La col L (`HoraLlegada`) de la REC no se escribe** (D8).

### 5.4 Estados del turno

| De → A | Quién | Cómo |
|---|---|---|
| (nuevo) → En espera | El servicio, por la recogida | `turnosRecoger` |
| (nuevo) → En espera | Encargado con vista `recepcion` en ese almacén | `turnoRegistrarManual` |
| En espera → En atención | Encargado | «Atender» |
| En atención → En espera | Quien atiende, o un ADMIN | «Soltar» |
| En atención → Atendido | Quien atiende | «Crear REC» |
| En atención → Rechazado sin OC | Quien atiende | «Rechazar: sin OC» |
| En espera o En atención → Cancelado | Encargado | «Cancelar», con motivo |
| Atendido → Cancelado | Solo ADMIN, y solo si su REC está `Cancelado` | Para no dejar el NCF bloqueado |

---

## 6. Cambios en Logística

**Cómo se detecta una REC de turno:** en el servidor, buscando su `ConteoID` en `WMS_Recepcion_Llegada`.

**Servidor:**
- `getRecepcionesPendientesLogistica` agrega `turno: {numero, llegada, chofer, placa, placaMotivo, ncf, factura}`.
- `guardarLogisticaAlmacen`, en una REC de turno:
  - **no** escribe la col L;
  - **no** rehace `Transporte_Datos`: solo agrega las fotos nuevas a `fotos`;
  - escribe M, Q y K como hoy;
  - el historial lleva los datos **del turno**.

**Pantalla:** campos de transporte en solo lectura, con la etiqueta «Turno N · QR». La validación «Falta Placa» (`JS_Logistica.html:291`) no se aplica a esas REC.

**Las REC de la vía actual no cambian.**

---

## 7. Cierre y listado para Compras

### 7.1 Cierre

- **`extraer_wms.py`:** `OPCIONALES` incluye `"WMS_Recepcion_Llegada"`, y `LLAVES` gana `"WMS_Recepcion_Llegada": ["TurnoID"]`.
- **`DICCIONARIO_DATOS.md`:** una fila `stg.wms_llegada`.
- **`banco_llegadas.py`:**
  - una instantánea con la pestaña y otra sin ella. Las dos se revisan sin reparos y se extraen con estado `ok`, en una carpeta temporal;
  - control negativo: `WMS_Otra` sin declarar sí da error.
- **R04** no cambia.

### 7.2 `oc-abiertas-antiguas.csv`

**Qué entra:** todas las OC `Abierta` con pendiente (regla D9) y más de 180 días, de 101, 202 y 203. Solo SELECT.

**Columnas:**
- almacén;
- proveedor (ID y nombre);
- OC;
- fecha;
- líneas pendientes;
- cantidad pendiente (con oferta);
- monto pendiente.

**Monto pendiente:** = (Cantidad − Cantidad recibida) × Costo de la línea, solo con `Costo > 0`; sin ITBIS. La oferta no suma monto porque no se paga. Si ninguna línea trae costo, el monto queda vacío.

---

## 8. Plan de pruebas

| Capa | Archivo | Qué cubre |
|---|---|---|
| Servicio | `turnos/banco_turnos.py` | Tabla compartida de NCF; placa y motivo; fotos; numeración por puerta y día, con cambio de día y 20 hilos simultáneos; `envio_id` repetido; límites con 429; API sin clave, con clave errada y buena; entrega única (reconfirmar = 200, otro `wms_id` = 409) |
| Servicio y puente | `turnos/simular_wms.py` | Ciclo completo dos veces, sin duplicar. Caída entre escribir y confirmar. Puente DRIVE ida y vuelta en una carpeta temporal |
| Lógica del WMS | `pruebas_wms/turnos_logica.test.js` | Validaciones con los mismos casos; `calcularPendiente`: entradas del SIC, **oferta en la OC y en las entradas**, REC abierta, recibido de Logística, REC cancelada o con entrada ignorada, factor, REC vieja con varias OC; `armarItemsREC`; clave de duplicado; estados; horario (sábado fuera); plegado de OC; destinatarios de Compras |
| WMS contra servicio | `pruebas_wms/recoger.test.js` | `Controller_Turnos.js` real con `gas_falso.js`, contra un servicio falso y contra el servicio Python en esta PC: una fila por turno, fotos una vez, confirmación, falla de foto, falla de confirmación, DRIVE fuera del libro del clon rechazado |
| Atención | `pruebas_wms/atencion.test.js` | `turnoCrearREC` con el `crearTareaConteo` real: REC con la referencia de siempre y `Transporte_Datos` lleno; **reintento después de crear la REC no crea otra**; duplicado proveedor+NCF bloqueado; rechazo con correo a COMPRAS; estados prohibidos; Logística de una REC de turno no pisa L ni el transporte |
| Pantalla | `pruebas_wms/render_cola.test.js` | Armado de la cola y del modal con un DOM de mentira |
| Cierre | `cierre_semanal/banco_llegadas.py` y `banco_extraccion.py` | Sección 7.1 |
| Celular | Manual | Formulario, cámara, turno con número y hora; NCF inválido y placa vacía sin motivo, rechazados |
| Clon | Manual, después del push | OC de más de 30 días; OC antigua plegada; entrega parcial; no esperado; NCF repetido; chofer sin placa; rechazo con correo; Logística en solo lectura; la misma OC no ofrecida dos veces |

Resultados en `planificacion/etapa-02/resultados-pruebas.md`.

---

## 9. Librerías de Python

Aprobadas: Flask 3.x, Waitress 3.x y segno 1.6.x, en `turnos/.venv`.

**Instaladas el 13/10/2026** con Python 3.14.7. Son las versiones estables más recientes (consulta previa con `pip index versions`), fijadas en `turnos/requirements.txt`:

| Librería | Versión |
|---|---|
| Flask | 3.1.3 |
| Waitress | 3.0.2 |
| segno | 1.6.6 |
| Werkzeug (dependencia de Flask) | 3.1.9 |
| Jinja2 (dependencia de Flask) | 3.1.6 |
| MarkupSafe (dependencia de Flask) | 3.0.4 |
| itsdangerous (dependencia de Flask) | 2.2.0 |
| click (dependencia de Flask) | 8.5.0 |
| blinker (dependencia de Flask) | 1.9.0 |

Todas corren en 3.14. MarkupSafe trae su aceleración en C para 3.14.

---

## 10. Cuotas de Apps Script (estimación con `L-V 07:00-19:00`)

**Supuestos:**
- 40 turnos por día hábil, con 2 fotos cada uno;
- el disparador corre cada minuto todo el día, y fuera de horario sale de inmediato.

| Concepto | Día hábil | Sábado o domingo | Semana | Límite diario (Workspace / gratuita) |
|---|---|---|---|---|
| Corridas del disparador | 1,440 (720 en horario) | 1,440 (0 en horario) | 10,080 | Sin límite propio |
| Llamadas `UrlFetch` | 720 listas + 40 × 3 = ~840 | 0 | ~4,200 | 100,000 / 20,000 |
| Tiempo de disparadores | 720 × 1.5 s + 720 × 0.2 s + 40 × 5 s ≈ **24 min** | 1,440 × 0.2 s ≈ **5 min** | ~2 h 10 min | 6 h / 90 min por día |
| Correos | Pocos (rechazos) | 0 | — | 1,500 / 100 destinatarios |

**Pendiente de medir en producción:** el exportador corre cada ~10 min y su tiempo se suma al de los disparadores. Hay que medirlo antes de subir.

---

## 11. Riesgos

1. **Google no llega a esta PC.** El tramo HTTP del clon se prueba recién con el servidor (D1 = B), antes de producción.
2. **OC eternas.** Cientos de OC abiertas desde 2020. Se mitiga con el plegado y con el listado para Compras.
3. **Correos reales desde el clon** (D7). Cambia los correos del clon antes de la prueba manual.
4. **Fotos con NCF y RNC.** Quedan privadas, pero el exportador lleva sus enlaces en la instantánea.
5. **Cuotas de producción:** se suman al exportador.
6. **Concurrencia.** Se resuelve con `LockService` y con el estado `En atención` a nombre de un usuario.
7. **Consolidación por master** de un no esperado (sección 5.3, paso 7).
8. **Lo pendiente de REC viejas** se reparte por antigüedad, porque no guardaban cantidad por OC.
9. **La hora depende del reloj** de la máquina del servicio.
10. **El NCF se valida solo por forma**, no contra la DGII.
11. **El puente DRIVE es código de prueba** que queda en el proyecto. Lo frena el id del libro: en producción sale con error.

---

## 12. Decisiones

Todas resueltas; ver la sección 0.3.

---

## 13. Lo que necesito de ti

Te aviso **en el momento**, con el paso exacto:
1. **Firewall:** al levantar el servicio en la red.
2. **Clave:** copiar `TURNOS_API_CLAVE` de `turnos/.env` a las propiedades del clon.
3. **Carpeta del puente:** crearla y compartirla con la cuenta del clon.
4. **Propiedades del clon:** `TURNOS_TRANSPORTE`, `TURNOS_PUENTE_CARPETA`, `TURNOS_ACTIVO`, `TURNOS_HORARIO`, `TURNOS_OC_PLEGAR_DIAS` y `TURNOS_URL` (este último, solo con HTTP).
5. **`clasp login` con la cuenta del clon** antes del push.
6. **Correos de prueba en el clon:** antes de la prueba manual.

---

## 14. Orden de trabajo

1. Cierre: `OPCIONALES` y su banco.
2. Listado `oc-abiertas-antiguas.csv`.
3. Servicio: validaciones, SQLite, página, API, QR, puente, banco y simulador.
4. Lógica pura del WMS con sus pruebas Node.
5. Recogida y atención con `gas_falso.js`, contra el servicio falso y el real.
6. Pantallas: cola, atención y Logística, con su prueba de armado.
7. Push al clon: evidencia de la regla 2 y tu visto bueno; después, la prueba manual.
8. Documentos.

Un commit pequeño por paso, sin push al remoto.
