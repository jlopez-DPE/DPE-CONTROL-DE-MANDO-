# Etapa 6 · El bot de auditoría y la recepción en el cierre — plan

Escrito el 07/11/2026, después de leer el ciclo del cierre completo: `ciclo.py`, `cargar.py`, `reglas.py`, `regla_r12.py`, `cierre_conteos.py`, `dinero.py`, `pulso.py` y `entrega.py`. También se leyeron `salud.py`, `notificar.py`, `base.py`, `programar_tareas.ps1` y el esquema `aud` de AuditoriaCierre. Del lado de recepción se revisaron las vistas `aud` (016, 018), `diccionario-aud.md`, `/api/v1/salud`, el enlace del expediente y el flujo de n8n del bot de recepción.

## Estado

**Visto bueno del usuario el 07/11/2026.** Las ocho decisiones de la sección 9 quedaron resueltas: siete como se recomendaron y la de la OC atrasada con su propia regla. Además, cuatro precisiones que se incorporaron al plan: la OC atrasada según el P90 del proveedor, la marcha blanca, los feriados de 2027 en la R00 y la R18 en «modo prueba» mientras `recuento_misma_persona` esté en `true` (corregida el 10/11).

**Fase actual (11/11/2026): F0 a F6 hechas en la PC. La etapa 6 está construida y probada; nada está prendido todavía.** El bot sigue apagado (falta pegar sus nodos en el flujo del cierre y el visto bueno) y la página de recepción de los PDF también (`recepcion.pagina_pdf = 0`, hasta que se revise). El latido y la vuelta corta están listos y sin programar: falta importar el flujo de salud en n8n y correr `programar_tareas.ps1` como administrador. Lo que sigue es encender, un aviso a la vez (sección 7).
- El cierre lee la recepción, carga las OC del SIC y su R00 avisa por el servicio, las vistas y los feriados.
- Las reglas de recepción están prendidas (`recepcion.reglas_activas = 1` desde el 10/11 12:37, después de una corrida en seco sin casos reales).
- Lo de prueba (`es_prueba`, 022) no se juzga. `piloto.inicio` sigue vacío, así que hoy todo lo del servicio es prueba.
- La R16 junta facturas solo a 12 meses o menos.

| Fase | Estado | Qué está hecho |
|---|---|---|
| Lectura y plan | **Hecho** | Se leyó el ciclo completo del cierre y el lado de recepción (sección 0). Plan escrito el 07/11 y actualizado el 10/11 con el visto bueno |
| F0 · Recepción: la 020 y `auditoria_cubre` | **Hecho** (10/11) | `020_auditoria.sql`, aplicada en la base real: la confirmación por ausencia y el conduce sin firma en `aud.recepciones` y `aud.entregas`; `turnos.agenda` con `aud.agenda`, que la jornada escribe a las 17:00 para el próximo día hábil. El intento de factura repetida queda en `aud.movimientos` (`turno` / `factura_repetida`). `conteos.recuento_misma_persona` queda en `aud.salud`. `auditoria_cubre` en `avisos.json` (vacío: todavía no cubre nada). `banco_aud` con 10 pruebas nuevas; regresión en verde (1,852, Node 79, render). Diccionario `aud` al día |
| F1 · `cargar_recepcion.py`, la R00 de recepción y las OC | **Hecho** (10/11) | `lector_recepcion.py`: solo lectura en capas (ApplicationIntent=ReadOnly, el seguro que niega y anota en `ctl.escritura_negada`, la sesión como `aud_lector`). `cargar_recepcion.py`: 14 vistas a `mod.fct_rec_*`, ventana de 45 días más lo abierto, idempotente, en su lugar, lo borrado marcado, fechas en hora local, la última lectura del SIC en cada lote. `cargar_oc.py`: OC pendientes e historial, `mod.der_oc_plazo` con paridad contra `citas.py`. La R00 de recepción y de feriados en `salud.py`. `sql/03_recepcion.sql` aplicado. Bancos `banco_cargar_recepcion` (53) y `banco_oc` (31); regresión del cierre en verde (21 bancos, 780). Detalle y tiempos en `resultados-pruebas.md` |
| F2 · Las reglas R16–R26 y las ampliaciones de R04, R08 y R12 | **Hecho** (10/11) | `reglas_recepcion.py` y `sql/04`, 12 bancos (bordes al minuto, feriado, fin de semana, línea base, paridad con el servicio en R16 y R26), las reglas viejas iguales sobre la misma copia y la corrida en seco (`corrida-en-seco-2026-11-10.md`). El interruptor `recepcion.reglas_activas` pasó a 1 el 10/11 (antes de F3) |
| Antes de F3 · lo de prueba, R16 a 12 meses, los atrasados y la PC | **Hecho** (10/11) | `turnos/sql/022` (aplicada en la base real) y `cierre_semanal/sql/05`. `es_prueba` en turnos, viajes y RECs, heredada en 18 vistas `aud`: nace por `piloto.inicio` y el Admin la pone desde la ficha. El cierre no juzga lo marcado y justifica lo que se marca después. R16 a `recepcion.factura_repetida_meses` (12). `entrega.retenidos` (la semana 45 y octubre no salen solos). El diagnóstico de la PC (se apaga y viaja), con la propuesta del servicio sin aplicar y `energia_pc.ps1` para el usuario. Dónde aparecerían los hallazgos nuevos antes de F4 (`salidas-reglas-nuevas-2026-11-10.md`). Interruptor en 1. Regresiones en verde |
| F3 · El bot de auditoría, `destinatarios.json` y su flujo de n8n | **Hecho en la PC, apagado** (10/11) | `mensajes_auditoria.py`, `destinatarios.py` (+ ejemplo), `sql/06` (`aud.mensaje`, `aud.revisado`), `bot_auditoria.py` en el ciclo: por rol, sin repetir, edita al cerrarse, recordatorios, marcha blanca, [Revisado] por buzón. `n8n/avisos_auditoria.json` con `probar_flujo_auditoria.js`. Tres bancos. Nace apagado (`auditoria.bot_activo = 0`). Falta: importar el flujo (y decidir un bot o dos: un bot tiene un solo disparador), los chats en `destinatarios.json` y el visto bueno para prender |
| F4 · El cierre diario y la página de recepción de los PDF | **Hecho en la PC, apagado** (10/11) | `recepcion_cierre.py` (los números del periodo: cómo cerró, decisiones, lo que viene, el control y la semana del Admin), los informes en `mensajes_auditoria.py` y `bot_auditoria.informes()` (el cierre de control al Admin y el de recepción a gerencia en la vuelta de las 18:10; la semana el lunes y el mes el primer día hábil; sin sonido, sin botones y sin editarse), `recepcion_pdf.py` (la página «Recepción» al final de los tres gerenciales, con tendencia en la semana y el mes) y `sql/08` (solo parámetros). La página nace apagada (`recepcion.pagina_pdf = 0`). `banco_cierre_diario` (78) y el ejemplo en `cierre-diario-ejemplo.md` con la captura de la página. Falta: que el usuario revise la página y los textos, y prender |
| F5 · La salud: el latido y su flujo | **Hecho en la PC, sin programar** (10/11) | `vigilante_salud.py` (el latido cada 5 minutos: `{ok, alertas[], hora}`, las horas del cierre, a quién avisar y el calendario; sin claves ni direcciones). `n8n/salud_recepcion.json` con los dos modos en un parámetro (`empujado` y `directo`), armado desde cuatro `.js` legibles; `probar_salud.js` con 24 casos. El mismo juicio en Python (`juez_salud.py`) para `--sin-n8n`, con paridad paso a paso contra el flujo. **La vuelta corta** (`ciclo.py --corta`, decisión 5), que ninguna fase había construido: `cargar.py --corta`, `reglas.py --recepcion`, 21 segundos medidos. `logs/vueltas.json` con la hora de la última vuelta completa y de la última corta: si el cierre deja de correr, n8n avisa. Las dos tareas nuevas en `programar_tareas.ps1`, sin sesión iniciada. `banco_vigilante_salud` (82). Falta: importar el flujo, las variables de n8n, `N8N_SALUD_WEBHOOK` y `N8N_SALUD_TOKEN` en el `.env`, y que el usuario corra `programar_tareas.ps1` |
| F6 · La transición, la semana simulada y la regresión | **Hecho en la PC** (11/11) | `transicion.py`: el relevo de un aviso sale por el bot de auditoría solo cuando el servicio deja de mandarlo, con una sola lista (`auditoria_cubre` de `avisos.json`) y la misma regla en los dos lados (`eventos.sale_por_el_servicio`); `cubre_con` para las tres reglas que salen como línea del cierre diario. `banco_transicion.py` en los dos lados: el mismo día con la transición en true, en false y a medias, sin duplicados ni huecos. `banco_semana_auditoria.py`: la semana simulada, que escribe `semana-simulada.md` (la tabla por rol) y `catalogo-auditoria.md` (el texto real de cada mensaje). La regresión de los dos lados en verde |

El detalle de cada fase está en la sección 11.

---

## 0. Lo que ya existe y cómo encaja

**El cierre (AuditoriaCierre)**

- Corre en esta PC: `ciclo.py` cada 30 minutos, de 07:30 a 18:00 de lunes a viernes, y `ciclo.py --dia` a las 18:10.
- Cada vuelta hace lo mismo en este orden: carga (`cargar.py --diario`), salud de las fuentes (R00), reglas R01–R15 y el mensaje (`pulso.py`, hoy solo el «paquete» para los botones).
- A las 18:10 salen además los PDF (`entrega.py`): operativo y gerencial del día, de la semana y del mes.
- Cada hallazgo vive en `aud.hallazgo`. Tiene huella, código citable (H45-0012), severidad B o A (se muestran como crítico u observación), estado y edad en horas hábiles.
- Si una corrida ya no ve un hallazgo, **no lo cierra**: lo marca «Desaparecida» (decisión de Victor del 21/09).
- La primera corrida de cada regla es su **línea base**: lo que nace ahí es «heredado», con plazo propio, y no cuenta para la semana ni avisa.

**El bot del cierre**

- Es «Cierre Diario DPE», manejado por n8n (`[servidor de n8n]`, un servidor en la web).
- La PC empuja a n8n por webhook (`N8N_CIERRE_WEBHOOK`). n8n guarda el paquete y contesta los botones con páginas ya redactadas.
- **n8n no puede entrar a esta PC ni a sus bases.** El bot de auditoría será este mismo bot, ampliado.

**El bot de recepción**

- Es el servicio de `turnos/`, en esta misma PC, con su propio bot que lee mensajes por `getUpdates`.
- Sus avisos marcados como de auditoría (`bot: auditoria` en `avisos.json`) hoy le llegan al Admin con «(auditoría)», porque `transicion_auditoria` está en `true`.
- Ya tiene un flujo de n8n que manda, edita y borra mensajes y contesta con el ID de cada uno (`turnos/n8n/avisos_recepcion.json`). Ese es el patrón para que el bot de auditoría pueda editar un mensaje cuando el caso se resuelve.

---

## 1. Qué lee el cierre de cada vista

**Conexión.** Se usa `aud_lector`. Mientras la instancia siga en modo solo Windows, se entra con la sesión de Windows de esta PC. Las dos bases están en `localhost\SQLEXPRESS`.

- La cadena va en el `.env` del cierre: `RECEPCION_SERVER`, `RECEPCION_DATABASE`, `RECEPCION_USER` y `RECEPCION_PASSWORD`; vacío quiere decir Windows.
- El cierre **solo** lee las vistas `aud.*`. Nunca lee `rec.*`, `turnos.*` ni `av.*`.
- El seguro de `base.py` (se niega a conectar si el servidor es el del ERP) se repite para esta conexión: se niega a escribir en Recepcion. La conexión abre con `ApplicationIntent=ReadOnly` y el login solo tiene `SELECT` sobre `aud`.

**`cargar_recepcion.py`, un lote más del cierre.**

- Cada lectura deja su fila en `ctl.extraccion` (`fuente = 'RECEPCION'`, una por vista), y cada fila cargada lleva su `extraccion_id`.
- **Es incremental por fecha:** se relee la ventana de los últimos `recepcion.dias_ventana` días (45), más todo lo que siga abierto de cualquier fecha, como hace R05 con los tránsitos.
- Lo cargado se actualiza en su lugar por su llave (MERGE): una REC cambia de estado.
- `ctl.marca_agua` guarda hasta dónde se leyó.
- Las fechas de Recepcion vienen en `datetimeoffset` (−04:00) y se guardan sin zona, en hora local, como todo el cierre.

| Vista | Va a | Lo que el cierre usa |
|---|---|---|
| `aud.recepciones` | `mod.fct_rec_recepcion` | Estado, proveedor, factura, quién creó, contó, confirmó y recibió, la entrada del SIC ligada (`entrada_erp`, `entrada_erp_id`, `entrada_erp_base`, `entrada_erp_en`) y el tipo de entrega. **Con la 020** se agregan: la confirmación por ausencia (`confirmar_delegado_a`, `_motivo`, `_en`) y el conduce sin firma (`sin_firma`, `testigo_id`, `testigo_confirmado_en`) |
| `aud.lineas` + `aud.lineas_oc` | `mod.fct_rec_linea` | Recibido por producto (lo que quedó, ya sin lo devuelto), lo devuelto con su motivo, lo que faltó y su valor, las OC: la comparación con la entrada del SIC, entregas por proveedor y faltantes |
| `aud.conteo_lineas` + `aud.conteos` | `mod.fct_rec_conteo_linea` | Quién contó cada producto (estante y recuento), la existencia del SIC al iniciar (`stock_foto`), los provisionales descartados |
| `aud.diferencias`, `aud.ajustes`, `aud.investigaciones` | `mod.fct_rec_diferencia`, `_ajuste`, `_investigacion` | Estados y fechas: sin decidir, sin aprobar, sin referencia, vencidas; la referencia del SIC de cada ajuste; las menores |
| `aud.correcciones` (018) | `mod.fct_rec_correccion` | Las líneas corregidas después de ver lo esperado, con su motivo |
| `aud.turnos` | `mod.fct_rec_turno` | Llegada, atención y salida: el tiempo en patio |
| `aud.avisos` | `mod.fct_rec_aviso` | Avisos sin respuesta o fallidos, tiempos de respuesta (sin el texto: no hace falta) |
| `aud.movimientos` | `mod.fct_rec_movimiento` | Solo lo que necesita una regla: `factura_repetida` (nuevo en la 020) y `llegada_reabierta` (para el detalle) |
| `aud.usuarios` | `mod.dim_rec_usuario` | Los nombres, para que el mensaje diga «confirmó Ana» y no «8» |
| `aud.salud` | No se carga: se lee en cada vuelta | Para la R00 de recepción |
| **`aud.agenda`** (nueva, 020) | `mod.fct_rec_agenda` | Los camiones esperados mañana, para «Lo que viene» |

**Lo que hace falta del lado de recepción (`turnos/sql/020_auditoria.sql` y unas líneas del servicio).** Es lo que el prompt pide decir aquí:

1. Agregar a `aud.recepciones` y `aud.entregas` las columnas del 07/11 (019): la firma, el testigo y la confirmación por ausencia. Hoy no están, porque las vistas eligen sus columnas una por una.
2. **`aud.agenda`.** Las citas viven en `turnos/parametros/citas.json`, no en la base. Habría una tabla `turnos.agenda` que la jornada llena cada día hábil a las 17:00 con `citas.manana()`: proveedor, franja y origen (acordada, por OC o habitual), más los viajes avisados. La vista la expone.
3. **El intento de factura repetida.** Hoy el servicio lo rechaza en pantalla («Esa factura ya está registrada en la REC-…») y no deja rastro. Pasaría a quedar en `bit.movimiento` como `factura_repetida`, con la REC que ya la tenía, el proveedor, la factura y quién lo intentó.
4. **La transición aviso por aviso** (sección 7): `avisos.json` gana la lista `auditoria_cubre`, con los tipos que ya cubre el bot de auditoría.
5. **`recuento_misma_persona` a la vista** (10/11, para la R18 en «modo prueba»): el servicio deja el valor vigente de `conteos.json` en `turnos.meta` (`conteos.recuento_misma_persona` = `1` o `0`) al arrancar y cada vez que relee el archivo. Se ve en `aud.salud`, sin columnas ni vistas nuevas.

**Del SIC, lo que el cierre ya carga y alcanza:** el kardex (`mod.fct_movimiento`, con los ajustes 8, 9, 17 y 18 por documento) y las compras (`mod.fct_recepcion_erp`, con factura, OC, proveedor y cantidades).

- **Falta solo una carga:** las OC (`TsupOrdenesCompras` + detalle) a `mod.fct_oc` (con `pendiente`; la vista `mod.v_oc_pendiente`) y el plazo de cada proveedor a `mod.der_oc_plazo`, para «OC atrasadas por proveedor» (F1, 10/11). Entran las pendientes y, para el P90 de cada proveedor, el historial de las completas del último año (decisión 7).
- Con las restricciones de siempre: sin `--` ni CTE, subconsultas en el FROM, fechas `'YYYYMMDD'`, `COLLATE DATABASE_DEFAULT`.

---

## 2. Comprobaciones independientes contra el SIC

Las hace el cierre con lo que **él** leyó del SIC, no con lo que el servicio dice.

| Comprobación | Cómo |
|---|---|
| **La entrada ligada existe y coincide** | Para cada REC con `entrada_erp = ligada` se busca en `mod.fct_recepcion_erp` la entrada `entrada_erp_id` de la base `entrada_erp_base`. **Tiene que existir.** Mismo proveedor (por RNC o por ID) y la OC de la entrada entre las de la REC. Por producto, al master y con su factor, `cantidad + oferta` de la entrada contra el `recibido` de la REC: tolerancia de redondeo por factor (`recepcion.tolerancia_factor`, media unidad de la presentación más chica). |
| **La referencia de cada ajuste existe** | Para cada ajuste del servicio con `referencia_sic` se busca en `mod.fct_movimiento` un documento de ajuste (clases 8, 9, 17, 18) con ese número, **del mismo master** (con el factor), en el mismo edificio (101 y 102 juntos), por la cantidad de la diferencia (el mismo margen que `cierre_conteos`: el 2 % o media unidad). Una referencia que no aparece, o que es de otro producto o de otra cantidad, es hallazgo. |
| **Cada recepción recibida tiene su entrada en el plazo** | `recibida_en` + 2 días hábiles → tarea a Compras; + 5 → bandera alta. Cuenta lo que el **cierre** ve en el SIC: si el servicio no la ligó pero el SIC tiene una entrada con la referencia `REC-…` en `ReferenciaID`, el cierre la da por buena y lo dice («el SIC la tiene; el servicio no la ligó»). |

---

## 3. Las reglas

**Las gravedades del prompt no existen en el cierre.** El cierre tiene B (crítico: la semana no cierra) y A (observación). Quedó así (decisión 2, resuelta el 07/11):

- **Alta** = B: sale en el momento y la semana no cierra mientras siga abierta.
- **Media** = A: va en el cierre diario.
- **Baja** = no es hallazgo: es una sección del cierre, con cifras, que no toca el estado de la semana.

Todos los umbrales van en `ctl.parametro`, con «valor inicial, por confirmar».

**Lo que se amplía en vez de duplicarse.**

| Del prompt | Regla existente | Cómo |
|---|---|---|
| Entrada distinta de lo recibido | **R04** (recepción del WMS contra la compra del ERP) | Hoy R04 parea la tarea del WMS con la entrada por su cuenta. Las RECs del servicio llegan al WMS como tareas (`REC-…`). Para ellas el pareo usa **el ligado del servicio** (`entrada_erp_id`) y, si no cuadra, sale el tipo nuevo `ENTRADA DISTINTA DE LO RECIBIDO` (B), con las comprobaciones de proveedor y OC. «Registrada antes de llegar» ya existe en R04 y se queda. |
| Recepción sin entrada en el SIC | **R04** (`EN WMS SIN ERP`, hoy B de inmediato) | Para las RECs del servicio pasa a escalonada: `ENTRADA PENDIENTE, EN PLAZO` no es hallazgo hasta los 2 días hábiles. Desde ahí es `ENTRADA PENDIENTE` (A) con la tarea a Compras. A los 5 días hábiles es `ENTRADA PENDIENTE, VENCIDA` (B) y bandera al Admin. Las tareas del WMS que no son del servicio siguen como hoy. |
| Referencia que no existe | **R12** (conteo sin reflejo en el ERP) | R12 busca un ajuste que cuadre con la diferencia. Se agrega el tipo `REFERENCIA QUE NO EXISTE` (B): el ajuste que el servicio dio por registrado con una referencia que en el SIC no es un ajuste de ese producto y esa cantidad. |
| Stock negativo en la foto del SIC | **R08** (saldo negativo al corte) | Se agrega el tipo `NEGATIVO AL CONTAR` (A): la existencia del SIC era menor que cero cuando empezó el conteo (`stock_foto`). R08 mira la foto de las 19:00 y esto mira el momento del conteo. |

**Las reglas nuevas, de la R16 en adelante.**

| Regla | Se enciende cuando | Sev. | Lee |
|---|---|---|---|
| **R16** Factura repetida | El servicio rechazó una factura que ya estaba en otra REC (`factura_repetida`, 020); **o** el SIC tiene dos entradas no anuladas con la misma factura del mismo proveedor (clave de factura sin espacios ni guiones, como `validar.clave_factura`) | B | `fct_rec_movimiento`, `fct_recepcion_erp` |
| **R17** Conteo corregido después de ver lo esperado | Alguna línea con `corregida = 1` (`aud.correcciones`), una por REC, con las líneas y el motivo | B | `fct_rec_correccion` |
| **R18** Misma persona | La misma persona contó la línea en el estante y la volvió a contar en el recuento del mismo producto. **Con `recuento_misma_persona` en `false`: B y bandera alta.** Con el parámetro en `true` va en «modo prueba» (abajo) | B (A «modo prueba») | `fct_rec_conteo_linea`, `aud.salud` |
| **R19** Investigación vencida | `vence_en` pasó (3 días hábiles) y sigue abierta | B | `fct_rec_investigacion` |
| **R20** Ajuste sin referencia | Aprobado (o sin gerencia) y sin `referencia_sic` 1 día hábil después | B | `fct_rec_ajuste` |
| **R21** Diferencia sin decidir | `Persistente` 2 días hábiles después del recuento | A | `fct_rec_diferencia` |
| **R22** Ajuste sin aprobar | `requiere_gerencia` y `propuesto` 2 días hábiles sin respuesta | A | `fct_rec_ajuste` |
| **R23** Confirmó quien contó | `recibida_por = confirmar_delegado_a` (07/11), con el motivo: ausentes o sin respuesta | A | `fct_rec_recepcion` |
| **R24** Chofer se negó a firmar | `sin_firma = 1`; el detalle dice si el testigo ya confirmó | A | `fct_rec_recepcion` |
| **R25** Camión en patio | Más de `patio.horas` (2) entre la atención y la salida, o sin salida | A | `fct_rec_turno` |
| **R26** Menores acumuladas | `menor_acumulada_rd` (200) en `menor_acumulada_dias` (30) por master y almacén. Hoy lo calcula el servicio; pasa al cierre con el mismo cálculo | A | `fct_rec_diferencia` |

**La R18 en «modo prueba»** (visto bueno del 07/11, corregido el 10/11). Mientras `recuento_misma_persona` esté en `true` (el cierre lo lee de `aud.salud`, donde lo deja el servicio, F0), la R18:

- se registra como **observación** (A), con el tipo «MISMA PERSONA · MODO PRUEBA» y la marca `aud.hallazgo.modo_prueba = 1`; no como B;
- **no cuenta para el estado de la semana**: `estado_de_la_semana` la deja fuera (ni crítico ni observación; una semana con solo esto sigue «Limpia»), y tampoco entra en la pérdida, en lo que hay que vigilar ni en las listas del bot;
- **no manda mensaje** (ni bandera alta ni con sonido): solo aparece en la sección de control del cierre diario, aparte y rotulada «modo prueba»;
- **no entra en la línea base**: mientras el parámetro esté en `true`, la R18 no escribe su fila en `aud.linea_base` y nada de lo suyo queda «heredado». Cuando el parámetro pase a `false`, lo de «modo prueba» que siga abierto se cierra con un evento («terminó el modo prueba») y la R18 **arranca limpia**: su línea base es la primera corrida con el parámetro en `false`.

Con el parámetro en `false`, la R18 funciona como el resto de las altas: B, bandera alta en el momento y la semana no cierra mientras siga abierta.

**Las «Baja», como secciones del cierre diario y no como hallazgos:**

- **Provisional descartado:** el SIC cambió entre el conteo previo y la llegada.
- **Entregas por proveedor:** incompletas, con sobrante, con averías y devoluciones, en cantidad y en RD$.
- **Avisos sin respuesta o fallidos:** de `aud.avisos`.

**Cómo se comportan:**

- Las nuevas entran al catálogo `aud.regla` con su área (Recepción, Compras, Auditoría).
- Usan el mismo `registrar` (la huella las hace idempotentes) y nacen con la línea base: **lo que ya existe el día que se estrenan es heredado y no avisa.** Sin eso, el primer día saldrían de golpe todas las investigaciones vencidas y los ajustes sin referencia desde octubre.
- La huella va con `documento_erp` = la REC o el `dif_id` y `articulo_id` = el master: un hallazgo por caso que se resuelve con una acción.
- Los días hábiles salen del calendario del cierre, `ctl.calendario_operativo`. **Ojo:** los feriados de recepción viven en `almacenes.json` y el calendario del cierre solo sabe de fines de semana. El plan incluye cargar los feriados de `almacenes.json` al calendario del cierre (riesgo 7).

**Cuándo salen.** Las altas tienen que salir **en el siguiente ciclo, a más tardar en 10 minutos**, y el ciclo de hoy es cada 30. Por eso hay (decisión 5, resuelta el 07/11) una **vuelta corta cada 10 minutos**, de 07:00 a 19:00:

- Hace `cargar_recepcion` (segundos), lo poco del SIC que estas reglas cruzan (las compras, un segundo; el kardex incremental), las reglas R16–R26 y las partes nuevas de R04, R08 y R12, y los mensajes del bot de auditoría.
- La vuelta de 30 minutos sigue con todo lo demás.
- Las medias y las bajas solo se acumulan para el cierre diario. «Recepción sin entrada en el SIC» es la excepción: es una tarea para Compras.

---

## 4. Los mensajes del bot de auditoría, por rol

**Formato.** Es el mismo que el bot de recepción:

- Dos líneas: qué pasó, con el proveedor o el producto, y el contexto mínimo.
- El botón debajo.
- `disable_notification` para los que no suenan.
- Los textos viven en `cierre_semanal/mensajes_auditoria.py` (funciones puras) y de ahí sale el catálogo.

**Cuando el caso se resuelve, el mensaje se edita a «✓ resuelto · 11:02» sin botones** (decisión 3):

- La PC guarda el ID de cada mensaje que n8n le devuelve, en `aud.mensaje`, y manda la edición por el mismo flujo.
- «Resuelto» es lo que la fuente registra: se ligó la entrada, se decidió la diferencia, se aprobó el ajuste, se registró la referencia, se cerró la investigación, el servicio volvió.

**Los botones:**

- **[Ver la recepción]:** la PC pide el enlace de un solo uso a `POST /api/v1/expediente/enlace` (el servicio está en esta misma PC) y lo pone como botón con URL. Abre el expediente en modo lectura, 24 horas, una vez. Solo funciona dentro de la red de la empresa (riesgo 4).
- **[Abrir en el WMS]:** la dirección del módulo Diferencias, de `ctl.parametro` (`wms.url_diferencias`).

**Admin / auditor**

| Mensaje | Cuándo | Suena |
|---|---|---|
| Falla del sistema · lo que dice `/salud` (o «el servicio no responde») | En el momento; se edita al resolverse (sección 6) | Sí |
| Bandera alta · regla · REC o producto · [Ver la recepción] | En la vuelta corta (R16–R20 y las altas de R04 y R12) | Sí |
| Diferencias por decidir · proveedor · N productos · [Abrir en el WMS] | Cuando el recuento las confirma, **una por recepción** (hoy el servicio manda una por diferencia) | No |
| Investigación · producto · vence dd/mm · [Abrir en el WMS] | Al abrirse, y el día hábil anterior al vencimiento | No |
| Cierre diario, sección de control | A la hora del cierre (18:10): las banderas del día agrupadas por tipo, cada una con su enlace | No |
| Semana | Lunes, en la vuelta de las 08:00: cuadre a la primera, recuentos por cada 100 líneas, diferencias por motivo, tiempos de respuesta (`aud.avisos`) y entradas tardías | No |

**Gerencial**

| Mensaje | Cuándo | Suena |
|---|---|---|
| Aprobar ajuste de RD$ … · producto · cantidad · motivo · lo propuso X · [Abrir en el WMS] | Al proponerse. Recordatorio a la mañana siguiente (primera vuelta corta después de las 08:00). A los 2 días hábiles pasa a ser R22 para el Admin | Sí |
| Cierre diario, sección de recepción | 18:10 (abajo) | No |
| Semana y mes, con tendencia | Lunes y primer día hábil del mes | No |

**La sección de recepción del cierre diario de gerencia:**

- **Cómo cerró el día:** recepciones, entregas incompletas por proveedor con su valor (`falta_rd`), diferencias confirmadas en RD$ y tiempo de camión en patio (mediana y máximo).
- **Decisiones para usted:** ajustes por aprobar, proveedores con entregas incompletas repetidas (`gerencia.incompletas_repetidas`, 3 en 30 días) e investigaciones vencidas.
- **Lo que viene:** camiones esperados mañana (`aud.agenda`) y OC atrasadas por proveedor (`mod.v_oc_pendiente`). La regla de la OC atrasada es la de la decisión 7: atrasada si su edad pasa el P90 de su proveedor, 15 días sin historial, y fuera las de más de 180 días.

**Compras** — solo esto, por este bot:

| Mensaje | Cuándo | Suena |
|---|---|---|
| Entrada pendiente en el SIC · proveedor · recibida el dd/mm · «ponga REC-… en Referencia» · [Ver la recepción] | A los 2 días hábiles; recordatorio cada día hábil (el anterior se borra); a los 5, bandera alta al Admin. Se edita «✓ ligada · EN-12345» cuando el cierre ve la entrada | Sí |

**Los PDF gerenciales** (día, `reporte.py`; semana, `direccion.py`; mes, `mensual.py`):

- Se agrega una página «Recepción», con las mismas tres partes. En la semana y el mes van con la tendencia contra el periodo anterior.
- Los PDF operativos no cambian: van sin montos y la recepción ya la ve el almacén en su bot.

---

## 5. Quién recibe: `destinatarios.json`

**La lista.** Vive en `cierre_semanal/parametros/destinatarios.json`. **No se versiona**: lleva chats de Telegram. En el repositorio va `destinatarios.ejemplo.json` sin datos reales.

```json
{"personas": [
   {"nombre": "Raúl Patrón", "rol": "admin_auditor", "telegram": "<chat>", "correo": "", "activo": true},
   {"nombre": "…", "rol": "gerencial", "telegram": "<chat>", "activo": true},
   {"nombre": "Casandra", "rol": "compras", "telegram": "<chat>", "almacenes": "101,202", "activo": true}],
 "fallas": ["<chat>"]}
```

- `rol` es `admin_auditor`, `gerencial` o `compras`. Compras puede llevar sus almacenes, como en recepción.
- `fallas` es la lista aparte de quienes reciben las caídas del sistema. Es configurable, como pide el prompt.

**El alta.**

- La persona le manda `/start` al bot de auditoría y n8n le contesta con su número de chat. Es un nodo nuevo en el flujo del bot, que ya tiene su disparador de Telegram.
- El Admin la agrega a la lista en esta PC. La PC relee el archivo en cada vuelta.
- Con esto se resuelve la decisión pendiente de los chats por audiencia (`operacion`, `supervision`, `gerencia`). Esas audiencias pasan a salir de esta lista, y el flujo de n8n ya no guarda chats fijos.

---

## 6. La salud del servicio

**El choque (decisión 1).** El prompt pide que n8n consulte `/api/v1/salud` cada 5 minutos. Pero n8n está en un servidor en la web, el servicio está en esta PC y la regla 3 prohíbe túneles y servicios expuestos a internet. Hoy n8n no puede llegar a `/salud`.

**Se resolvió dándole la vuelta (decisión 1, 07/11), que hace lo mismo sin abrir nada.**

- **Esta PC empuja.** Un vigilante (`cierre_semanal/vigilante_salud.py`, en la vuelta corta y además en una tarea de Windows cada 5 minutos) consulta `/api/v1/salud` con la clave y le manda el resultado a n8n: `{ok, alertas[], hora}`.
- **n8n vigila que lleguen.** Un flujo con disparador cada 5 minutos. Si llega una alerta nueva, la manda al Admin y a la lista de fallas. Si deja de recibir el latido por más de `salud.silencio_min` (15) dentro del horario (`salud.horario`, 07:00–19:00, L–V: la PC no queda encendida de noche), manda «el servicio de recepción no responde (o la PC está apagada)».
- **Cuando se resuelve,** edita el mensaje: «✓ resuelto · 11:02 · estuvo caído 23 min». n8n guarda el ID en sus datos estáticos.
- **Si algún día el servicio queda en un servidor que n8n alcanza dentro de la red,** el mismo flujo cambia su disparador por la consulta directa (`HTTP Request` a `/salud` con `X-Turnos-Clave`) y lo demás no cambia. El JSON trae los dos modos.

**El flujo y su prueba.** El flujo va en `cierre_semanal/n8n/salud_recepcion.json`, con `probar_salud.js`, que corre su nodo Code con los casos ok, alerta, alerta resuelta, silencio, silencio fuera de horario y vuelve. Es el mismo patrón que `probar_flujo.js`. En desarrollo, el vigilante con `--sin-n8n` hace lo mismo en local y manda por el bot de auditoría a la lista de fallas, para verlo funcionar.

**El flujo de mensajes del bot de auditoría:** `cierre_semanal/n8n/avisos_auditoria.json`. Es el de recepción adaptado: manda, edita y borra, contesta con el ID, y agrega `/start` y los botones de URL.

**Un bot, un disparador (decisión del 11/11).** El bot de auditoría es el mismo «Cierre Diario DPE», así que no es un flujo aparte: son 11 nodos, sin disparador de Telegram, que se pegan dentro del flujo del cierre. Todo botón de auditoría sale con `callback_data` que empieza por `aud:` ([Revisado] es `aud:revisado:<hallazgo>`); el filtro «Solo lo del cierre», entre el disparador y la rama del paquete, aparta esos toques y deja pasar lo demás tal cual. Los pasos para n8n están en `cierre_semanal/n8n/README.md`.

**El flujo actual del cierre** («Pulso, reporte del día y avisos») sigue para el paquete y los PDF.

**Como quedó en F5 (10/11/2026, con las precisiones del usuario):**

- **El latido sale solo de su tarea**, cada 5 minutos, sin sesión iniciada (S4U, como el vigía del servicio), y no desde la vuelta corta: el juicio cuenta latidos seguidos y necesita un ritmo parejo.
- **El latido también vigila el cierre.** Lleva la hora en que terminó la última vuelta completa y la última corta. Si en su horario la completa tiene más de 45 minutos o la corta más de 20, n8n avisa «el cierre no está corriendo». Si la última completa terminó con error, también.
- **Contra el ruido:** una alerta sale si aparece en 2 latidos seguidos y se da por resuelta con 2 latidos sin ella. Abierta, no se repite.
- **El silencio** de más de 15 minutos en horario (L–V; desde el 11/11, de 09:00 a 17:00 mientras el servicio esté en la laptop, y de 07:00 a 19:00 en el servidor) avisa «el servicio no responde o la PC está apagada». Al volver el latido, se edita el mismo mensaje con cuánto duró.
- **Los dos modos en un parámetro** del flujo (`modo`: `empujado` o `directo`).
- **Nada de lo que viaja lleva claves, tokens, direcciones ni el detalle de un error.**
- **El modo local** (`--sin-n8n`) juzga en la PC con el mismo juicio (`juez_salud.py`, con paridad probada contra el flujo) y manda por el bot de auditoría a la lista de fallas.
- **La vuelta corta** de la decisión 5 se construyó aquí (`ciclo.py --corta`): a los minutos 5, 15, 25… para no arrancar nunca junto con la completa.

---

## 7. La transición

Cada aviso de auditoría que hoy manda el servicio tiene su reemplazo:

| Aviso del servicio (`bot: auditoria`) | Lo cubre |
|---|---|
| `diferencia.decidir` | «Diferencias por decidir», una por REC (Admin) |
| `ajuste.aprobar` | «Aprobar ajuste» (Gerencial) |
| `ajuste.referencia` | R20 Ajuste sin referencia (a 1 día hábil; hoy sale en el momento) |
| `investigacion.asignada`, `investigacion.vence` | «Investigación · vence dd/mm» y R19 |
| `diferencia.menor_acumulada` | R26 |
| `entrada.pendiente` | La tarea de Compras y R04 escalonada |
| `resumen.diario` | El cierre diario (sección de control) |
| `conteo.corregido` | R17 |
| `conduce.sin_firma` | R24 |
| `llegada.confirmo_conto` | R23 |

**Aviso por aviso, no todos de golpe.**

- En `avisos.json` del servicio, `auditoria_cubre` lista los tipos que el bot de auditoría ya cubre. El servicio sigue creando el evento, pero **no lo manda**, aunque `transicion_auditoria` siga en `true`.
- Así se puede encender una regla a la vez y comprobarla. Cuando la lista tenga todos, `transicion_auditoria` pasa a `false`.

**Cómo quedó (F6, 11/11).**

- **Una sola regla, en los dos lados:** el relevo de un aviso sale por el bot de auditoría **solo cuando el servicio deja de mandarlo**. El servicio lo manda mientras `transicion_auditoria` esté en `true` y el aviso no esté cubierto. Del lado del servicio es `eventos.sale_por_el_servicio`; del cierre, `transicion.servicio_manda`.
- **Una sola lista:** la de `turnos/parametros/avisos.json`. El cierre la lee de ahí; no tiene copia. Si no la puede leer, retiene todo lo que tiene relevo (no duplica) y lo dice.
- **Retenido** quiere decir que ni sale ni se cierra: si un aviso vuelve al servicio, su mensaje ya mandado no se edita a «resuelto».
- **El orden:** primero `resumen.diario`, que es el cierre diario de control. `conduce.sin_firma`, `llegada.confirmo_conto` y `diferencia.menor_acumulada` salen como línea de ese cierre (R24, R23, R26), así que llevan `cubre_con: resumen.diario` en `avisos.json`: no cuentan como cubiertos hasta que `resumen.diario` también esté en la lista. Puestos antes, el servicio los sigue mandando y los dos lados lo avisan; no queda un hueco.
- **El cierre de control** no repite lo que el bot de recepción todavía avisa: esas reglas quedan fuera de la lista y el pie lo dice («Fuera de esta lista, todavía por el bot de recepción: R24 (1)»).
- **Lo que no releva a nada** (R16, R18, la entrada distinta, el cierre de recepción a gerencia, la semana, el mes) sale siempre que el bot esté prendido.

**Para encender un aviso:** con el bot de auditoría prendido, se agrega su nombre a `auditoria_cubre`. No hay que reiniciar nada: los dos lados releen el archivo. Desde ese momento el servicio lo registra y no lo manda, y el bot de auditoría manda su relevo.

**La prueba de la transición.** El mismo día simulado se corre con la transición en `true`, en `false` y a medias. La comprobación es que, para cada evento de auditoría del servicio, sale exactamente un mensaje por exactamente un bot, o una línea en el cierre diario. **Ninguno sale por los dos y ninguno se queda sin salir.**

---

## 8. Pruebas

Las mismas reglas de siempre: Recepcion_pruebas con prefijo, una base del cierre de pruebas, un SIC de mentira, n8n de mentira, el reloj controlado y ningún banco en paralelo.

| Banco | Qué prueba |
|---|---|
| `banco_cargar_recepcion.py` | Las vistas a `mod.fct_rec_*`: incremental, idempotente (dos cargas no duplican), cada fila con su lote, lo abierto de cualquier fecha y la R00 de recepción |
| Un banco por regla: `banco_r16.py` … `banco_r26.py`, y los tipos nuevos de R04, R08 y R12 en sus bancos | Datos sintéticos de las vistas y del SIC: cada regla se enciende cuando debe y no cuando no, incluido el borde del plazo y la línea base el día uno |
| `banco_r18.py`, el modo prueba | **Con `recuento_misma_persona` en `true`:** la misma persona cuenta y recuenta → observación «MISMA PERSONA · MODO PRUEBA» con `modo_prueba = 1`, sin mensaje y sin sonido; la semana sigue cerrada («Limpia»); no hay fila de R18 en `aud.linea_base`; aparece en la sección de control del cierre diario, aparte, rotulada «modo prueba». **Al pasar a `false`:** lo de «modo prueba» se cierra con su evento, la primera corrida es la línea base de la R18, y un caso nuevo sale **B**, con bandera alta y la semana «No cerrada» |
| `banco_bot_auditoria.py` | Por rol: texto, si suena, botón y edición «✓ resuelto»; una diferencia por REC; el recordatorio de Compras que borra al anterior; el enlace del expediente; los destinatarios (Compras por almacén, inactivos fuera) |
| `banco_semana_auditoria.py` | **Una semana simulada:** varias recepciones con cada tipo de bandera. Escribe la tabla de cuántos mensajes recibe cada rol y cuántos suenan (`planificacion/etapa-06/semana-simulada.md`) |
| `node cierre_semanal/n8n/probar_salud.js` y `probar_avisos.js` | Los dos flujos de n8n con sus paquetes reales |
| `banco_transicion.py` | El mismo día con `transicion_auditoria` en `true`, en `false` y a medias: sin duplicados y sin huecos |
| Lo de recepción (020) | En los bancos de `turnos`: las columnas nuevas de las vistas, `aud.agenda` y la factura repetida que queda anotada |
| Lo generado | `planificacion/etapa-06/catalogo-auditoria.md`, desde `mensajes_auditoria.py`, con el texto real de cada mensaje por rol; un cierre diario y un PDF gerencial de ejemplo con la página de recepción |
| La regresión | Todos los bancos del cierre (`cierre_semanal/banco_*.py`) y de recepción (`turnos/regresion.sh`) en verde |

---

## 9. Las decisiones (resueltas en el visto bueno del 07/11/2026)

| # | Decisión | Estado | Con qué se resolvió |
|---|---|---|---|
| 1 | La salud del servicio | **Resuelta** | **El latido empujado desde esta PC** (sección 6): el vigilante consulta `/api/v1/salud` cada 5 minutos y empuja el resultado a n8n; n8n avisa si llega una alerta o si el latido se corta dentro del horario. El JSON del flujo trae también el modo de consulta directa, para cuando n8n alcance el servicio dentro de la red. |
| 2 | Las gravedades | **Resuelta** | **Alta = crítico (B)**: sale en el momento y la semana no cierra mientras siga abierta. **Media = observación (A)**: va en el cierre diario. **Baja = sección del cierre sin hallazgo**: no toca el estado de la semana. |
| 3 | Qué se cierra solo | **Resuelta** | Solo lo que la fuente resuelve **con un registro explícito** (entrada ligada, diferencia decidida, ajuste aprobado o con referencia, investigación cerrada): el cierre lo cierra con la evidencia en su evento y edita el mensaje «✓ resuelto». Lo que es un **hecho** (R16, R17, R18, R23, R24) no se cierra solo: queda «Justificada» cuando alguien toca **[Revisado]**, con quién y cuándo. Lo demás sigue la regla de Victor: lo que desaparece queda «Desaparecida». |
| 4 | El botón [Revisado] | **Resuelta** | **Entra en esta etapa** (F3): un buzón en el flujo de n8n guarda el toque y la PC lo recoge en cada vuelta. La PC pregunta; n8n no entra. |
| 5 | Cada cuánto salen las altas | **Resuelta** | **Una vuelta corta cada 10 minutos**, de 07:00 a 19:00, con la carga de recepción, lo poco del SIC que cruzan las altas, R16–R26 y los mensajes. La vuelta completa sigue cada 30 minutos. |
| 6 | Los cambios del lado de recepción | **Resuelta** | **Aprobados** (F0): la 020 con las columnas del 07/11 en `aud.recepciones` y `aud.entregas`, la tabla `turnos.agenda` con la vista `aud.agenda`, el intento de factura repetida en `bit.movimiento` y `auditoria_cubre` en `avisos.json`. Los escribe el servicio; el cierre solo lee. |
| 7 | La OC atrasada | **Resuelta, con su propia regla** | Una OC con pendiente está **atrasada cuando su edad pasa el P90 de su proveedor**: el P90 de los días entre la fecha de la OC y su primera entrada en el SIC, con el mismo cálculo que `citas.parametros_desde` (`plazo.P90`) y paridad medida contra él. **Sin historial** (sin la muestra mínima de `citas`): **15 días**. **Las de más de 180 días quedan fuera**: no cuentan como atrasadas ni salen en la lista (`oc.dias_sin_historial` = 15 y `oc.dias_fuera` = 180 en `ctl.parametro`). **Precisada el 10/11:** atrasada solo la que no tuvo ninguna entrada en el SIC; la de entrega parcial va en un renglón, «N OC con saldo pendiente», sin lista; fuera también las de importación (Optimar o el 102, que tampoco entran en el P90) y las del 204. |
| 8 | `destinatarios.json` | **Resuelta** | **Fuera de git**, en `cierre_semanal/parametros/`, con `destinatarios.ejemplo.json` versionado sin datos reales. Queda pendiente del usuario: los chats de gerencia y de Compras (Casandra), con `/start` al bot, para la prueba real. |

**Las precisiones del visto bueno**, que no estaban entre las ocho:

- **La marcha blanca** (riesgo 1): la primera semana del bot de auditoría los mensajes van solo al Admin; Gerencial y Compras empiezan cuando se levante (`auditoria.marcha_blanca = 1` en `ctl.parametro`, y se pasa a 0 a mano).
- **Los feriados de 2027 en la R00** (riesgo 7): la R00 del cierre **avisa** cuando la lista de feriados no cubre los próximos 60 días, la de `almacenes.json` y la del calendario del cierre. Es como el aviso que ya da el servicio al arrancar («La lista de feriados termina el 31/12/2026…»). Avisa y no bloquea: sin los feriados, los plazos en días hábiles cuentan los feriados como laborables.
- **La R18 con `recuento_misma_persona` en `true`** (riesgo 9; corregido el 10/11): **va en «modo prueba»**: observación marcada «modo prueba», fuera del estado de la semana, sin mensaje ni sonido, solo en la sección de control del cierre diario y fuera de la línea base. Con el parámetro en `false` es B y bandera alta, y arranca limpia (sección 3).

---

## 10. Riesgos

1. **Avisos de más el día del estreno.** La línea base lo contiene: lo existente es heredado y no avisa. Además, **la primera semana va en marcha blanca** (visto bueno del 07/11): los mensajes solo al Admin, sin Gerencial ni Compras (`auditoria.marcha_blanca = 1`).
2. **Los mismos casos contados dos veces.** Las RECs del servicio aparecen en R04 (como tareas del WMS) y en las reglas nuevas. Por eso se amplía R04 para esas RECs en vez de agregar una regla aparte, y el banco de R04 lo comprueba (un caso, un hallazgo).
3. **La edición de mensajes depende de que n8n devuelva el ID.** Si n8n no contesta, el mensaje queda sin editar y la vuelta siguiente lo reintenta. Nunca se manda dos veces: `aud.mensaje` es una fila por caso, destinatario y motivo.
4. **Los enlaces al expediente** apuntan a la IP de esta PC, que ya cambió tres veces esta semana. Fuera de la red de la empresa no abren. Mitigación: el enlace se pide al servicio en el momento, con su `TURNOS_BASE_URL` de ese día. Sigue sirviendo solo dentro de la red.
5. **La PC apagada de noche:** no hay avisos 24/7 (Victor pidió críticos 24/7 en septiembre). El latido lo dice dentro del horario; fuera de él, nada sale hasta la mañana.
6. **`aud_lector` sin modo mixto:** mientras tanto se entra con Windows. El cambio a `aud_lector` es solo la cadena del `.env`.
7. **Dos calendarios:** los feriados de `almacenes.json` (recepción) y `ctl.calendario_operativo` (cierre). Se cargan los de recepción al del cierre, para que «2 días hábiles» sea lo mismo en los dos lados. Hoy la lista llega al 31/12/2026: **la R00 avisa cuando no cubre los próximos 60 días** (visto bueno del 07/11). Cargar los de 2027 queda del lado del usuario.
8. **Fuentes de distinta edad** (la lección del día dos: 94 críticos que eran 7): una REC recibida a las 10:00 y el SIC leído a las 09:30 daría «sin entrada» falso. Cada regla que cruza recepción con el SIC lleva su guarda: no juzga lo posterior a la última lectura del SIC.
9. **Hoy `recuento_misma_persona` está en `true`** en `conteos.json` (para el recorrido de prueba). Las pruebas del recorrido darían casos de R18: por eso, mientras esté en `true`, la R18 va en «modo prueba» (sección 3): observación aparte, sin mensaje, fuera de la semana y de la línea base. Cuando pase a `false` (en producción), la R18 arranca limpia y es B.

---

## 11. El orden de trabajo (con visto bueno del 07/11)

| Fase | Qué | Estado |
|---|---|---|
| F0 | Recepción: la 020 y su banco; `auditoria_cubre` en el servicio; `recuento_misma_persona` en `turnos.meta` | **Hecho** (10/11) |
| F1 | `cargar_recepcion.py`, la R00 de recepción (con el aviso de los feriados) y la carga de las OC: las pendientes y el historial para el P90 | **Hecho** (10/11) |
| F2 | Las reglas R16–R26 y los tipos nuevos de R04, R08 y R12, con sus bancos y la línea base; la OC atrasada con paridad contra `citas.py` | **Hecho** (10/11) |
| F3 | `mensajes_auditoria.py`, `destinatarios.json`, `aud.mensaje`, los envíos y ediciones por rol, la marcha blanca, el botón [Revisado] con su buzón y el flujo `avisos_auditoria.json` con su prueba | Hecho en la PC, apagado (10/11) |
| F4 | El cierre diario (sección de control y de recepción), la semana y el mes, y la página de recepción de los tres PDF gerenciales | Hecho en la PC, apagado (10/11) |
| F5 | La salud: el vigilante, `salud_recepcion.json` y `probar_salud.js`; el latido también vigila el cierre (la vuelta completa y la corta), y la vuelta corta de la decisión 5 | Hecho en la PC, sin programar (10/11) |
| F6 | La transición aviso por aviso, la semana simulada, el catálogo, la regresión de los dos lados y la nota en `resultados-pruebas.md` | **Hecho en la PC** (11/11) |

Cada fase termina con sus bancos en verde y un commit. El push y la publicación de los flujos en n8n van solo cuando lo digas.
