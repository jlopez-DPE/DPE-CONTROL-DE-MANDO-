# Etapa 2 · Corte 1 · Resultados de las pruebas

Rama `corte-1-turnos`. Pruebas corridas el 13/10/2026 en esta PC: Python 3.14.7 y Node v24.19.0.

## Resumen

| Prueba | Comando | Resultado |
|---|---|---|
| Cierre: pestaña opcional | `python cierre_semanal\banco_llegadas.py` | **16 de 16** |
| Cierre: extracción de siempre | `python cierre_semanal\banco_extraccion.py` | **39 de 39** (sin cambios) |
| Servicio | `turnos\.venv\Scripts\python turnos\banco_turnos.py` | **68 de 68** |
| Servicio contra un WMS simulado, y puente DRIVE | `turnos\.venv\Scripts\python turnos\simular_wms.py` | **16 de 16** |
| WMS: lógica, recogida, atención, Logística y pantallas | `node --test "pruebas_wms/*.test.js"` | **47 de 47** (20 s) |
| Navegador real, contra el servicio en esta PC | Navegador integrado, tamaño celular | Formulario, validaciones y turno registrado (ver abajo) |
| Celular en la red de esta PC | Manual | **Pendiente**: hay que aceptar el firewall de Windows |
| Recorrido en el clon | Manual | **Pendiente**: push al clon con tu visto bueno, `clasp` con la cuenta del clon |

## Lo que prueba cada banco

### Cierre (`banco_llegadas.py`)

- La pestaña está en `OPCIONALES`, su llave es `TurnoID` y no está en `ESQUEMA`.
- Instantánea sin la pestaña → `ok`.
- Con dos turnos → `ok`; se cargan los 2 turnos y las 29 columnas, por nombre de encabezado.
- Con la pestaña vacía → `ok`.
- La comparación entre extracciones usa `TurnoID`: de 2 a 3 turnos da 1 nuevo, 0 cambiados y 0 desaparecidos.
- **Control negativo:** una pestaña `WMS_Otra` sin declarar sí deja la extracción en `error`.
- El registro real de `data/stg/wms` no se toca.

### Servicio (`banco_turnos.py`)

- **Casos compartidos con el WMS:** 14 de NCF y 13 de placa. Más el tipo de imagen por los primeros bytes.
- **El formulario** solo existe con el código de la puerta. Lleva cabeceras de seguridad y no carga nada de afuera. Las puertas son 101, 202 y 203 (102 y 204 no).
- **Numeración:**
  - turno con número y hora; los números van por puerta;
  - al otro día se vuelve a 1;
  - 20 envíos a la vez reciben del 1 al 20, sin repetir.
- **Reintento:** el mismo `envio_id` devuelve el mismo turno (201 y luego 200 con `repetido`).
- **Rechazos del servidor:**

  | Caso | Respuesta |
  |---|---|
  | NCF inválido | 400 |
  | Placa vacía sin motivo | 400 |
  | «NO TIENE» escrito como placa | 400 |
  | Placa y motivo juntos | 400 |
  | «Otro» sin texto | 400 |
  | Motivo fuera de la lista | 400 |
  | Sin foto | 400 |
  | Archivo que no es imagen | 415 |
  | Foto muy pesada | 400 |
  | Seis fotos | 400 |
  | Sin nombre | 400 |
  | Envío de 400 KB contra un tope de prueba más bajo | 413 |
  | Campo trampa lleno | 400 |
  | `envio_id` inválido | 400 |
  | Código de puerta equivocado | 404 |

- **Límites por IP:**
  - el 7.º envío en un minuto da 429, con `reintentar_en`; otra IP no se afecta;
  - el 31.º envío en una hora da 429;
  - la 61.ª apertura del formulario en un minuto da 429.
- **API:**
  - sin clave → 401; con clave errada → 401 con el mismo mensaje; la clave distingue mayúsculas;
  - sin clave configurada en el servicio, nada pasa;
  - 10 claves erradas en un minuto bloquean esa IP.
- **Entrega única:**
  - se lista en orden de llegada y con `-04:00`;
  - las fotos llegan íntegras (sha256);
  - confirmar da 200; reconfirmar con el mismo `wms_id`, 200 `repetido`; con otro `wms_id`, 409.
- **Retención:** a los 30 días de entregado el turno, sus fotos se retiran del servicio.
- **Log:** no lleva nombre, placa, NCF ni IP.

### Servicio contra un WMS simulado y puente (`simular_wms.py`)

- **Dos vueltas:** la segunda no trae nada.
- **Caída entre escribir la fila y confirmar:** la vuelta siguiente reconfirma sin escribir otra fila.
- **Puente DRIVE ida y vuelta:**
  - exporta;
  - no repite;
  - el lector escribe `confirmados/`;
  - el puente lo pasa al servicio y archiva en `hecho/`.

### WMS (`pruebas_wms/*.test.js`)

Corren el código **real** de `WMS - CLON` (incluidos `crearTareaConteo`, `guardarLogisticaAlmacen` y `getRecepcionesPendientesLogistica`) en un Apps Script de mentira (`gas_falso.js`). Su hoja en memoria convierte en número un texto que lo parece, como Sheets.

**`turnos_logica.test.js`** (19 pruebas):
- validaciones con los casos de Python;
- horario `L-V 07:00-19:00`: sábado y domingo quedan fuera;
- tabla de estados;
- clave RNC|NCF;
- referencia `REC - <nombre> - dd/MM`;
- lo pendiente:
  - **oferta** pendiente, completa, de más y parcial;
  - factor;
  - REC abierta, parcial, cancelada y con entrada;
  - cantidad por OC; reparto de una REC vieja de la OC más vieja a la más nueva;
- OC plegadas;
- armado de la REC: el plato no marcado queda «no vino», no esperados comentados, y lo que manda el navegador se rechaza si no cuadra;
- la consulta del SIC no lleva CTE, `--` ni fecha límite;
- destinatarios de Compras.

**`recoger.test.js`** (10 pruebas):
- **Una sola vez:** trae cada turno una vez, con su foto privada en la carpeta de Logística, y confirma con el `TurnoID`.
- **Fallas:**
  - foto que falla: no escribe, no deja archivos sueltos y entra al minuto siguiente;
  - foto incompleta (sha256 distinto): se rechaza;
  - confirmación que falla: se reconfirma sin duplicar la fila.
- **Texto:** placa, NCF y número quedan como texto.
- **No escribe** fuera de horario, inactivo, sin la pestaña ni con un almacén que no recibe turnos (102).
- **Disparador:** sigue a `TURNOS_ACTIVO`, sin duplicar.
- **Puente DRIVE:** fuera del libro del clon sale con error sin leer nada; en el libro del clon funciona.
- **Contra el servicio Python real, levantado en un puerto libre de esta PC:**
  - dos turnos registrados por la página (uno sin placa, con su motivo), recogidos y confirmados;
  - la segunda vuelta no trae nada;
  - el servicio guarda el `TurnoID` de cada fila;
  - con otra clave, 401.

**`atencion.test.js`** (12 pruebas):
- **Registro sin QR:** serie M y permisos por almacén.
- **Cola:** en orden de llegada, con la espera y quién atiende.
- **Atender y soltar:** solo quien atiende, o un ADMIN.
- **OC:** con oferta, la antigua plegada y el umbral desde la propiedad.
- **REC creada:**
  - referencia de siempre, solo lo marcado;
  - `Transporte_Datos` lleno y la **col L vacía**;
  - comentario del no esperado;
  - turno `Atendido`.
- **La misma OC no se ofrece dos veces:** el servidor lo rechaza aunque la pantalla lo mande.
- **Proveedor + NCF repetido** (el NCF escrito distinto): se bloquea y no crea REC. El mismo NCF de otro proveedor, sí pasa.
- **Reintento después de crear la REC** (falla simulada justo después): **no crea una segunda REC**, termina con la misma y deja escrito el transporte.
- **Rechazo sin OC:** el correo va solo al COMPRAS activo del 101, con el motivo de la placa.
- **Cancelar:**
  - pide motivo;
  - un turno atendido solo lo cancela un ADMIN, y solo con su REC cancelada;
  - después de cancelarlo, el NCF queda libre.
- **Logística:**
  - la REC de turno trae los datos del turno;
  - al guardar no pisa la col L ni el transporte, pero sí guarda salida, recibido y avería;
  - el historial lleva los datos del turno;
  - la vía de siempre sigue escribiendo L y el JSON como hoy;
  - sin placa, el historial dice «Sin placa: No se ve la placa».

**`render_cola.test.js`** (6 pruebas):
- corre los `<script>` reales de `JS_Turnos.html` y `JS_Logistica.html` con un DOM de mentira;
- cola, OC y productos;
- recorrido completo: cola → atender → proveedor → OC → productos → crear REC, con el token y la selección exacta;
- los avisos antes de llamar al servidor;
- el duplicado mostrado;
- el 102 sin turnos y el registro sin QR con errores por campo;
- Logística en solo lectura, sin exigir placa al turno y exigiéndola en la vía de siempre.

## Lo que encontraron las pruebas (y se corrigió)

1. **Confirmación sin `Content-Type`.** El simulador de Apps Script no pasaba el `contentType` de `UrlFetchApp` como cabecera `Content-Type`, como sí lo hace Google, y el servicio rechazaba la confirmación. Se corrigió el simulador, y el servicio ahora lee el JSON aunque falte la cabecera.
2. **«Soltar» sobre un turno ya atendido** daba un mensaje confuso porque se miraba la REC antes que el estado. Se reordenó.
3. **Reescribir una fila entera** volvía número una placa como «123456». Ahora los valores previos de las columnas de texto también llevan el apóstrofo.

## Navegador real, contra el servicio en esta PC (13/10, 15:28)

Navegador integrado, tamaño celular (375 × 812), página `/t/101-<código>`:

- **Vacío** → «Escriba el nombre del chofer», «Falta la placa…», «Falta el NCF», «Falta la foto de la factura».
- **«NO TIENE» como placa y NCF `B0100`** → «Eso no parece una placa…» y el formato del NCF.
- **Con chofer, motivo «No se ve la placa», NCF `b01 0000 0777`, factura y una foto de 2400 × 1800** → «Turno 1 · Almacén 101 · llegada 15:28».
- **En el servicio:** placa vacía, motivo «No se ve la placa», NCF `B0100000777`, una foto, estado `nuevo`.
  - La foto de prueba (colores planos, 121 KB) quedó en PNG, porque la versión comprimida pesaba más. Con una foto real de cámara, la comprimida siempre es más chica y se usa esa.

## Ajustes del 14/10 (sin NCF, fotos sin tope, OC por mes)

| Prueba | Resultado |
|---|---|
| `banco_llegadas.py` | 16 de 16 |
| `banco_extraccion.py` | 39 de 39 |
| `banco_turnos.py` | **71 de 71** (+3) |
| `simular_wms.py` | 16 de 16 |
| `node --test "pruebas_wms/*.test.js"` | **47 de 47** |

**Lo nuevo que prueban:**
- **Documento de factura:** casos compartidos con el WMS (11 de validación y 4 de la llave). Sin documento, o con caracteres raros, se rechaza.
- **Fotos:** doce fotos se aceptan; con `TURNOS_FOTOS_MAX=3`, cuatro se rechazan.
- **El turno ya no lleva NCF.** La base vieja retira la columna sola: comprobado en la base local, que conserva sus turnos.
- **OC por mes** (`turnosRestarMeses`, `turnosOCsDesde`):
  - el corte a un mes, cruzando el año, en fin de mes y en año bisiesto;
  - el último mes, luego dos meses, luego todas, con el conteo de las que quedan antes;
  - en el servidor, un valor raro cuenta como un mes.
- **Factura repetida:** la misma factura escrita distinto (`9054 1310`) se bloquea; la de otro proveedor pasa.
- **Pantalla:**
  - el botón pide un mes más y conserva lo marcado;
  - la búsqueda de no esperados muestra el resultado en la lista y escapado;
  - el no esperado elegido llega a `turnoCrearREC`.

**Navegador real, contra el servicio en esta PC** (14/10, 14:51):
- la página ya no tiene NCF;
- vacía, pide chofer, placa, documento de la factura y foto;
- con siete fotos y la factura `  6231-2333 ` → «Turno 1 · Almacén 101 · llegada 14:51»;
- el botón de fotos sigue activo.

**Clon:** @79, igual a la rama. Respecto de @78 cambian solo 5 archivos.

## Corte 1.1 (15/10/2026): empresa, hora estimada, llamado, salida por QR y pantalla

Rama `corte-1-1`. Corridas el 15/10 en esta PC.

| Prueba | Comando | Resultado |
|---|---|---|
| Cierre: pestaña opcional | `python cierre_semanal\banco_llegadas.py` | **16 de 16** |
| Servicio (lo de siempre + fotos por partes + llave) | `turnos\banco_turnos.py` | **77 de 77** |
| Servicio, corte 1.1 | `turnos\banco_corte11.py` | **75 de 75** |
| Estimador y parámetros | `turnos\banco_estimador.py` | **49 de 49** |
| Recalibración (D16) | `turnos\banco_recalibrar.py` | **16 de 16** |
| WMS simulado y puente DRIVE | `turnos\simular_wms.py` | **30 de 30** |
| WMS: lógica, recogida, atención, Logística y pantallas | `node --test "pruebas_wms/*.test.js"` | **65 de 65** (22 s) |
| Navegador real, contra un servicio de prueba desechable | Navegador integrado | Formulario con empresa, búsqueda «pla», vista del turno con hora, llamado en pantalla (ver abajo) |

**Lo nuevo que prueban:**
- **Llave de factura** (D11, D12): 17 formatos reales de la instantánea; `0009744` y `9744` son la misma; `NO TIENE`, `CONDUCE`, `0000` se rechazan.
- **Fotos por partes:** 30 fotos entran a la cola en la primera vuelta y se completan en tres (12 + 12 + 6); dos de 5 MB llenan el cupo de peso y el turno siguiente igual entra; una foto que falla no deja nada a medias; el servicio conserva las fotos hasta tenerlas todas; el puente las borra por partes; contra el servicio Python real, 15 fotos en dos vueltas.
- **Estimador:** cola vacía, uno en atención (con y sin salida), capacidad 1 y 2, almuerzo, cierre con y sin el interruptor, sábado, domingo y feriado (salta al siguiente hábil), redondeo a 5 y a 10, proveedor con y sin muestra, tamaño, sin parámetros y sin duraciones; `almacenes.json` entregado valida con 9 horarios en blanco; relectura al cambiar el archivo; archivo roto conserva lo último válido.
- **Servicio:** lista de proveedores y búsqueda (2 letras nada, 3 letras hasta 8, con tildes, nunca todas, 429 a la 21.ª); registro con empresa elegida o escrita; hora estimada guardada; cookie HttpOnly y token con firma (tocado → 404; de otra puerta → 404; de antier → 404); «me voy» solo en espera; eventos (llamado, atendido, salida) idempotentes; salida por QR solo atendido y sin pisar la del WMS; `sincronizar` entrega cambios con cursor y repara estados; D13: fuera de horario da turno y lo marca, con el interruptor niega y registra el intento; sábado y feriado; la pantalla: sin chofer, placa ni factura, con el llamado y las llegadas probables filtradas por la ventana P75.
- **Recalibración:** 31 completos recalibran la base general y el 101 (27); el 202 con 4 conserva lo anterior; el proveedor con 5 entra; 15 no tocan nada; el reporte mide el error; respaldo en `duraciones.anterior.json`.
- **WMS:** siete columnas al final y encabezados que se agregan a una pestaña vieja; cada acción avisa al servicio (y los sin QR no); si el servicio no responde la acción se hace igual; `turnoSalida` escribe pestaña, col. M e historial; Logística ve la salida en solo lectura y no la pone; la recogida sincroniza en una llamada, aplica `me_voy` y `salida` una sola vez (cursor), guarda los avisos; la lista de proveedores sale por almacén cada 15 min y el SIC caído no detiene la recogida; por DRIVE: `estado/cola.json`, `eventos/`, `cambios/` (se tiran al aplicar), `proveedores/`, `avisos.json`; la cola trae «En patio», avisos y las marcas; las pantallas pintan «Dice venir de», «est. HH:MM», «Fuera de horario», «En patio» y «El chofer dijo».

**Navegador real** (15/10, servicio desechable en el puerto 8099, base temporal): el formulario con el campo de empresa; «pla» trae PLASTIFAR SA y al elegirla queda «✓ PLASTIFAR SA»; con el token guardado, la página vuelve como «Turno 1 · Almacén 101 · llegada 09:50 · PLASTIFAR SA · No hay camiones antes que usted · Le podemos atender a las 10:00 aprox. · En espera» con «Me voy sin ser atendido»; tras el evento `llamado`, «¡Turno 1: pase a recepción!» en verde y el título de la pestaña cambia.

## Recorrido en el clon (corte 1.1, 15/10/2026, V40 @82)

Clon en **V40 @82** (@80 el corte, @81 los ajustes del visto bueno, @82 `turnosProbarRecogida` para ver el resultado en el editor). Transporte **DRIVE** por `G:\Mi unidad\Turnos puente` (id `1G8veP_1Jo2…`), compartida con la cuenta del clon; fotos en una carpeta de pruebas nueva (`DRIVE_FOLDER_ID`); correos de `WMS_Usuarios` del clon cambiados por el usuario antes de los pasos que mandan correo.

| Paso | Resultado |
|---|---|
| **0. Preparación** | `turnosProbarRecogida` en el editor, 11:59: `{"vistos":0,"escritos":0,"confirmados":0,"fotosCompletadas":0,"cambios":0,"proveedores":3,"errores":[]}` (53 s: las tres consultas al SIC). Las listas llegaron por Drive al puente y al servicio: **101 → 30 proveedores (9 con OC reciente), 202 → 9 (3), 203 → 12 (2)**, iguales a los conteos de Q0 del plan. El puente las importó en dos vueltas (30 y 21). El disparador de cada minuto no estaba instalado (faltó correr `turnosSincronizarDisparador`); con él, la recogida automática corre cada minuto (`estado/cola.json` se reescribe) |
| **1. Registro con empresa y hora estimada** (celular) | 12:05: QR del 101, «pla» → PLASTIFAR SA, 7 fotos. La página dio **«Turno 1 · 12:10 · No hay camiones antes que usted»** (12:05 redondeado a 10; sin cierre cargado todavía). El turno llegó al WMS con `ProveedorChofer` 8, `EmpresaTexto` PLASTIFAR SA, `HoraEstimada` 12:10, y las 7 fotos completas en una vuelta (`fotosCompletadas: 0` porque cupieron en el cupo) |
| **6. «Me voy sin ser atendido»** (celular) | 12:06 un segundo turno (GRUPO PPF, hora 14:20: 12:10 + 130 min de PLASTIFAR); 12:09 «Me voy» desde el celular: el servicio lo canceló (`cancelado_por: chofer`) y emitió el cambio. **Hallazgo:** el chofer se fue **antes** de que el WMS tomara el turno; el JSON del puente era anterior y el turno nació «En espera» en el WMS, y el cambio llegó cuando la fila aún no existía. Corregido en @83: la fila nace Cancelado si el servicio lo trae así, y el servicio no cede si el WMS insiste en «en espera» (vuelve a emitir `me_voy`); lo mismo para la salida por QR. En la cola del clon el turno 2 quedó **Cancelado · Se fue sin ser atendido** a las 12:22 |
| Observación | El WMS no puede tirar los archivos de `cambios/` (son de otra cuenta en Drive): el puente los retira a los 10 minutos; el servicio vuelve a emitir lo que el WMS no haya aplicado |
| **2. Llamado en el celular** | «Atender» el turno 1 a las 12:28:55 (el modal abrió con las 7 fotos y PLASTIFAR preseleccionado). El evento `llamado` cruzó Drive en **3 min 23 s** (llegó al servicio 12:32:18) y el celular cambió a «¡Turno 1: pase a recepción!» con vibración en la siguiente consulta (cada 45 s), hacia las 12:33. Los eventos siguientes cruzaron en **5 a 22 s** (`atendido` 21 s, `llamado` del turno 3 22 s, `espera` 5 s): el primero pagó la demora de Drive con una carpeta recién estrenada. Con HTTP en el servidor es inmediato |
| **3. REC** | Turno 1: REC creada a las 12:30:36 desde el modal (proveedor confirmado PLASTIFAR SA). El evento `atendido` llegó con el **tamaño de la REC: 1 línea, 19 unidades** (`rec_lineas`, `rec_unidades`), que alimenta la escalera de la recalibración. El correo de la REC salió a la dirección de prueba (correos cambiados antes) |
| Paso extra | Turno 3 (COMERCIAL MIDA, registrado 12:29 con hora 14:00 por el almuerzo 12:00–14:00): «Atender» 12:30:55 y «Soltar» 12:32:54; el servicio lo volvió a espera |
| **Ajuste tras el paso 0: la lista de proveedores** | La vuelta del paso 0 tardó 53 s. Medidas las consultas desde esta PC: **1.6 s (101, 862 líneas), 0.8 s (202, 493), 0.4 s (203, 249)**; el SQL no pesa, pesa pasar 1,600 renglones por JDBC en Apps Script. Cambios: (1) la publicación va en **su propio disparador** cada `TURNOS_PROVEEDORES_MIN` (15) con su propio candado, fuera de la recogida de cada minuto; (2) por almacén van **dos consultas**: el resumen por proveedor (una fila por proveedor, unas 30) y el detalle solo de las OC de los últimos 30 días; (3) la mercancía va solo para las OC dentro de la **ventana P90 del proveedor** (`llegadas.json`, que el servicio manda al WMS en la sincronización como `ventanas`); (4) `turnosProbarProveedores` deja los tiempos por almacén y consulta en el registro. Cuotas recalculadas en el plan (sección 10) |
| **4b. «Camión salió»** (WMS) | 13:36:34, turno 1 desde «En patio». El evento `salida` (origen WMS) llegó al servicio en 13 s; la cola del WMS lo informa con la salida en la sincronización. La col. M de la REC y el historial se comprueban en Logística (paso 5) |
| Paso extra | Turno 3 (COMERCIAL MIDA): Atender 13:38:25 (llamado en 23 s), REC 13:39:46 con **3 líneas y 600 unidades** en el evento `atendido` (23 s). Turno 4 (PAPENOR, 13:40) registrado desde el celular con hora **14:00**: el estimador corrió el inicio al fin del almuerzo 12:00–14:00 |
| **4a. Salida por QR** (celular) | Turno 4 (PAPENOR): Atender 14:10:42 (evento en 12 s), REC 14:11:08 (1 línea, 500 unidades). El chofer volvió a escanear el QR: la página reconoció el turno como Atendido y **«Registrar salida» a las 14:12:25** (`salida_origen: qr`). El cambio salió por el puente a los 11 s y el WMS lo aplicó en su siguiente vuelta: la cola informa la salida 14:12:25 del turno 4 |
| Paso extra | «Camión salió» del turno 3 a las 14:15:43 (evento en 17 s). El disparador de proveedores corrió solo a las 14:11 (30 + 21 proveedores por el puente) |
| **5. Logística en solo lectura** (WMS) | La REC del turno 1 muestra placa, chofer, llegada, documentos y **salida 13:36** en gris, con el aviso «vienen del turno»: la col. M y el historial recibieron la salida de «Camión salió» |
| Publicación de proveedores con el disparador propio | 14:05:47, `turnosProbarProveedores`: tres listas regeneradas con las ventanas P90 del servicio (general 11 días, 15 proveedores con su P90); en el 101 la mercancía va en 12 OC (las de hasta 30 días eran más); 6.7 KB el 101 |
| **7. Turno fuera de horario** | Cierre de prueba del 101 a las **14:10** en `almacenes.json` (el servicio lo releyó solo). Turno 5 (PLASTIFAR) registrado desde el celular a las 14:18:41: hora estimada 14:20 ≥ cierre → la página avisó «Puede que hoy no alcancemos a atenderle; el encargado le confirmará», el turno **se dio igual** (D13), llegó al WMS con `FueraDeHorario = SI` (etiqueta ámbar y botón «Fuera de horario» en la cola) y quedó el intento en `intentos_turno` (motivo `cierre`, con su turno). El encargado decidió **atenderlo** (REC creada) en vez de cancelarlo: es la otra salida válida. El cierre de prueba se retiró después; los horarios reales los carga el usuario |
| Observación | El aviso de la cola decía «sin almuerzo ni cierre» aunque el almuerzo ya estaba cargado; ahora dice qué falta por campo y almacén y qué consecuencia tiene cada falta |
| Paso extra | Turno 5: salida por QR a las 14:22:58 (segunda salida por QR del día). **Almacén 202**, turno 1 (PLASTIFAR, 14:38): Atender (16 s), REC (25 s) y salida por QR 14:42:59: el ciclo completo también en el 202. **Almacén 203**, turno 1 (GRUPO PPF, 15:12, «No se ve la placa») en espera |
| **8.5 Sin placa** (celular) | Turno 3 del 101 con «No tiene placa» y turno 1 del 203 con «No se ve la placa»: en el servicio van con `placa` vacía y el motivo; en la cola, «Sin placa · <motivo>» (visto por el usuario en el paso 2) |
| **8.3 No esperado: hallazgo** | La búsqueda de productos no esperados era «muy lenta»: cada tecleo llamaba a `buscarProductosAvanzado`, que lee el catálogo entero de la caché del servidor y lo filtra allá (segundos por búsqueda). Corregido en @85: el WMS baja **una vez por sesión** el catálogo compacto de masters activos (`turnoCatalogoProductos`: código, descripción y unidad) al abrir la cola, y la búsqueda es en el navegador, instantánea; si el catálogo no cargó, busca en el servidor como antes y lo vuelve a pedir |
| **Ajuste: consulta adaptativa del celular** | La página pregunta cada **15 s** cuando el chofer es el siguiente (nadie delante) o faltan menos de 10 minutos para su hora estimada; cada 45 s en el resto |

## Ajustes del 16/10 (horarios y apertura)

| Qué | Resultado |
|---|---|
| **Horarios cargados** | `almacenes.json`: apertura 10:00, cierre 17:00 y `almuerzo: null` en 101, 202 y 203. `parametros.py` los valida sin ningún `AVISO`; `null` (o `[]`) es «no hay almuerzo» dicho a propósito y no cuenta como faltante; la clave ausente o `["", ""]` sí (banco del estimador, sección 9) |
| **Aviso «Faltan horarios»** | Desapareció: `/api/v1/salud` del servicio devuelve `avisos: []` (10:50) y el puente escribió `estado/avisos.json` con `"avisos": []` a las 10:49:40; la cola del WMS lo deja de mostrar en su siguiente recogida |
| **La apertura no corre a quien ya atienden** | La estimación empieza en el máximo entre la apertura y la hora actual; con un camión en atención desde las 8:40 (60 min) a las 9:20, el nuevo sale a las **9:40**, no a las 10:00; sin nadie en atención, a las 10:00 con `antes_de_apertura: true`; el que espera tampoco se corre (banco del estimador, sección 3: 59 comprobaciones) |
| **Mensaje antes de abrir** | Página y API: «La recepción de proveedores empieza después de la carga de nuestros camiones, normalmente a partir de las 10:00. Le podemos atender a las HH:MM aprox.» La hora es la apertura vigente ese día (la de `almacenes.json` o la real recalibrada) |
| **Apertura real por día de la semana** | El servicio guarda el primer «Atender» de cada día y almacén (`aperturas_reales`, por el evento `llamado` o por la sincronización si el evento se perdió; manda el más temprano). La recalibración, cuando un día de la semana junta 4 o más días, escribe la mediana en `aperturas.json` (por almacén y día: L M X J V S D) y la anota en `recalibracion.md` con los días que no alcanzan; `Parametros.almacen(alm, fecha)` la usa y `almacenes.json` queda por omisión (banco de recalibración, sección 5: 36 comprobaciones) |
| **Bancos** | Estimador 59, recalibración 36, corte 1.1, turnos y simulación del WMS en orden; 67 pruebas Node sin cambios (el WMS no cambia en este ajuste) |

Observación: la mediana del primer «Atender» mide cuándo se atendió el primer camión, no cuándo el almacén estaba listo. Un día en que el primer proveedor llegó tarde (11:30) empuja la mediana hacia tarde aunque a las 10:00 ya se pudiera recibir. Con 4 días el efecto de uno solo es grande; se verá en `recalibracion.md` (columnas «más temprano» y «más tarde») antes de que mande.

## Corte 2 · F0 (16/10/2026): el servicio sobre SQL Server

| Banco | Resultado |
|---|---|
| `turnos/banco_repositorio.py` (nuevo) | 28 en orden: esquema y guardia de pruebas, 12 hilos → números 1..12 sin repetir, entrega e idempotencia de eventos, apertura real, cola, proveedores, límites, retención y medición |
| `turnos/banco_respaldo.py` (nuevo) | 13 en orden: respaldo verificado de `Recepcion_pruebas` (20 MB), rotación a 7, meta, aviso en la cola cuando SQL Server no puede escribir en la carpeta, `correr_si_toca` cada 23 h. Hallazgo: con pyodbc un `BACKUP` «sin error» no deja archivo si no se consumen todos sus mensajes (`nextset`); y la cuenta de SQL Server no puede escribir en el perfil del usuario: la carpeta es `C:\ProgramData\Recepcion
espaldos` |
| `turnos/banco_migracion.py` (nuevo) | 14 en orden: SQLite sintético → SQL Server con cuentas y sumas iguales, `seq` conservados con su hueco, bytes de fotos enteros, segunda migración detenida, `Almacen` igual sobre lo migrado |
| `turnos/banco_turnos.py` | 77 en orden (sobre `Recepcion_pruebas`, prefijo `p_bturnos_N_`) |
| `turnos/banco_corte11.py` | 77 en orden |
| `turnos/banco_estimador.py` | 59 en orden |
| `turnos/banco_recalibrar.py` | 36 en orden |
| `turnos/simular_wms.py` | 30 en orden (puente DRIVE incluido) |
| `cierre_semanal/banco_llegadas.py` | en orden |
| `cierre_semanal/banco_extraccion.py` | en orden |
| `pruebas_wms/*.test.js` | 67 en orden, incluida la prueba contra el servicio Python real (ahora en `Recepcion_pruebas`, prefijo `p_node_`) |
| **Migración real** | 8 turnos, 14 fotos (2.6 MB), 16 eventos, 5 cambios, 51 proveedores: cuentas y sumas iguales; `seq` conservados ([migracion.md](../etapa-03/migracion.md)). Servicio y puente reiniciados con el código nuevo: `salud` responde desde SQL Server y la cola ve los turnos migrados |

## Corte 2 · F1 (19/10/2026): identidad, bot y avisos

| Banco | Resultado |
|---|---|
| `turnos/banco_identidad.py` (nuevo) | 56 en orden: normalización y copia de `WMS_Usuarios` (el que no viene queda inactivo), funciones y `puede` por rol y función, destinatarios por rol+almacén y función, códigos de 6 dígitos (usado, vencido, Telegram ocupado, usuario inactivo, relevo), `initData` (firma, 24 h, sin usuario), enlace de PC de un solo uso, sesiones (12 h, cierre al desvincular), bitácora que rechaza UPDATE y DELETE |
| `turnos/banco_bot.py` (nuevo) | 41 en orden contra un Telegram simulado: `/start`, `/vincular`, `/start v_<código>`, `/pendientes`, `/pc`, botones (uno gana, el otro ve quién fue, desconocido, sin vínculo) siempre con `answerCallbackQuery`; emitir con recordatorio a los 10 min y escalamiento al ADMIN a los 30; al atender se cancela lo pendiente y se editan los 4 mensajes sin botones; reintentos 1 y 5 min y fallo definitivo (502×3, 403); correo a archivo; salida n8n con paquetes `enviar`/`editar` y el ID devuelto, 401 definitivo; polling real con offset en `meta` |
| `turnos/banco_miniapp.py` (nuevo) | 33 en orden: `/api/v1/usuarios` (rechaza contraseñas), `/app` sin sesión, `/app/dev` solo desde 127.0.0.1 y con `TURNOS_DEV_USUARIO`, enlace de PC, `initData` firmada (sin vínculo 401, firma alterada 401), página de vínculos (CSRF, código con enlace `t.me`, funciones, desvincular), webhook de Telegram con secreto en ruta y cabecera |
| `turnos/simular_wms.py` | 31: el puente lleva `usuarios/usuarios.json` al esquema `id` |
| `pruebas_wms/recoger.test.js` | la publicación de proveedores manda también los usuarios del libro sin la contraseña (HTTP y DRIVE); 67 Node en orden |

Hallazgo de la construcción: `editMessageText` con una lista vacía de botones no quitaba el teclado (iba sin `reply_markup`); se manda `{"inline_keyboard": []}`.

Segundo hallazgo: la primera versión de `crear_app` construía la identidad y los avisos con la base de la configuración (`Recepcion`) en vez de la del almacén que recibía (`Recepcion_pruebas`), y el banco de la mini app dejó tres usuarios de prueba en la base real. Corregido (`alm.base`) y limpiado el mismo día; las tablas `id`, `av` y `bit` de `Recepcion` quedaron en cero. Lección: todo repositorio nace de la base del `Almacen`, nunca de `cfg.base` directamente.

## Primer vínculo real (19/10/2026, 11:21–11:26)

| Paso | Resultado |
|---|---|
| Clon @87 publica `WMS_Usuarios` | `turnosProbarProveedores` desde el editor: **23 usuarios** llegaron al servicio sin contraseña (copia 11:26) |
| `/app/dev` como el usuario 1 → «Vínculos» | Sesión de desarrollo, dos funciones asignadas y un código generado desde la página (bitácora: `sesion`, `funcion_asignada` ×2, `codigo_creado`) |
| El bot | `/start` sin vínculo (explica cómo), `/vincular` con un código inexistente y con uno mal escrito (lo dice), y `/vincular <código>` → **vinculado el usuario 2 (ADMIN)**, el bot contestó con el nombre del WMS. Después `/pendientes` (0), `/ayuda`, texto suelto (ayuda) y `/pc` (enlace) |
| Red | La oficina corta uno de cada tres saludos TLS con `api.telegram.org`; con la conexión persistente el bot atendió los 11 updates seguidos. **La IP de la PC cambió de 192.168.4.47 a 192.168.7.203** (otra subred): el enlace de `/pc` y los QR impresos quedaron apuntando a la IP vieja («tardó demasiado en responder»). Se actualizó `TURNOS_BASE_URL`, se reinició el servicio y se regeneraron `turnos/qr/imprimir.html` y las pantallas; los QR de las puertas hay que reimprimirlos |

## Prueba en vivo de la migración (19/10/2026, 11:34)

| Paso | Resultado |
|---|---|
| Turno real desde el celular (QR del 101 con la dirección nueva) | Turno **1 del 101** a las 11:34:35, hora estimada 11:40, guardado en SQL Server (`Recepcion`) |
| Puente | Exportado a las 11:34:55 (20 s después) |
| Clon (V40 @87) | Confirmado a las 11:35:55: el WMS tomó el turno y sus fotos en un minuto |
| `/pendientes` en el bot | Vacío, y es lo esperado en F1: el bot todavía no recibe eventos del proceso. El aviso «turno nuevo» a los encargados llega con la atención en la mini app (F2) |

## Corte 2, F2: la atención en la mini app (19/10/2026)

| Qué | Resultado |
|---|---|
| `banco_recepcion` (98) | Paridad de `pendiente_por_oc` con los 6 casos de Node de `turnosCalcularPendiente`; OC por mes; clave de factura (los casos del WMS); consolidar, FIFO, armado; transiciones; el SIC de mentira (guardia contra escrituras y CTE, caché 60 s / 15 min); el repositorio `rec`/`copia` (secuencia de IDs por minuto, factura repetida, fotos, REC manuales del WMS, cambios pendientes y acuse, bitácora) |
| `banco_atencion` (83) | El turno nuevo avisa solo a los ALMACEN del almacén con Telegram, con el botón Atender si el almacén está en `miniapp` (el 202 en `wms` recibe el aviso sin botón); la cola y el turno en la mini app; atender edita el aviso y cancela recordatorio y escalamiento; otro usuario no puede tomarlo; proveedor y productos por las dos vías (una REC manual del WMS descuenta 20 de 50); la REC con «no vino» y «no esperado», su copia `rec.crear` y la factura repetida (`a 100` = `A-100`); rechazar (correo a Compras como archivo), cancelar, soltar (vuelve a avisar), el ADMIN; el botón del bot con el enlace de un solo uso al turno; el `llamado` del WMS cierra el aviso en modo `wms`; la sincronización no repara el estado de un almacén en `miniapp`; fotos de la REC y su API; «me voy» cierra el aviso |
| SIC real desde `sic_lectura.py` | Conexión 0.9 s; proveedor 0.2 s; las 589 líneas de OC abierta de PLASTIFAR en el 101 (228 OC, 121 masters con pendiente, OC desde 2020) en 0.5 s; el catálogo (576 masters, 395 presentaciones) en 1.1 s. Las credenciales salen del `.env` de la raíz (las del cierre) mientras no estén en `turnos/.env` |
| Node (69) | Dos pruebas nuevas: las copias crean la REC (Header + Detalle con `DetalleID` del servicio, `Transporte_Datos` con la foto del turno) y mueven la fila del turno, el acuse vuelve en la sincronización siguiente, repetir una copia no duplica nada, seis funciones del WMS se niegan sobre la REC del servicio, `recs_abiertas` lleva solo las REC manuales con sus OC, `rec.cancelar` y `rec.fotos`; con el 101 en `miniapp` la cola del WMS rechaza atender y cancelar un turno del servicio y sí atiende uno manual. Por DRIVE: `copias/5.json` se aplica y el acuse queda en `estado/copias.json` |
| Simulación del WMS (38) | El puente exporta `copias/<seq>.json`, marca el acuse de `estado/copias.json` y retira el archivo; `recs_abiertas` llega por `cola.json` |
| Mini app en vivo (servicio real, PC) | `/app/dev` → inicio con «Cola 101/202/203»; `/app/cola` muestra el turno real de la mañana y avisa que el 101 se atiende en el WMS (en `almacenes.json` todavía no hay `atencion_en`) |

Dos hallazgos del banco: (1) los eventos del turno son únicos por (turno, tipo, segundo): con el reloj congelado de las pruebas un segundo «llamado» salía repetido y la mini app lo daba por hecho; ahora lo dice («vuelva a cargar la página»); (2) la página de la cola de otro usuario no traía ningún formulario y por eso ningún token CSRF: el token va ahora también en un `<meta>` de todas las páginas.

## Corte 2, F3: el conteo de existencia (19/10/2026)

| Qué | Resultado |
|---|---|
| `banco_conteos` (81) | Las transiciones de 3.2 (tomar, soltar, iniciar, guardar, finalizar, cancelar; el recuento no lo toma quien contó salvo el parámetro de desarrollo); la captura a ciegas (39 + 1 caja de 12 = 51; un cero cuenta; texto y negativos se rechazan); la evaluación (−2 × RD$ 48 es menor, −1 × RD$ 1,022 es mayor, 0 cuadra); la foto del SIC con la familia expandida (50 del 101 + 2 del 102 + 12 cajas/12 = 53; el costo mayor de la familia con existencia); la REC nace con su conteo «Por tomar» y el aviso a Pedro y Ana con «Tomar»; Ana lo toma desde el botón y recibe el enlace, el aviso de Pedro se edita; dos «Tomar» a la vez en hilos: uno gana; iniciar toma la foto una sola vez y copia `conteo.foto_sic`; la pantalla no muestra stock ni costo; finalizar con líneas sin contar lo dice; finalizar deja VASO menor, BANDEJA a recontar y CUCHARA cuadrada, el conteo «Con diferencia», la REC «Existencia con diferencia», la menor registrada, el RCT por tomar solo con la bandeja y su propio DetalleID, las copias `conteo.capturado` (Cerrado, Reenvío 1/3) y `rct.crear`, el aviso del recuento solo a Pedro; Ana no puede tomar el recuento; el recuento que cuadra cierra la existencia; el que no cuadra deja la diferencia Persistente; la tercera menor del VASO en 30 días avisa a la función auditor (RD$ 291); cancelar la REC cancela el conteo; las copias salen por `sincronizar` |
| SIC real | La foto (stock + costo) para 4 masters: tres consultas sin CTE ni COALESCE en el WHERE, 0.17 + 0.10 + 0.08 s |
| Node (70) | Una prueba nueva: `conteo.foto_sic` llena G y H y pone «Conteo Iniciado»; `conteo.capturado` llena J, M y O y el Header (Cerrado, Reenvío, FechaCierre) sin tocar la col. L; `rct.crear` crea el RCT con `ConteoPadreID` y su Detalle con esperado 0; el RCT hereda el bloqueo de solo lectura; repetir las copias no duplica |
| Regresión | `banco_atencion` (83) ajustado: la REC nace «Existencia pendiente» y el encargado puede cancelarla mientras el conteo no empiece |

Decisión de alcance: el recuento nace en F3 (finalizar con mayores lo crea y lo avisa para otra persona) porque es la mitad de una misma transición; los motivos, el ajuste con aprobación, la referencia del SIC y la investigación siguen en F4.

## Corte 2, F4: las diferencias (19/10/2026)

| Qué | Resultado |
|---|---|
| `banco_diferencias` (70) | Las reglas: motivo y salida obligatorios, «Otro» con texto, los motivos que exigen investigación (faltante/sobrante siempre; avería desde RD$ 5,000), el tope de gerencia, la forma de la referencia, 3 días hábiles saltando el feriado del 26/10, el estado del conteo según sus diferencias. El flujo: la diferencia persistente del recuento avisa a Pedro (recontó) y al ADMIN; ajuste hasta el tope con referencia → Ajustada, el recuento Cerrado, la REC cerrada, copias `cerrado_ajuste` (Cerrado con Ajuste, fecha, motivo) y `referencia_sic`; ajuste de RD$ 6,134 → propuesto, aviso a Rosa (función) y Gloria (GERENCIA) con Aprobar/Rechazar, Pedro no aprueba, Rosa aprueba desde el botón, Pedro recibe «falta la referencia» y la registra (una que no parece documento se rechaza); rechazo con motivo → la diferencia vuelve a Persistente y se vuelve a avisar con el motivo; investigación → vence el jueves 22 a las 17:00, aviso a Luis (función auditor) con Tomar, Pedro no puede tomarla, Luis la toma desde el botón y el Header se actualiza con su nombre; vencimientos: nada el martes, el previo el miércoles (una vez), la vencida el viernes a Luis y a Rosa; cierre con hallazgo y acción traslado → Investigada, el recuento Cerrado; una investigación cerrada con ajuste y referencia queda Ajustada de una vez |
| `cierre_semanal/banco_copia_wms.py` (22) | Una recepción completa (REC, foto, conteo con diferencia, recuento, cierre con ajuste tres días después, referencia) aplicada en hojas de mentira con las columnas del WMS y leída con las funciones del cierre sin modificarlas: origen «recepción» por la raíz, cadena padre → hijo, contado / no contado («no vino» no cuenta), diferencia, proveedor partido de la referencia, `Metadata_Ordenes`, el padre «Cerrado» con el reenvío y la col. L vacía, el hijo «Cerrado con Ajuste» con `FechaCierre`. **Ajuste 5:** R12 da «AL DIA» con `FechaCierre` llena para un ajuste del ERP a 2 días hábiles del cierre; con la fecha de creación (como hoy lo deja el WMS) saldría «REFLEJADO TARDE»; cuando el conteo se crea y se cierra el mismo día, el veredicto es el mismo llena o vacía |
| Node (70) | Las tres copias del Header (cerrado con ajuste, referencia del SIC, investigación) llegan a F, I, J y K sin tocar la L |

## Corte 2, F5: la llegada (19/10/2026)

| Qué | Resultado |
|---|---|
| `banco_llegada` (59) | Las reglas: el bloqueo manda el último conteo de la cadena (con el recuento por tomar, no; con el recuento en investigación, sí); la captura (vacío es no contado, 0 cuenta, averiado > recibido y negativos se rechazan); la entrega (480 de 500 es incompleta, 520 es con sobrante, el no esperado no cuenta como sobrante, marcar completa con faltante lo dice); todo contado, foto por avería, conduce si no es completa; el reparto por OC de la más vieja a la más nueva. El flujo: el no esperado nace avisado a Carla (COMPRAS) con Autorizar / Rechazar y Carla lo autoriza desde el botón (el comentario del Detalle cambia); la llegada bloqueada hasta que Ana termina la existencia; «Llegada lista» a Pedro con Contar llegada; la pantalla a ciegas; guardar → «Llegada en curso»; confirmar sin terminar lo dice, con avería sin foto lo dice, marcada completa con faltante lo dice, incompleta sin conduce lo dice; con todo → «Recibida», lo recibido repartido por OC, la copia `rec.llegada` con Q, K, el conduce y las 16 columnas del historial, Compras avisado por correo; la REC 2 espera 520 porque la REC 1 liberó 20 (las dos vías); 540 → sobrante de 20 retenido, Carla decide aceptar (`rec.entrega`); un no esperado rechazado con motivo; las REC recibidas siguen reservando |
| Node (70) | `rec.llegada` llena Q y K, suma el conduce a los documentos y deja la fila del historial con las 16 columnas y la URL de la foto; `rec.entrega` deja la fila de Compras; `rec.no_esperado` el comentario; repetir no duplica; la col. L sigue vacía |

## Corte 2, F6: avisos completos y resumen diario (20/10/2026)

| Qué | Resultado |
|---|---|
| `banco_avisos` (103) | Los 16 eventos de la sección 7 están en `avisos.json`; para cada uno, con los plazos reales: a quién llega el aviso (rol, función, almacén, exclusión de quien contó), el recordatorio a los mismos a los N minutos, el escalamiento al rol o la función que toca (ADMIN, `auditor`, `aprobador_ajustes`) a los M minutos, y al atender se cancela lo pendiente y se editan los mensajes enviados; cuando el ADMIN ya es destinatario no se escala a nadie más. El resumen: la hora de `avisos.json`, a las 18:29 no, a las 18:31 sí, una vez por día, sábado sin actividad no (pero el día queda cerrado) y domingo con un turno sí; los datos del día salen de `turnos.*` y `rec.*` (2 turnos, 1 atendido, 1 en espera, 1 REC con 1 no esperado pendiente, 1 REC sin recibir); por correo a la función `compras` y a `contabilidad` con el HTML propio (tabla por almacén y lo abierto) y por Telegram al `aprobador_ajustes` con el texto corto; `resumen_<fecha>.html` en la carpeta de salida; dos eventos `resumen.diario` sin recordatorio ni escalamiento |
| `turnos/n8n/probar_flujo.js` (22) | El JSON tiene los 9 nodos y sus conexiones, no lleva tokens, no tiene Telegram Trigger ni Wait; el nodo Code, corrido con Node sobre los paquetes de `SalidaN8n`: `enviar` → `sendMessage` con teclado `accion:datos` o `url`, `editar` → `editMessageText` con teclado vacío, correo con HTML propio o texto con `<br>`, token malo o ausente → rechazo, canal desconocido → rechazo, `callback_data` recortado a 64 |
| Regresión | bot 37, identidad 50, mini app 32, atención 83, conteos 81, diferencias 70, llegada 59, recepción 98, respaldo 14: en verde con `programar(html=)` |

## Corte 2, F7: el WMS en solo lectura, la cola retirada y las pantallas de trabajo (20/10/2026)

| Qué | Resultado |
|---|---|
| `banco_render.js` (46) | El `captura.js` real con un DOM de mentira: arranca con el contador y la barra, abre el primer producto sin contar (foco y desplazamiento), ningún campo trae número, tocar otro lo abre, el buscador filtra por nombre y código; −1/+1 no baja de cero y el cero muestra el aviso suave; las presentaciones sueltas suman con su factor (39 + 1 caja de 12 = 51); guardar manda solo esa línea con `X-Requested-With: fetch`, el verde (0.5 s) y el check salen solo con el ok del servidor, abre el siguiente sin contar y vibra corto; sin red queda rojo «sin guardar», pendiente y se reintenta; un negativo se rechaza antes de mandar; un error de validación del servidor se muestra y no se reintenta; con un vacío Finalizar lleva al primero vacío y dice «faltan 1 por contar»; con todo contado, una sola confirmación con la lista de ceros, «Volver a revisarlos» y «Confirmar» (manda el formulario a finalizar); dos páginas idénticas salvo el stock (que la pantalla no tiene) dan el mismo aviso de cero y `captura.js` no conoce ni el esperado ni el stock; dentro de Telegram: `themeParams`, esquema oscuro, `expand`, MainButton «Guardar y siguiente» → «Finalizar conteo» → «Confirmar», BackButton, HapticFeedback success/error sin `navigator.vibrate`; la decisión: salidas desactivadas sin motivo, habilitadas con uno, «Ajustar» desactivado si exige investigación (y la pantalla dice por qué), «Otro» exige texto, el envío lleva la salida |
| `banco_conteos` (86), `banco_llegada` (63) | La pantalla nueva (rótulo, contador, productos sin contar, teclado decimal, sin números puestos); guardar una línea por fetch devuelve JSON con contados, total y ceros; **el cero se marca igual tenga o no stock el producto** (VASO 53 en el SIC, CUCHARA 0: misma respuesta, mismos atributos en la pantalla, sin el stock); un error de validación vuelve como JSON 400; el recuento muestra solo la bandeja, el campo vacío, sin el primer conteo, sin el stock ni el costo; en la llegada, un averiado mayor que lo recibido vuelve como error JSON y la línea en cero queda marcada sin mirar el esperado |
| `banco_diferencias` (71) | La pantalla: «Diferencia contra el SIC», la evidencia (SIC 30, recuento 29), «decide el encargado», los motivos como botones (TRASLADO, FALTANTE y SOBRANTE marcados «investigación» para ese monto), la referencia y las dos salidas con nombre; sin «faltante grave»; sin la marca de stock negativo cuando la foto fue 30 |
| `banco_atencion` (88) | «En patio» en la cola con el turno atendido, su REC y «Camión salió»; la salida queda con origen miniapp y deja el cambio `salida` para el WMS; la segunda vez lo dice; el turno sale de «En patio» |
| `banco_miniapp` (36) | `/app/captura.js` como JavaScript; la CSP con `'self'` y `https://telegram.org`; todas las páginas cargan el script de Telegram, aplican su tema y declaran claro y oscuro; `?tema=oscuro` fuerza el oscuro |
| Node (72) | `turnosRaizServicio` sigue la cadena (REC, recuento, recuento del recuento; no una REC manual ni una de turno atendida en el WMS); con el almacén en `miniapp` la cola no lista el turno del servicio ni en patio, lo cuenta, `turnoSalida` lo rechaza y el turno manual sí se lista y se atiende; `getRecepcionesPendientesLogistica` trae `servicio: true` para la REC del servicio; `turnosHtmlModo` dice cuántos turnos del servicio hay |
| En el navegador | `escenario_capturas.py` arma un día de trabajo sobre `Recepcion_pruebas` (conteo iniciado, recuento iniciado, llegada habilitada, diferencia con stock negativo, cuatro turnos en patio) y lo sirve en 127.0.0.1:8099; con la emulación de celular (375 px) no hay desbordamiento horizontal (`scrollWidth` = 375), `window.Telegram` carga y la consola queda limpia. **Hallazgo:** el modo sin ventana de Edge impone un ancho mínimo (~440 px) y recorta las capturas a 390: las capturas van con el navegador integrado |

**Hallazgo del recorrido (21/10, celular, dentro de Telegram):** «Guardar y siguiente» fallaba siempre con «no se guardó: sin conexión». La causa era de `captura.js`: guardaba `window.fetch` como método del objeto de la captura y lo llamaba como `this.fetch(...)`; en el navegador real eso es «Illegal invocation» (`fetch` exige `window` como `this`) y el código lo tomaba por un fallo de red. El banco con DOM de mentira no lo vio porque su `fetch` falso no exigía el `this`. Corregido con `fetch.bind(window)`; el `fetch` falso del banco ahora exige el `this` correcto (marca `__esVentana`, porque dentro del `vm` `window` es el proxy global) y con el `captura.js` anterior falla 13 comprobaciones. También la IP de la PC cambió dos veces más (.202, .206) y el servicio y el puente estaban apagados (la app detiene el servidor de vista previa al terminar el turno): ahora corren en pestañas del terminal.

### Capturas de las pantallas de trabajo (celular, claro y oscuro)

| Pantalla | Claro | Oscuro |
|---|---|---|
| Inicio: mis pendientes | ![Inicio: mis pendientes claro](../etapa-03/capturas-f7/01_inicio_claro.jpg) | ![Inicio: mis pendientes oscuro](../etapa-03/capturas-f7/01_inicio_oscuro.jpg) |
| Cola con «En patio» y «Camión salió» | ![Cola con «En patio» y «Camión salió» claro](../etapa-03/capturas-f7/02_cola_en_patio_claro.jpg) | ![Cola con «En patio» y «Camión salió» oscuro](../etapa-03/capturas-f7/02_cola_en_patio_oscuro.jpg) |
| Conteo de existencia: rótulo ESTANTE, contador y buscador | ![Conteo de existencia: rótulo ESTANTE, contador y buscador claro](../etapa-03/capturas-f7/04_conteo_arriba_claro.jpg) | ![Conteo de existencia: rótulo ESTANTE, contador y buscador oscuro](../etapa-03/capturas-f7/04_conteo_arriba_oscuro.jpg) |
| Conteo: un producto abierto, −1/+1, presentaciones, Guardar y siguiente | ![Conteo: un producto abierto, −1/+1, presentaciones, Guardar y siguiente claro](../etapa-03/capturas-f7/05_conteo_producto_abierto_claro.jpg) | ![Conteo: un producto abierto, −1/+1, presentaciones, Guardar y siguiente oscuro](../etapa-03/capturas-f7/05_conteo_producto_abierto_oscuro.jpg) |
| Recuento: solo la línea a recontar, sin el primer conteo | ![Recuento: solo la línea a recontar, sin el primer conteo claro](../etapa-03/capturas-f7/06_recuento_claro.jpg) | ![Recuento: solo la línea a recontar, sin el primer conteo oscuro](../etapa-03/capturas-f7/06_recuento_oscuro.jpg) |
| Llegada: rótulo CAMIÓN | ![Llegada: rótulo CAMIÓN claro](../etapa-03/capturas-f7/08_llegada_arriba_claro.jpg) | ![Llegada: rótulo CAMIÓN oscuro](../etapa-03/capturas-f7/08_llegada_arriba_oscuro.jpg) |
| Llegada: recibido, averiado y foto | ![Llegada: recibido, averiado y foto claro](../etapa-03/capturas-f7/09_llegada_producto_abierto_claro.jpg) | ![Llegada: recibido, averiado y foto oscuro](../etapa-03/capturas-f7/09_llegada_producto_abierto_oscuro.jpg) |
| Diferencia: rótulo neutro, stock negativo, evidencia y nivel | ![Diferencia: rótulo neutro, stock negativo, evidencia y nivel claro](../etapa-03/capturas-f7/12_diferencia_evidencia_claro.jpg) | ![Diferencia: rótulo neutro, stock negativo, evidencia y nivel oscuro](../etapa-03/capturas-f7/12_diferencia_evidencia_oscuro.jpg) |
| Diferencia: motivos como botones y salidas con nombre | ![Diferencia: motivos como botones y salidas con nombre claro](../etapa-03/capturas-f7/14_diferencia_salidas_claro.jpg) | ![Diferencia: motivos como botones y salidas con nombre oscuro](../etapa-03/capturas-f7/14_diferencia_salidas_oscuro.jpg) |

Las demás (listas de conteos, llegadas y diferencias; la lista del conteo; la entrega; los motivos) están en `etapa-03/capturas-f7/`.

**Ajuste del 21/10 (las entregas, mensaje del recorrido):** la pantalla de la llegada ya no pide marcar completa / incompleta / sobrante: **el servicio clasifica sin discutir** al confirmar, comparando lo contado con lo esperado. El **conduce firmado sigue siendo obligatorio** si falta mercancía o si algo vuelve en el camión. **Lo que llega de más lo decide el almacén en la puerta**, producto por producto, en la única confirmación: «Es bonificación: entra» (se recibe todo y Compras recibe el aviso para registrarla como oferta) o «No es bonificación: no se recibe» (se recibe lo esperado y lo demás vuelve en el camión; conduce obligatorio). Compras ya no decide el sobrante retenido (`entrega.sobrante` pasa a informativo, con botón Ver); la decisión queda en la línea (`sobrante_tipo`) y en la REC. Los eventos informativos (`"informativo": true` en `avisos.json`) se cierran solos cuando salió su último aviso y no se quedan en «pendientes». `banco_llegada` 76, `banco_render.js` con la sección 8, `banco_avisos` 103.

## Corte 2, F7 · la navegación de la mini app (21/10/2026)

Mensaje del 21/10: solo cambian la estructura y la navegación; las reglas no cambian.

| Qué | Resultado |
|---|---|
| `banco_navegacion.py` (103) | **Las reglas puras de la ficha** (`ficha.py`): conteo por tomar → el estante es el actual con «Tomar el conteo», la llegada bloqueada, la salida pendiente; iniciado por otra persona «Ver el conteo · lo tiene Ana», por mí «Continuar el conteo · suyo»; con recuento manda el último de la cadena («Tomar el recuento», «el primer conteo no cuadró»); diferencia persistente → «Decidir la diferencia» (las menores no cuentan; quien no decide ve «Ver la diferencia»); resuelta y llegada habilitada → «Contar la llegada»; en curso → «Continuar la llegada»; recibida sin salida → «Camión salió» (POST) y sin diferencias el paso queda omitido; en un almacén que atiende en el WMS no hay botón (la salida la pone el QR o el encargado); con salida todo hecho; cancelada todo omitido. **El orden de las tareas:** lo que tengo a medias, el camión que espera, el estante, el papel; sin repetir; «hace 5 min», «hace 3 h», «ayer». **El día de trabajo** (`escenario_capturas.armar`): el inicio de Pedro sin «atrás»; primero «Continuar el conteo» y «Continuar el recuento» (los suyos), después «Contar la llegada» antes que «Decidir la diferencia»; cada tarjeta abre su tarea con el turno, el proveedor y los productos; «Hoy en el 101» sin selector y con los números de las mismas listas (cola 0, 6 recepciones, 2 conteos, 2 llegadas listas, 2 diferencias; 2 recibidas, 4 abiertas, 5 en patio); Pedro no ve «Administración». **La ficha en cada paso:** estante, recuento, diferencias (con la llegada también lista porque el recuento terminó), camión, salida («Camión salió» es un POST desde la ficha que vuelve a la ficha), hecha (sin botón principal, con la hora de salida). **Atrás:** conteo/recuento/llegada/diferencia → su ficha; turno → la cola; las listas → el inicio; cada página le dice a Telegram su «atrás» (`Captura.navegacion`); `/app/rec/<id>` redirige a la ficha; una REC que no existe da 404; lo secundario en «Más acciones» (sin píldoras). **«Camión salió» desde la ficha** (`volver`), la segunda vez con el error; un `volver` fuera de `/app` se ignora. **El selector de almacén** solo para el Admin (tres almacenes), recordado en `alm_app`; la lista siguiente abre en el elegido sin repetirlo en la ruta; Pedro no puede pedir el 202. **Cada botón del bot** (verrec, llegada, verdif, decidir, sobrante, rechazar_ne, atender, tomar) manda el enlace de un solo uso a la pantalla que dice `rutas.json`, y esa pantalla tiene atrás. **`rutas.json` coherente:** cada pantalla es una ruta GET del servicio; todas las acciones del bot y todos los eventos de `avisos.json` dicen qué abren |
| `banco_render.js` (72) | Sección 9: sin «atrás» (el inicio) el BackButton se esconde y «ir» recurre al historial; fuera de Telegram «ir» navega a la dirección; dentro, el BackButton va a la dirección «atrás» de la pantalla (la ficha), no al historial. **Comprobaciones estáticas:** las 13 pantallas heredan de `base.html` (la flecha `data-atras`, escondida dentro de Telegram, y `Captura.navegacion` con la misma dirección); ninguna pantalla repite el almacén en píldoras; `miniapp.py` no renderiza ninguna pantalla fuera de `pagina()` y las 24 llamadas dicen su «atrás» (solo el inicio y los avisos sin sesión lo dejan en None); las 6 pantallas de `rutas.json` son rutas GET; los 13 botones que emite el servicio están en `rutas.json`; los 18 eventos de `avisos.json` dicen qué pantalla abren; `servicio.py` arma los enlaces del bot con `ruta_app`, no a mano |
| `banco_miniapp` (42) | El inicio del Admin con el selector de sus tres almacenes y sin atrás; la cola del 203 recuerda el almacén en la cookie; la lista siguiente abre en el 203; vínculos con atrás; la ficha de una REC inexistente 404 y `/app/rec/` redirige; cada página le dice a Telegram su «atrás» |
| `banco_atencion` (88), `banco_conteos` (87), `banco_llegada` (76), `banco_diferencias` (71) | Las afirmaciones del inicio viejo pasan al nuevo: «Atender el turno» en «Para usted ahora» y «Hoy en el 101»; la página del turno con soltar/rechazar/cancelar en «Más acciones» y atrás = la cola; «Tomar el conteo» abre el pendiente y la ficha lo tiene como paso actual; la ficha muestra la llegada bloqueada y el estante como actual; las listas desde «Hoy en el 101» |
| En el navegador (celular, 375 px) | `escenario_capturas.py` arma además una REC recibida en patio y otra con el camión salido; sin desbordamiento (`scrollWidth` 375), `data-atras` presente, `window.Telegram` cargado y la consola limpia |

### Capturas de la navegación (celular, claro y oscuro)

| Pantalla | Claro | Oscuro |
|---|---|---|
| Inicio: «Para usted ahora» por urgencia y «Hoy en el 101» | ![Inicio claro](../etapa-03/capturas-f7/20_inicio_claro.jpg) | ![Inicio oscuro](../etapa-03/capturas-f7/20_inicio_oscuro.jpg) |
| Ficha: paso 2, el conteo del estante (actual, «Continuar el conteo») | ![Ficha estante claro](../etapa-03/capturas-f7/21_ficha_estante_claro.jpg) | ![Ficha estante oscuro](../etapa-03/capturas-f7/21_ficha_estante_oscuro.jpg) |
| Ficha: paso 3, las diferencias («Decidir la diferencia»; la llegada también lista) | ![Ficha diferencias claro](../etapa-03/capturas-f7/22_ficha_diferencias_claro.jpg) | ![Ficha diferencias oscuro](../etapa-03/capturas-f7/22_ficha_diferencias_oscuro.jpg) |
| Ficha: paso 4, la llegada del camión («Contar la llegada») | ![Ficha camión claro](../etapa-03/capturas-f7/23_ficha_camion_claro.jpg) | ![Ficha camión oscuro](../etapa-03/capturas-f7/23_ficha_camion_oscuro.jpg) |
| Ficha: paso 5, la salida («Camión salió» desde la ficha) | ![Ficha salida claro](../etapa-03/capturas-f7/24_ficha_salida_claro.jpg) | ![Ficha salida oscuro](../etapa-03/capturas-f7/24_ficha_salida_oscuro.jpg) |
| Ficha: todo hecho, con la hora de salida | ![Ficha hecha claro](../etapa-03/capturas-f7/25_ficha_hecha_claro.jpg) | ![Ficha hecha oscuro](../etapa-03/capturas-f7/25_ficha_hecha_oscuro.jpg) |
| Pantalla de tarea: el conteo (contexto arriba, la tarea en medio, una acción abajo) | ![Tarea conteo claro](../etapa-03/capturas-f7/26_tarea_conteo_claro.jpg) | ![Tarea conteo oscuro](../etapa-03/capturas-f7/26_tarea_conteo_oscuro.jpg) |

Las recepciones de hoy (`27_recepciones_claro.jpg`) y el turno con «Abrir la ficha de la recepción» y «Más acciones» (`28_turno_claro.jpg`) están en la misma carpeta.

## C1 · Citas por proveedor en la TV (28/10/2026)

Propuesta con visto bueno del 28/10 (franjas de 2 h desde la apertura). Análisis previo: `etapa-03/tiempos_oc_erp.py` → `tiempos-oc-erp-por-proveedor.xlsx` (1,035 OC desde el 01/11/2024; 875 con entrada; 55% entran el mismo día de la OC; la factura del proveedor es anterior a la OC en el 56% de esas; `FechaEntrega` de la OC es igual a su fecha en el 100%).

| Qué | Resultado |
|---|---|
| `banco_citas.py` (30) | Los parámetros desde el historial: 40 viernes de 52 semanas es habitual y 10 martes no; la franja es la hora a la que se crea la recepción (solo si se creó el día de su fecha); el plazo real (FUNDAS 11 días con 6 OC) y PLASTIFAR sin plazo; muestra mínima 5; Optimar fuera; lo de más de 52 semanas no cuenta. Las franjas 10–17 en tramos de 2 h, la última corta y «después de las 17:00». La agenda: FUNDAS por OC (la OC tiene 11 días) y PLASTIFAR habitual en 14–16 con la mercancía de su OC; la carga 2 de 2; PLASTIFAR llegó 14:12 dentro de su franja; FUNDAS «no vino» cuando la franja cerró; MIDA sin cita en atención en 10–12; un turno cancelado no aparece; una llegada a las 10:40 es «fuera de su franja» y se muestra en 10–12; una cita acordada manda sobre el patrón; sin citas.json ni duraciones, franjas sin capacidad y todos los turnos «sin cita»; «mañana»; `debe_regenerar` y `regenerar` con un SIC de mentira (guarda el anterior) |
| `banco_corte11` (sección 9) | `/datos` ya no trae `llegadas_probables`: trae `agenda` (fecha, día, franjas con «después del cierre»), los camiones del día como «sin cita» con su estado y la carga, y `manana` con el siguiente día hábil |
| `citas.json` real (SIC, 52 semanas) | 20 proveedores; habituales: PLASTIFAR 101 (lun–vie: vie 56%, lun 46%, mié 44% de las semanas; 12:26–16:25) y PLASTIFAR 202 (vie 33%); con plazo real: FUNDAS RODRIGUEZ (mediana 9), NIGUA (6), PAPENOR (4), FORMOSA (3), LIN (2) y PLASTIFAR (2 en los últimos 12 meses, P25 0: cuando es habitual manda el patrón) |
| En el navegador | `escenario_capturas.py` publica la TV (`pantallas["tv"]`) con las citas reales: PLASTIFAR habitual que llegó a las 09:00 fuera de su franja y salió, MIDA sin cita en espera, FUNDAS por OC esperado en 15–17, «Mañana: FUNDAS (OC) · PLASTIFAR 12:26–16:25»; consola limpia. Captura: `etapa-03/capturas-f7/30_tv_agenda.jpg` |

## Ajuste del 28/10: la hora aproximada de atención ya no se le dice al chofer

Decisión del 28/10: decirle al chofer «le podemos atender a las HH:MM» lo condiciona y crea problemas si no se cumple. La página del QR y el JSON de su turno dejan de llevar la hora (`estimacion` queda con `delante`, `fuera_de_horario`, `apertura`…); la TV, que la ven los choferes, tampoco la muestra en «En espera». La hora estimada se sigue calculando y guardando en el turno para el almacén y el WMS (cola del WMS, recalibración, capacidad de la agenda). La hora que sí verá el almacén es la de **llegada** del proveedor, que llegará con el aviso «voy de camino» del corte 3. Bancos: `banco_estimador` (la frase sin hora), `banco_corte11` (el JSON del chofer sin `hora`, la estimación guardada en el turno, la TV sin `hora_estimada`), `banco_turnos`.

## Corte 3, C2 · La OC con QR y «voy de camino» (28/10/2026)

| Qué | Resultado |
|---|---|
| `banco_viajes.py` (62) | **Reglas puras:** la distancia en línea recta (0 en el mismo punto, ~111 km por grado), la hora estimada (distancia × 1.3 ÷ 30 km/h, mínimo 10 min; a mano sin ubicación; sin la del almacén no se inventa), una ubicación 0,0 o ilegible no vale, las OC del aviso (la escaneada y las marcadas que estén abiertas), la fusión en 30 min, el vencimiento al cierre + 2 h, la calibración (con 12 viajes la mediana real÷estimado corrige el factor, tope 3.0; con 5 no). **El servicio:** sin la clave 401; un código de 12 letras por OC con su dirección y el QR como PNG; la misma OC repite el código; almacén que no es puerta 400; la página del chofer (proveedor, OC, mercancía, las otras OC del mismo proveedor, sin nombre ni placa; códigos inventados 404); «voy de camino» con la ubicación (viaje en camino, 4.5 km, hora estimada, sin coordenadas guardadas, aviso `viaje.en_camino`); el segundo escaneo con otra OC se junta al mismo viaje sin avisar dos veces; la página muestra el aviso y deja cancelarlo; FUNDAS a mano «2 horas»; una ubicación 0,0 no pisa la hora a mano; la TV con los dos «en camino», la hora, las OC y la mercancía en su franja, y las «OC emitidas» (FUNDAS 0–2 días); el inicio de Pedro con «Preparar la llegada»; `/app/viaje/<id>` con las OC y «Cancelar el viaje»; el turno de otro proveedor no cumple el viaje y el de PLASTIFAR sí (llegó, turno, aviso cerrado, la TV lo dice, la página del turno también); cancelar por el chofer (dos veces 400) y por el encargado; un aviso nuevo tras cancelar es otro viaje; a las 18:59 nada vence y a las 19:01 sí, con `viaje.vencido` y «no vino» en la TV; los enlaces nacen al publicar las esperadas (sin «impreso»), `sincronizar` los trae por almacén, el QR público y la OC impresa (cabecera, líneas, QR inline, instrucciones; 404 sin código); 429 por teléfono; la IP solo como huella |
| `banco_citas` (30), `banco_corte11`, `banco_miniapp` (42), `banco_turnos`, `banco_atencion`, `banco_navegacion`, `banco_render.js` (rutas.json con `viaje` y `verviaje`) | En verde con los cambios: el origen `en_camino` en la agenda (manda sobre habitual y por OC; un viaje vencido queda «no vino» aunque caiga en la última franja), la pantalla `viaje` en la navegación, la tarea del viaje en el inicio |
| Node (73) | `turnosOcsParaImprimir`: agrupa por OC, casa el proveedor por nombre o por id exacto, pone el enlace del servicio, las más nuevas primero, el tope |
| En el navegador | El escenario arma a FUNDAS «en camino» (a mano, 1 h) y las OC con QR de PLASTIFAR y FUNDAS. Capturas: la página del chofer antes de avisar (`32_oc_chofer.jpg`) y después (`33_oc_avisado.jpg`), la OC impresa con su QR (`34_oc_impresa.jpg`), la TV con FUNDAS en camino en 15–17 y las OC emitidas (`31_tv_en_camino.jpg`) |

| Página del chofer | Avisado | La OC impresa |
|---|---|---|
| ![OC chofer](../etapa-03/capturas-f7/32_oc_chofer.jpg) | ![OC avisado](../etapa-03/capturas-f7/33_oc_avisado.jpg) | ![OC impresa](../etapa-03/capturas-f7/34_oc_impresa.jpg) |

![TV con un viaje en camino](../etapa-03/capturas-f7/31_tv_en_camino.jpg)

**Base real:** `009_viajes.sql` se aplicó a `Recepcion` con `preparar_base.py` el 28/10 (el servicio no aplica scripts al arrancar: con el código nuevo y sin el script, `/oc/...` devolvía 500 y «vencer viajes» fallaba cada hora). Servicio reiniciado; `/oc/<código>` contesta 404 con un código desconocido, `/api/v1/oc/enlaces` 401 sin clave.

**Hueco tapado el 28/10, tras el push:** el puente aplicaba `proveedores/<almacén>.json` sin crear los enlaces (solo la ruta HTTP lo hacía): con el transporte DRIVE del clon, el módulo «Imprimir OC» no habría tenido ningún enlace (la base real tenía 7 proveedores con esperadas y 0 enlaces). Ahora `viajes.asegurar_enlaces` la comparten la ruta HTTP y el puente; `banco_viajes` lo prueba por las dos vías (62 comprobaciones). El puente se reinició con el código nuevo.

**Decisión de diseño:** la OC impresa la sirve el servicio (`/oc/<código>/imprimir`) y el WMS solo la abre: el QR y la página quedan en el mismo origen (en el clon el servicio va por `http` y una imagen suya dentro del WMS sería contenido mixto), y las líneas completas salen del SIC sin cargar el WMS. Los enlaces viajan por `sincronizar` y por el puente para no depender de una llamada en vivo del WMS al servicio (en el clon el WMS no alcanza la red local).

## Corte 3, C3 · El conteo provisional (28/10/2026)

| Qué | Resultado |
|---|---|
| `banco_conteos.py`, sección 10 (118 en total) | **Nace con el aviso:** al avisar el chofer, el servicio crea `PRV-yyyyMMdd-HHmm-NNN` por tomar, sin REC, con un renglón por master de las OC del viaje (de las líneas de OC del SIC; sin SIC, de lo esperado que mandó el WMS); el aviso `viaje.en_camino` lleva «Ver» y **«Tomar el conteo»** y nombra el PRV; la lista de conteos lo muestra como provisional con el enlace al viaje. **Se cuenta igual:** Ana lo toma desde el botón (el aviso del viaje se cierra), la pantalla lleva el rótulo PROVISIONAL · hasta que llegue el camión y «atrás» es el viaje; iniciar toma la foto del SIC; terminar lo deja **Finalizado sin evaluar** (ninguna diferencia, ningún recuento). **Nunca viaja al WMS:** ni `conteo.foto_sic` ni `conteo.capturado` del PRV. **Llega el camión:** el turno del QR cumple el viaje; en la pantalla del turno los productos de las OC del viaje vienen marcados; al crear la REC el servicio relee el stock del SIC: igual → el conteo de la REC hereda la foto y lo contado tal cual, queda Finalizado solo (contado por Ana, con la hora de inicio del provisional), la REC sigue las reglas de siempre (Existencia cerrada con su menor), al WMS van las copias de siempre del conteo de la REC y no hay aviso «Tomar»; el PRV queda **Confirmado** apuntando al conteo que lo heredó; la ficha y la pantalla del conteo lo dicen. **Se descarta** con su motivo cuando el stock cambió («stock cambió: 1652 53 → 48»: la REC nace con un conteo nuevo avisado al equipo), cuando estaba tomado pero sin iniciar, cuando el encargado cancela el viaje y cuando el viaje vence (cierre + 2 h; sin aviso abierto). El resumen del día no cuenta provisionales |
| `banco_viajes` (62), `banco_navegacion` (3 conteos abiertos: uno provisional), `banco_miniapp`, `banco_atencion`, `banco_llegada`, `banco_diferencias`, `banco_recepcion`, `banco_corte11`, `banco_turnos`, `banco_avisos`, `banco_citas`, `banco_render.js`, Node (73) | En verde con los cambios |
| Base real | `010_conteo_provisional.sql` aplicado con `preparar_base.py` (columnas `provisional`, `viaje_id`, `proveedor_nombre`, `confirmado_en`, `descartado_motivo`, `heredado_de`, `heredado_por`; `rec_id` admite NULL con la llave foránea repuesta); servicio y puente reiniciados |
| En el navegador | El escenario: Pedro tiene iniciado el provisional de FUNDAS (una línea contada). Capturas: la pantalla del conteo provisional (`35_conteo_provisional.jpg`) y el viaje con su conteo (`36_viaje_conteo.jpg`) |

| Conteo provisional | El viaje con su conteo |
|---|---|
| ![Conteo provisional](../etapa-03/capturas-f7/35_conteo_provisional.jpg) | ![Viaje con conteo](../etapa-03/capturas-f7/36_viaje_conteo.jpg) |

**Decisiones de construcción:** el provisional es una fila de `rec.conteo` con `provisional = 1`, `rec_id` NULL y su propio id `PRV-…` (el conteo de la REC conserva el id de la REC, que es lo que el WMS conoce); al confirmarse **no se renombra**: el conteo de la REC nace como siempre y hereda línea por línea la foto y la captura (las líneas de la REC que el provisional no tenía reciben la foto fresca del momento), con lo que los DetalleID siguen siendo los de la REC y las copias al WMS son las de siempre. La comprobación compara el stock de la foto con el stock releído por master (tolerancia 0.0001); el costo no se compara. Si el provisional estaba terminado y cubre todas las líneas, el conteo de la REC se finaliza solo con el perfil de quien contó (misma evaluación, mismo recuento si hay mayores); si estaba a medias, queda Iniciado a nombre de quien lo tenía. El WMS no cambia en C3 (clon sin nuevo push).

## Corte 3, C4 · La entrada del ERP ligada a la REC (28/10/2026)

| Qué | Resultado |
|---|---|
| `banco_entradas.py` (45) | **Reglas puras:** la consulta al SIC solo con referencias con forma de REC y OC numéricas, `Completa`, desde una fecha, sin CTE ni comentarios; ligar **por referencia** (ReferenciaID = id de la REC, aunque la fecha sea anterior) y **por OC** (una sola recepción del mismo proveedor, en la sucursal del almacén —el 102 de Optimar cuenta para el 101—, con fecha ≥ la de recibida, que no reclame otra REC); dos recepciones de la misma OC o una recepción que dos REC reclaman: ambigua, no se liga; una entrada ya ligada no se reutiliza; el plazo en días hábiles salta fin de semana y feriados. **El servicio:** una REC recibida sigue reservando su OC hasta que se liga (ajuste 8); `revisar` busca por la referencia y las OC de las REC recibidas sin entrada, en DPE y en Optimar, y deja en `meta` cuándo revisó; al ligar quedan el número, la base, la fecha, la factura y la fuente, la copia `rec.entrada_erp` sale al WMS (P con el `entryID`, Q «Exportado ERP», la fila del historial), quien recibió lo sabe (informativo) y la ficha muestra el paso hecho; volver a revisar no liga ni copia dos veces. Sin referencia se liga por OC cuando es única; con dos candidatas queda para Compras hasta que llegue la referencia (también en Optimar). **La tarea a Compras:** al segundo día hábil nace `entrada.pendiente` (Carla, con el id para copiarlo en Referencia y «Ver REC»; recordatorio a las 24 h y escalamiento al `aprobador_ajustes` a las 72 h), la REC queda «avisada», el inicio de Compras dice «Registrar la entrada en el ERP», la ficha lo muestra como paso actual; una REC avisada no se vuelve a avisar; al ligarse, la tarea se cierra y el mensaje se edita; recibida el viernes, el lunes todavía no (el fin de semana no cuenta). La REC que nace del viaje lleva `viaje_id`; el resumen cuenta las REC recibidas sin entrada; la copia sale por `sincronizar` |
| Node (74) | `turnosEntradaErpParaHeader` (pura): P con la lista del servicio y Q Exportado ERP; lo que Compras tecleó en P no se pisa; Q ya cerrada no se toca. En `recoger.test.js`: la copia `rec.entrada_erp` deja P con el número, Q «Exportado ERP» y la tercera fila del historial; repetir las copias no duplica ni pisa |
| `banco_navegacion` (la ficha con seis pasos: «Entrada en el ERP» pendiente de Compras aunque el camión ya salió), `banco_llegada`, `banco_recepcion`, `banco_avisos`, `banco_conteos`, `banco_viajes`, `banco_miniapp`, `banco_corte11`, `banco_atencion`, `banco_diferencias`, `banco_render.js` | En verde con los cambios |
| Base real | `011_entrada_erp.sql` aplicado con `preparar_base.py` (`viaje_id`, `entrada_erp` pendiente/avisada/ligada, `entrada_erp_id/base/fecha/factura/fuente/en`, `entrada_avisada_en`); servicio y puente reiniciados; clon V40 @94 con la copia `rec.entrada_erp` |

**Decisiones de construcción:** el cursor por `RecepcionID` del plan no sirve (el id lleva la sucursal: 101…, 202…, 203… no crecen en un solo orden): el servicio busca **por candidatas** (las referencias y las OC de las REC recibidas sin entrada, desde 7 días antes de la más vieja) en las dos bases, cada 10 minutos desde el hilo de tareas. Solo cuentan las OC de las líneas que vinieron. La reserva de la OC termina al ligarse; los 30 días quedan como tope de seguridad si nunca se liga. El paso «Entrada en el ERP» de la ficha es «pendiente» hasta que Compras recibe la tarea («actual» desde entonces) y «hecho» al ligarse: para el almacén una REC con el camión fuera sigue viéndose terminada. La columna P del WMS lleva la misma forma que teclea Compras (`[{doc, entryID, fileUrl, fuente, base, fecha}]`), así `cierre_semanal` y la auditoría de entradas leen la llave sin cambios; si Compras ya había tecleado P, el servicio no la pisa (solo cierra Q y deja la fila del historial). Nada escribe en el ERP.

## Corte 3, C5 · Las diferencias se deciden en el WMS (28/10/2026)

| Qué | Resultado |
|---|---|
| `banco_diferencias.py` (76, portado a la API) | **La mini app ya no decide:** las rutas de decidir, aprobar, rechazar, referencia, tomar y cerrar contestan «se deciden en el WMS» sin tocar nada; la página muestra la evidencia (SIC 30, recuento 29), el nivel y el aviso, sin formulario. **La API para el WMS** (`/api/v1/diferencias/<id>/decidir`, `/api/v1/ajustes/<id>/aprobar|rechazar|referencia`, `/api/v1/investigaciones/<id>/tomar|cerrar`, con el `UsuarioID` del WMS): las mismas reglas que antes (texto de «Otro», motivo que exige investigación, permiso por rol y almacén, tope de gerencia, forma de la referencia, 5 y 10 caracteres), 403 para un usuario que no está en la copia, y la respuesta trae la fila de la pestaña. **Los avisos siguen** (a quien recontó y al ADMIN; a gerencia; al auditor; la referencia a quien decidió; el vencimiento) con «Ver» y «se decide en el WMS», sin botones de decisión; se cierran y se editan igual. **La pestaña:** la copia `diferencia.fila` sale al nacer la diferencia y en cada cambio (Ajustada por Ana con el motivo y la fecha de cierre; Vencida con el auditor) y por `sincronizar`, junto con los motivos |
| Node (75) | `turnosFilaDiferencia` (una celda por columna, nunca `undefined`), `turnosDiferenciasOrdenar` (por decidir primero, cerradas al final), `turnosDecisionCuerpo` (solo campos conocidos; acción desconocida o sin id: error). En `recoger.test.js`: dos copias `diferencia.fila` del mismo DifID dejan una sola fila con el último estado; `diferenciasListar` lista la pestaña del almacén; `diferenciaDetalle` trae la evidencia del conteo y del recuento desde `WMS_Conteos_Detalle`; repetir las copias no duplica |
| `banco_navegacion` (la ficha dice «Ver la diferencia»), `banco_conteos` (la fila sale por sincronizar), `banco_miniapp`, `banco_corte11`, `banco_avisos`, `banco_llegada`, `banco_render.js` | En verde con los cambios |
| Clon V40 @95 | Recepción → pestaña **Diferencias** (`Controller_Diferencias.js`, `View_Diferencias.html`, `JS_Diferencias.html`): lista pendientes/todas, detalle con la evidencia, y los botones por estado (decidir con motivo y salida; aprobar/rechazar; referencia; tomar/cerrar la investigación). Por el puente DRIVE la decisión viaja en `decisiones/<clave>.json`, el puente la aplica con el perfil del usuario del WMS y el resultado vuelve en `estado/avisos.json` (`decisiones`); la pantalla lo sondea hasta un par de minutos. Por HTTP el servicio contesta al momento. Las filas de las diferencias que ya existían se emitieron el 28/10 para que la pestaña arranque completa |

**Decisiones de construcción:** el servicio sigue siendo el dueño de la regla: el WMS manda la acción con el `UsuarioID` de su sesión y el servicio la aplica con la misma función que usaba la mini app (`diferencias.aplicar_decision` → `resolucion.*`), volviendo a comprobar el permiso con su copia de usuarios y funciones; las copias al Header no cambian. La pestaña `WMS_Diferencias` la escribe solo el servicio (una fila por DifID, idempotente), con los usuarios como nombres; el módulo la lee y, para la evidencia, usa lo que el WMS ya tiene en `WMS_Conteos_Detalle`. Los avisos de Telegram se mantienen (plazos, recordatorios y escalamientos) sin botones de decisión; los botones viejos, si alguien los toca, mandan el enlace para ver la diferencia y recuerdan dónde se decide. Lo no esperado y el sobrante siguen en la mini app (decisión 4 pendiente).

## Corte 3, C6 · El recuento no frena la recepción; sin montos para el piso (29/10/2026)

| Qué | Resultado |
|---|---|
| `banco_llegada.py` | Regla pura: con el conteo del estante «Con diferencia» y el recuento por tomar, la llegada **sí** se puede contar; manda el primero de la cadena (un conteo iniciado sigue bloqueando aunque exista un recuento finalizado) |
| `banco_conteos.py` | Con el recuento iniciado, la llegada de la REC ya está lista y avisada («Llegada lista para contar»). La REC 2 se recibe con el recuento por tomar; el recuento tardío la deja «Recibida» (no vuelve a «Existencia con diferencia»). La pantalla del recuento dice por qué existe (el conteo de Ana), quién lo tomó, que no frena la llegada, y, ya recibida, que la entrada del ERP no está ligada; sin «RD$». La ficha: la llegada hecha antes que el recuento, y el recuento hecho «1 con diferencia». Los motivos del Header y los textos al finalizar, sin montos. Las copias por sincronizar incluyen ahora `rec.llegada` |
| `banco_navegacion.py` | Los siete pasos en orden; con la llegada lista el camión manda aunque el recuento siga por tomar («no frena la llegada»); recibida y con el camión fuera, el recuento pendiente pasa a ser el actual; el escenario: REC B y REC D tienen el camión como paso actual, 3 llegadas listas en «Hoy en el 101» |
| `banco_diferencias`, `banco_miniapp`, `banco_corte11`, `banco_avisos`, `banco_entradas`, `banco_recepcion`, `banco_viajes`, `banco_render.js` | En verde con los cambios |

**Decisiones de construcción:** el recuento sigue naciendo igual (otra persona, a ciegas, solo las líneas relevantes) y sigue tomando su propia foto del SIC al iniciarse; lo que cambia es que ya no condiciona la llegada ni el cierre de la REC. Por eso la pantalla del recuento avisa, cuando la REC ya se recibió, si la entrada del ERP está ligada: si no lo está, lo que llegó puede no estar todavía en el stock del SIC y conviene recontar antes de guardarlo en el estante o esperar a Compras. El RD$ de la diferencia no desaparece: se calcula igual y vive en `WMS_Diferencias` (donde se decide) y en el aviso a gerencia; el piso ve cantidades. El WMS no cambió (sin push al clon): el módulo Diferencias conserva el monto porque lo usan el encargado y gerencia en la PC.

## Corte 3, C7 y C8 · El teórico del recuento y el QR de la OC con huella (29/10/2026)

| Qué | Resultado |
|---|---|
| `banco_conteos.py` (139) | Sección 11: **A**, con la entrada ya ligada: el recuento toma su propia foto (el SIC dice 135), no suma nada, 150 → +15, sin aviso. **B**, sin entrada ligada: foto 35, recibido 100 por la REC, teórico 135, recuento 150 → +15 persistente; quien recuenta ve «cuéntela también» sin cantidades ni la REC; la ficha de la diferencia trae «recibido sin entrada +100», el teórico y el detalle (REC, cantidad, fecha); la fila para el WMS lleva `RecibidoSinSIC` 100 y `SinEntradaSIC`; la copia `conteo.foto_sic` lleva lo recibido. En la sección 8 la REC 2 liga su entrada después de recibirse (si no, el recuento le sumaría los 300 de la bandeja: la regla actuando) |
| `banco_viajes.py` (76) | Las OC esperadas tienen su enlace desde que el WMS manda la lista; la API no repite el código (`existente`) y la copia `oc.enlace` lo lleva una sola vez; una OC sin enlace lo crea y devuelve código y QR; otro número de OC con el mismo código, el número sin código o recortado: la misma página «no existe»; en la base solo la huella SHA-256 (16 caracteres de `token_urlsafe`); revocar por la API y por el puente (`oc_revocar`): el QR viejo muere al instante, el nuevo abre, la copia marca la revocación; la OC recibida completa en el SIC: «Esta orden ya fue recibida» y no deja avisar; `sincronizar` y `estado/avisos.json` sin `oc_enlaces` |
| Node (76) | `turnosFilaOcEnlace`; la copia `oc.enlace` deja una fila por OC y almacén en `WMS_OC_Enlaces` y revocar la reemplaza; las dos columnas nuevas de `WMS_Diferencias` al final, con `RecibidoSinSIC` en la fila |
| `banco_navegacion` (111; el escenario toma las direcciones de las copias), `banco_corte11`, `banco_entradas`, `banco_recepcion`, `banco_diferencias`, `banco_llegada`, `banco_miniapp`, `banco_avisos`, `banco_atencion`, `banco_render.js` | En verde con los cambios |

**Decisiones de construcción:** el servicio guarda solo la huella, así que no puede volver a dar el código: el WMS lo conserva en `WMS_OC_Enlaces` y por eso reimprimir da el mismo QR; la lista `oc_enlaces` de `sincronizar`/`avisos.json` desaparece. Los enlaces del 28/10 se borran con el script 013 (el formato cambió) y nacen de nuevo con la siguiente lista de proveedores: hay que reimprimir las OC. El teórico del recuento se fija al iniciar (con la foto), no al finalizar, para que la evidencia no cambie si la entrada se liga mientras se cuenta; cuenta todas las REC recibidas del almacén sin entrada ligada (no solo la del recuento), porque esa mercancía también está en el estante.

## Corte 3, C9 · Varios camiones del mismo proveedor el mismo día (29/10/2026)

| Qué | Resultado |
|---|---|
| `banco_viajes.py` (94) | Sección 1: `fusionable` junta solo si repite una OC o es el mismo teléfono; `elegir_viaje` por OC declarada, el más viejo sin respuesta, ninguno con «ninguna». Sección 11: el camión A avisa a las 09:00 y el B a las 09:10 con otra OC desde otro teléfono: dos viajes (antes se juntaban); cada chofer ve solo su aviso; el A escanea otra OC desde su teléfono y se junta a su viaje; la puerta sabe los viajes de PLASTIFAR con sus OC y la hora (sin ids); el B llega primero y marca su OC: cumple su viaje (`ligado_por = puerta:oc`) y el de A sigue en camino; el aviso `turno.nuevo` dice la OC declarada; un tercer camión con «ninguna» no cumple nada; el encargado ve la alternativa, liga el viaje de A al turno (`ligado_por = 7`), lo deshace (vuelve a en camino) y no puede ligar uno que ya llegó; un camión sin respuesta cumple el más viejo (`puerta:proveedor`) |
| `banco_conteos.py` (152) | Sección 12: **A**, con la REC 7 recibida sin entrada (100 vasos en el estante), el conteo de existencia de la REC 8 toma la foto (35) y suma los 100: contó 135 y cuadra, sin el sobrante falso; quien cuenta ve «cuéntela también». **B**, Compras ya registró la entrada de la REC 7 y el servicio no la había ligado: al iniciar, la vuelta previa del ligado la liga, la foto es 135 y no hay nada pendiente: 135 cuadra, nada se suma dos veces. **C**, la REC 8 se recibe (otros 100 sin entrada); el provisional del tercer camión suma esos 100 (no los de la 7, ya ligada); en la puerta el chofer marca la OC del viaje (`puerta:oc`); la REC hereda el provisional con lo pendiente y su evidencia: 235 contra 135 + 100 cuadra; la copia `conteo.foto_sic` lo lleva |
| `banco_navegacion`, `banco_atencion`, `banco_miniapp`, `banco_llegada`, `banco_recepcion`, `banco_diferencias`, `banco_avisos`, `banco_entradas`, `banco_corte11`, `banco_turnos` | En verde con los cambios (`/empresas` sin `en_camino` cuando nadie avisó) |

**Decisiones de construcción:** la pregunta de la puerta aparece solo cuando el proveedor elegido tiene viajes en camino ese día, y entrega las OC avisadas y la hora, nunca ids; sin respuesta se conserva la regla anterior (el más viejo) para no frenar al chofer. Un aviso con OC distintas se junta solo por la huella del mismo teléfono, así el mismo chofer que escanea dos OC sigue siendo un camión. El viaje corregido por el encargado vuelve a «en camino» sin aviso nuevo en Telegram (la TV y el inicio de la mini app lo vuelven a mostrar). La vuelta previa del ligado corre solo cuando hay mercancía pendiente; lo que el SIC tiene pero no se puede ligar (dos candidatas) sigue en manos de Compras: es el único caso en que podría sumarse dos veces, y ya lleva su tarea `entrada.pendiente`. El banco de viajes dejó de cortar el código en el último guion (`token_urlsafe` puede traer `-`), lo que daba fallas al azar.

## La TV dividida por tipo de orden (30/10/2026)

| Qué | Resultado |
|---|---|
| `banco_corte11.py` sección 9 | La página trae el tema claro por omisión (`<body class="">`), las tarjetas y una sección por tipo (`kpis`, `camino`, `cita`, `probables`, `sin`, `oc`); con `?tema=oscuro`, `<body class="oscuro">`; `en_espera`, `en_atencion` y `llamado` llevan `proveedor` (y siguen sin chofer, placa ni factura); `en_patio` cuenta los atendidos sin salida |
| `banco_viajes.py` secciones 4 y 5 | El JSON de la agenda que la TV usa para «En camino» y la línea del día no cambió: en verde |
| Maqueta | `planificacion/etapa-04/maquetas/pantalla-tv.html`, aprobada el 30/10 (división, tema claro con interruptor) |
| 02/11 · botones y ventana del detalle | `banco_corte11.py` sección 9: la página trae la ventana (`modal`), los botones (`data-det`) y el escenario escalable; `en_espera` y `en_atencion` llevan `ocs`. `banco_viajes.py` sección 4: `ocs_detalle` con cada OC del viaje y sus productos. Capturas en vivo a 1920×1080 (con y sin la ventana) y a 1366×768 (escalada entera) |
| 02/11 · la puerta ofrece las OC sin aviso | `banco_viajes.py` sección 11: `/empresas` trae las OC abiertas de PLASTIFAR (la más nueva primero) y nada para MIDA; un turno sin aviso que marca la 10102402 la guarda sin cumplir viaje, la TV trae esa OC con sus productos, chofer y placa, y la pantalla del turno lo dice. `banco_conteos.py` sección 12: un turno sin viaje con la OC de la bandeja marcada premarca solo ese producto al crear la REC |
| 02/11 · mercancía desde el SIC | `banco_viajes.py` sección 11: una OC mandada sin productos muestra en la página del chofer las líneas del SIC, el viaje las guarda con lo pendiente (40 − 10 = 30) y el turno que la marca en la puerta las lleva al detalle de la TV. En vivo: el viaje de MEGAPLAX (OC 10102394) se completó con su línea del SIC |
| 02/11 · detalle del turno | `banco_corte11.py` sección 9: el turno de MIDA trae chofer, placa y las OC abiertas del proveedor con sus productos, sin viaje; la factura sigue sin salir en la pantalla. Captura en vivo con el turno 1 de MEGA PLAX (chofer, placa, viaje avisado, OC y producto) |
| 02/11 · bancos aislados del SIC real | `banco_viajes`, `banco_corte11`, `banco_miniapp` y `banco_turnos` creaban la app sin SIC y `crear_app` tomaba el real (`SIC.desde_env`, credenciales del `.env`): el banco de viajes falló el 02/11 porque la OC real 10102400 que usa de ejemplo quedó recibida el fin de semana. Ahora llevan `sic=SIC(consultar=lambda sql: [])`; los cuatro en verde |

**Decisiones de construcción:** las secciones se arman en el navegador desde `agenda.franjas[].esperados[]` por `origen` (el servicio no cambia la agenda); «Con cita hoy» queda vacía hasta que exista la fuente de citas pactadas (P1); sin pestañas porque la TV no se toca: una lista que no cabe rota cada vuelta con «+n más · i de k»; el llamado y el sonido (turno llamado y viaje nuevo) se conservan tal cual.

## El cambio de IP y los QR de las OC (30/10/2026)

| Qué | Resultado |
|---|---|
| Node (77) | `turnosEnlaceConBase`: la IP cambió y la ruta con el código se conserva; sin `TURNOS_URL` o sin dirección, tal cual; una dirección que no es de OC no se toca |
| `banco_render.js` | En verde antes del push al clon |
| Clon V40 @97 | `_turnosOcEnlaces_` entrega las direcciones con el `TURNOS_URL` actual; «Imprimir» abre el servicio en la IP de hoy (probado con la OC 10102396 tras crear `TURNOS_URL` en el clon, que no existía) |
| Node (78) y clon @98 | La IP viaja sola: `turnosBaseServicio` valida `http(s)://host[:puerto]`; al recoger por Drive, `base_url` de `avisos.json` queda en `TURNOS_URL_SERVICIO` (sin barra final) y manda sobre `TURNOS_URL` para los enlaces |
| `banco_corte11.py`, `banco_viajes.py` | `sincronizar` devuelve `base_url`; `estado/avisos.json` lo lleva |

## Pendiente

- [x] **Celular en la red de esta PC:** hecho el 15/10 (firewall en «Privada»; el QR abre y registra desde el celular).
- [x] **Recorrido en el clon, pasos 1, 2, 3 y 6** (ver «Recorrido en el clon»): registro con empresa y hora estimada, llamado en el celular, REC, «Me voy».
- [x] **Recorrido, pasos 4 y 5:** salida por QR y «Camión salió» (15/10, 101 y 202); Logística muestra la salida en gris.
- [x] **Paso 7, fuera de horario:** hecho el 15/10 con un cierre de prueba (14:10): el turno se dio igual, marcado, con el intento registrado; atendido por el encargado. Con el horario real (17:00) se repite si hace falta bajando el cierre un momento.
- [x] **Horarios de los almacenes:** cargados el 16/10 (10:00–17:00, sin almuerzo).
- [x] **Prueba en vivo de la migración:** hecha el 19/10 (ver arriba).
- [ ] **Recorrido de F2 en el clon:** poner `"atencion_en": "miniapp"` al 101 en `turnos/parametros/almacenes.json` (el servicio lo relee solo), reiniciar el puente, registrar un turno desde el celular, recibir el aviso en Telegram, atenderlo desde el botón, crear la REC y verla llegar al Header del clon con la fila del turno en «Atendido»; comprobar que la cola del clon lo muestra sin botones y que «Guardar avance» sobre esa REC se niega.
- [ ] **Recorrido de F3 en el clon:** con el 101 en `miniapp`, una REC desde el celular, el aviso «Conteo de existencia» con «Tomar», iniciar (la foto), contar a ciegas con una presentación, finalizar con una diferencia menor y una mayor, ver el RCT en el Header del clon con su padre, y comprobar la foto de un master con presentaciones contra el Reporte de Stock del WMS.
- [ ] **Recorrido de F4 en el clon:** con tu alias como segunda persona (el recuento), una diferencia hasta el tope con referencia y otra de más de RD$ 5,000 aprobada por el alias como gerencia (función `aprobador_ajustes`); ver el RCT del clon pasar a «Cerrado con Ajuste» con fecha, motivo y referencia; una investigación tomada por un usuario con la función `auditor`.
- [ ] **Recorrido de F5 en el clon:** una REC con conteo terminado, «Llegada lista» en el bot, la llegada a ciegas con una avería (foto) y una entrega incompleta con conduce; otra con sobrante decidido por el alias como Compras; ver Q, K, el conduce y el historial en el clon, y Logística en solo lectura.
- [ ] **Recorrido final de F7 en el clon:** el almacén 101 en `miniapp`: la cola del WMS sin los turnos del servicio (solo el conteo), Mis tareas y Logística con la insignia «mini app» y en solo lectura; «Camión salió» desde la mini app y la hora en la col. M y el historial; las pantallas nuevas en el celular (Telegram) con el MainButton.
- [ ] **Credenciales del SIC en `turnos/.env`** (`SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`, `SQL_DRIVER`): hoy el servicio las toma del `.env` de la raíz.
- [ ] **Paso 8, lo que falta:** 8.1 OC de más de 30 días con «un mes más atrás», 8.2 entrega parcial, 8.3 no esperado (ya rápido: confirmar), 8.4 factura repetida, 8.6 rechazo sin OC con el correo (203-1, correos al alias del usuario), 8.7 la misma OC no ofrecida dos veces. 8.5 (sin placa) hecho.
- [x] **Push al clon:** 28/10, V40 **@93** con C2 (el botón «Imprimir OC con QR» en la cola de llegadas, `turnosOcsImprimibles` y los `oc_enlaces` por sincronizar; la cuenta del clon, tras los 73 de Node y los bancos). Antes 20/10, V40 **@92** con F7 (la insignia «mini app» y la solo lectura en Mis tareas, Ejecución y Logística; la cola retirada para los almacenes en la mini app; turnoSalida negado para los turnos del servicio; la cuenta del clon, tras los 72 de Node y los bancos), antes 19/10 **@91** con F5 (rec.llegada con Q, K, el conduce y la fila del historial; rec.entrega y rec.no_esperado), antes **@90** con F4 (las copias del Header del conteo decidido), antes **@89** con F3 (las copias del conteo y del recuento; hecho con la cuenta del clon tras los bancos y los 70 de Node) y, antes, **@88** con F2 (el WMS aplica las copias del servicio, manda sus REC manuales abiertas y deja de solo lectura la cola y las REC de la mini app), hecho con la cuenta del clon tras los bancos y los 69 de Node. Antes, el mismo día, **@87** con la publicación de `WMS_Usuarios` sin contraseña (F1), verificado bajando la versión. Antes, el 16/10, **@86** (verificado bajando la versión: idéntica a la carpeta). Lo único del WMS que cambió desde @85 es `Controller_Reportes.js` (Rotación sin el 524); el ajuste del 16/10 es todo del servicio.
- [ ] **Recorrido manual del corte 1** (la lista original, cubierta por el paso 8):
  - OC de más de 30 días, con el botón «un mes más atrás»;
  - entrega parcial;
  - no esperado;
  - factura repetida;
  - chofer sin placa;
  - rechazo sin OC con el correo;
  - Logística en solo lectura;
  - la misma OC no ofrecida dos veces;
  - la recogida única por el puente, con las fotos en Drive.
