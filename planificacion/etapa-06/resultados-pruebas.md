# Etapa 6 · Resultados de las pruebas

## Al retomar el cierre: tres fallas y la recepción en pausa (13/11/2026)

La regresión obligatoria, al volver al cierre, dio 39 de 42 bancos en verde. Las tres fallas y lo que se hizo:

- **`banco_dinero`, de los datos:** pedía al menos un «descuadre de un envío» (R13) abierto en la base real, y el último se cerró solo ese día a las 12:30. Los 21 que ha habido salieron como observación. Ahora mira todos, abiertos o cerrados.
- **`banco_entrega` y `banco_cierre_diario`, de verdad:** ese día todas las tablas del gerencial del día venían llenas y las dos líneas del pie se fueron a una segunda hoja; a las 18:10 habría salido así a gerencia.
  - `reporte.portada_que_cabe()` imprime de prueba y cuenta las hojas. Si pasa de una, baja los renglones de las tablas: 6, 5, 4, 3; después las demás a 2 y, al final, la pérdida a 2 (`NIVELES`). El «… y N más» de cada tabla dice lo que quedó fuera. Lo usan `entrega.py`, `atrasados.py` y `reporte.py`.
  - La tabla de la pérdida es ahora una tabla como las demás: a lo más el tope entre faltantes y ajustes sin justificar, lo que más pesa primero. Antes iban hasta 6 de cada uno, 12 renglones.
  - La pérdida y los ajustes manuales también dicen «… y N más» cuando no entran (antes solo lo decían lo nuevo a vigilar y lo resuelto).
  - El día real del 13/11 entra con 5 renglones. `banco_entrega` arma además un día lleno de mentira (17 de pérdida, 12 a vigilar, 15 resueltos, 10 ajustes): sin ajuste ocupa 2 hojas; con `portada_que_cabe()`, una, con 2 renglones por tabla.

**La recepción del servicio en pausa en el cierre (camino C, decisión del usuario).** TI mudó el servicio de recepción a SERVIDOR-DPE; la base `Recepcion` de esta PC deja de ser la que se usa y el cierre auditaría datos viejos. Mientras el cierre siga en la laptop:

- `recepcion.reglas_activas = 0` (antes 1; aprobado por «pausa: recepcion se muda a SERVIDOR-DPE (camino C)»). Ya apagaba R16 a R26 y lo que R04, R08 y R12 juzgan de las RECs del servicio.
- Ahora además la carga del día y la vuelta corta no leen la base `Recepcion` (`cargar.cargar_recepcion_servicio`), y la R00 no le pide `/api/v1/salud` ni juzga esa carga: una línea dice «en pausa» (`salud.pausada`). Los feriados se siguen mirando.
- No movió ninguna cifra: no había ningún hallazgo del servicio (todo allí es prueba).
- Las R04, R08 y R12 del ERP contra el WMS siguen igual.
- **Para volver:** cuando el cierre lea la recepción del servidor (`RECEPCION_SERVER`, `aud_lector`, `RECEPCION_SALUD_URL`, `RECEPCION_API_CLAVE`) o se mude con ella, se pone otra vez en 1; la primera carga relee su ventana de 45 días.

**Regresión:** la completa dio 41 de 42 en verde (1,288 comprobaciones); la falla fue `banco_vigilante_salud`, que esperaba que la vuelta corta leyera la base de recepción. Ahora prueba la corta prendida (simulada) y en pausa, y pasa solo. `banco_cargar_recepcion` prueba la R00 y la carga en pausa.

---

## El paquete de recepción para TI (11/11/2026)

TI pidió el ZIP del proyecto. Va **solo recepción**; el cierre semanal va después, cuando termine (decisión del usuario).

- **Qué es:** `entregas/Recepcion-2026-11-11.zip` (0.87 MB, 171 archivos; `entregas/` no se versiona). Sale de la etiqueta `recepcion-2026-11-11` con `git archive`: `turnos/` entero (165 archivos), el plan de la migración, la ficha y el inventario del servidor de la etapa 1c, más un `LEEME-TI.txt`.
- **Qué no lleva:** ninguna clave (`turnos/.env`), las bases, el entorno de Python, los datos de la laptop, los QR, el cierre semanal ni el WMS (Google Apps Script: no corre en el servidor).
- **Dos huecos que aparecieron al armarlo, ya corregidos:**
  - El plan de la migración le pide a TI, como primer paso, correr `planificacion\etapa-01c\inventario_servidor.ps1`, y la primera versión del ZIP no lo traía.
  - `turnos/.env.ejemplo` no nombraba las variables del SIC: en la laptop viven en el `.env` de la raíz, que es del cierre y no viaja. Ahora las nombra, y una línea que `turnos/.env` deja vacía no tapa la del `.env` de la raíz (`sic_lectura.valores_env`).
- **Queda dicho en el LEEME:** `turnos/regresion.sh` corre además las pruebas Node del WMS, que no van en el paquete; ahí esa línea sale en rojo. Los 34 bancos sí corren.
- **Probado como lo va a usar TI,** descomprimido en una carpeta limpia y sin nada de esta PC en el entorno:
  - compilan los 93 programas;
  - no aparece ninguno de los 20 valores reales de los `.env`, ni chats ni correos de usuarios, y nada del cierre ni del WMS;
  - sin `.env`, `correr.py` termina con 78 y dice que falta el archivo;
  - después de copiar el ejemplo y correr `preparar.py`, termina con 78 y pide exactamente lo que el LEEME dice que se completa a mano: el bot (`TURNOS_BOT_TOKEN`, `TURNOS_BOT_USERNAME`) y el SIC (`SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`);
  - `banco_turnos` (77) y `banco_miniapp` (47) pasan desde la copia.
- **Regresión del servicio** antes de etiquetar: 34 bancos, 1,989 comprobaciones, las 79 pruebas Node y `banco_render`, en verde. `banco_configuracion` pasó de 38 a 41.

---

## F6 · La transición aviso por aviso, la semana simulada, el catálogo y la regresión (11/11/2026): hecho en la PC

**Lo que faltaba y nadie había pedido con ese nombre.** El servicio ya respetaba `auditoria_cubre` desde F0, pero el bot de auditoría no miraba esa lista. Con los dos prendidos, el mismo hecho habría salido por los dos bots. F6 lo cierra.

### 1. La transición aviso por aviso

- **Una sola regla, en los dos lados:** el relevo de un aviso sale por el bot de auditoría **solo cuando el servicio deja de mandarlo**.
  - El servicio lo manda mientras `transicion_auditoria` esté en `true` y el aviso no esté cubierto (`turnos/eventos.sale_por_el_servicio`, ahora una función pura que `emitir` usa).
  - El cierre aplica lo mismo al revés (`cierre_semanal/transicion.py`).
- **Una sola lista:** `auditoria_cubre` de `turnos/parametros/avisos.json`. El cierre la lee de ahí, sin copia. Si no la puede leer, retiene todo lo que tiene relevo y lo dice.
- **Retenido** = ni sale ni se cierra. Si un aviso vuelve al servicio, su mensaje ya mandado no se edita a «resuelto».
- **El orden importa en un solo caso, y no deja hueco.** `conduce.sin_firma`, `llegada.confirmo_conto` y `diferencia.menor_acumulada` no tienen mensaje propio en el bot de auditoría: salen como línea del cierre de control (R24, R23, R26), que es el relevo de `resumen.diario`. Llevan `cubre_con: resumen.diario` en `avisos.json`: si alguien los pone en la lista antes que `resumen.diario`, el servicio los sigue mandando y los dos lados lo avisan (el servicio al arrancar y en la cola del WMS; el bot, en cada vuelta).
- **El cierre de control no repite** lo que el bot de recepción todavía avisa: esas reglas quedan fuera de la lista y de las cuentas, y el pie lo dice («Fuera de esta lista, todavía por el bot de recepción: R24 (1)»).
- **Lo que no releva a ningún aviso del servicio** (R16, R18, la entrada distinta de lo recibido, el cierre de recepción a gerencia, la semana y el mes) sale siempre que el bot esté prendido.

**Qué releva a cada aviso** (`transicion.AVISOS`):

| Aviso del servicio | Su relevo en el bot de auditoría |
|---|---|
| `diferencia.decidir` | «Diferencias por decidir», una por recepción (Admin) |
| `ajuste.aprobar` | «Aprobar ajuste» y su recordatorio (Gerencia) |
| `ajuste.referencia` | R20, ajuste sin referencia (bandera al Admin) |
| `investigacion.asignada` | «Investigación» (Admin) |
| `investigacion.vence` | «Investigación: vence mañana» y R19 (Admin) |
| `entrada.pendiente` | La tarea diaria de Compras y R04, entrada pendiente y vencida |
| `conteo.corregido` | R17 (bandera al Admin) |
| `resumen.diario` | El cierre diario de control (Admin) |
| `conduce.sin_firma` | R24, línea del cierre de control |
| `llegada.confirmo_conto` | R23, línea del cierre de control |
| `diferencia.menor_acumulada` | R26, línea del cierre de control |

**La prueba: el mismo día, con la transición en true, en false y a medias.**

| Configuración | Por el bot de recepción | Por el de auditoría | Por los dos | Sin salir |
|---|---|---|---|---|
| Transición en true, nada cubierto (como está hoy) | 11 | 0 | 0 | 0 |
| A medias: cinco cubiertos | 6 | 5 | 0 | 0 |
| A medias y en mal orden (dos líneas del cierre sin `resumen.diario`) | 9 | 2 | 0 | 0 |
| Los once en la lista, todavía en true | 0 | 11 | 0 | 0 |
| Transición en false | 0 | 11 | 0 | 0 |

- **`cierre_semanal/banco_transicion.py` (nuevo, 36):**
  - los once avisos de auditoría de `avisos.json` tienen su relevo y no sobra ninguno (si alguien agrega un aviso de auditoría sin relevo, el banco falla);
  - la misma regla en los dos lados, contra el código del servicio (`turnos/eventos.py`), con las 2,048 listas posibles en true y en false: 45,056 comparaciones;
  - el día simulado con el bot de verdad (`bot_auditoria.correr`) y un n8n de mentira, con un hecho por cada aviso: la tabla de arriba;
  - en el cierre de control va la línea de una regla solo si su aviso ya no lo manda el servicio;
  - lo retenido no se cierra, no se repite al volver a cubrirlo, y lo que de verdad se cierra sí se edita.
- **`turnos/banco_transicion.py` (nuevo, 24):** los once avisos emitidos de verdad por el `Avisador` con las mismas cinco configuraciones: sale un mensaje exactamente cuando la regla lo dice, al ADMIN y con «(auditoría)», y el evento queda registrado en los dos casos.
- **Una falla que encontré en mi propia prueba, no en el código:** exigía que una bandera crítica saliera además como línea del cierre de control, y esa línea solo existe cuando el cierre de control ya salió. El relevo de esos avisos es su mensaje; la prueba ahora mira las dos cosas por separado.
- `banco_bot_auditoria` y `banco_cierre_diario` prueban el bot por rol con la transición terminada. Sin eso el bot retendría casi todo, porque hoy el servicio manda los once.

**Para encender un aviso** (cuando el bot esté prendido): se agrega su nombre a `auditoria_cubre` en `avisos.json`. Primero `resumen.diario`. No hay que reiniciar nada. Cada vuelta del bot dice cuántos manda todavía el servicio.

### 2. La semana simulada

`cierre_semanal/banco_semana_auditoria.py` (nuevo, 21): de lunes a viernes pasan 22 cosas (cada tipo de bandera, diferencias, una investigación, un ajuste con gerencia, una entrada que Compras tarda tres días en registrar), con el bot de verdad en 30 vueltas y la del lunes siguiente. Escribe `planificacion/etapa-06/semana-simulada.md`.

| Rol | Lunes | Martes | Miércoles | Jueves | Viernes | La semana | Suenan |
|---|---|---|---|---|---|---|---|
| Admin / auditor | 4 (1) | 3 (1) | 2 (1) | 5 (2) | 2 (1) | **16** | **6** |
| Gerencia | 2 (0) | 2 (1) | 2 (1) | 1 (0) | 1 (0) | **8** | **2** |
| Compras (101 y 202) | — | — | 1 (1) | 1 (1) | 1 (1) | **3** | **3** |
| Compras (203) | — | — | — | — | — | **0** | **0** |

Cada celda: los mensajes del día y, entre paréntesis, cuántos suenan.

- **27 mensajes en la semana; suenan 11.** En el peor día, a una misma persona le suenan 2.
- Al Admin le suenan solo las 6 banderas críticas. Lo demás le llega callado: las diferencias, la investigación, los cinco cierres de control y la semana anterior.
- A Gerencia le suenan 2: aprobar el ajuste y su recordatorio a la mañana siguiente.
- A Compras del 202 le suena la entrada pendiente una vez por día; el mensaje de ayer se borra. A Compras del 203 no le llega nada.
- **Nada se repite** a la misma persona (fuera del recordatorio diario de Compras) y **los 8 casos que se cerraron quedaron editados** con cómo se cerraron.
- **Las observaciones (R21, R23, R24, R25, R26) no salen como mensaje:** van como línea del cierre de control de su día.

### 3. El catálogo de auditoría

`planificacion/etapa-06/catalogo-auditoria.md`: el texto real de cada mensaje, por rol, tal como salió en la semana simulada. 13 mensajes (7 del Admin, 5 de Gerencia y 1 de Compras), las 4 formas en que queda un mensaje cuando el caso se cierra, la marcha blanca y el cierre de control con la transición a medias.

- Lo escribe el mismo banco, con los textos que armó `mensajes_auditoria.py`: si un texto cambia, el catálogo cambia.
- **Sale solo del banco.** La primera versión tomó «37 OC atrasadas de 15 proveedores» de la base de verdad: un dato real en un documento versionado, y distinto cada día. Ahora el banco vacía la agenda y las OC dentro de su transacción y renumera los códigos de hallazgo. Dos corridas seguidas dan los mismos dos archivos, byte por byte.
- Ya estaban, de F4: el cierre diario de ejemplo (`cierre-diario-ejemplo.md`) y la página de recepción del PDF (`ejemplo-pagina-recepcion.png`).

### 4. La regresión de los dos lados

Corrida completa el 11/11 de 10:43 a 10:54, con todo lo de este día (las decisiones, los cuatro ajustes y F6):

| Lado | Bancos | Comprobaciones | Resultado |
|---|---|---|---|
| Cierre, la obligatoria (`sh cierre_semanal/regresion.sh`) | 42 | 1,278 | Todo en verde |
| Servicio (`sh turnos/regresion.sh`) | 34, más las 79 pruebas Node del WMS y `banco_render` | 1,986 | Todo en verde |
| Cierre, «en vivo» (informativa, `regresion.sh --en-vivo`) | 2 (`banco_devoluciones` y `banco_foto`) | 40 | En verde contra el ERP de las 10:53 |

- Bancos nuevos de hoy: en el cierre, `banco_configuracion`, `banco_transicion` y `banco_semana_auditoria`; en el servicio, `banco_configuracion` y `banco_transicion`.
- `banco_foto` falló tres veces a las 9 de la mañana y a las 10:53 pasó, sin tocarlo: es lo que se esperaba de una prueba contra el ERP del momento, y por eso ya no frena una etiqueta.
- La etiqueta de esta fase es `etapa6-F6`.

### Queda abierto (nada de esto es código)

- **Encender.** El bot de auditoría sigue apagado (`auditoria.bot_activo = 0`). Para prenderlo: pegar sus nodos en el flujo del cierre en n8n, poner los chats en `destinatarios.json` y arrancar con marcha blanca. Después, un aviso a la vez, empezando por `resumen.diario`.
- **El flujo del cierre exportado**, para armar un solo archivo de n8n con las dos cosas.
- **El flujo de salud** sin importar y **`programar_tareas.ps1`** sin correr: el latido, la vuelta corta y el respaldo diario de `AuditoriaCierre` no están programados.
- **La página de recepción de los PDF** sigue apagada (`recepcion.pagina_pdf = 0`) hasta que la revises.
- **GitHub:** sin push; falta el nombre y el correo de los commits, y decidir sobre el correo de contacto de `empresa.json`.

---

## Decisiones del 11/11 y cuatro ajustes antes de F6

Se anotan en el orden en que se cerraron. Cada punto: sus bancos en verde, un commit y esta nota.

### Decisión 2 · El horario del silencio: L–V, 09:00 a 17:00 mientras el servicio esté en la laptop

- **Un parámetro del flujo:** `horario` en el nodo «Parámetros» (`n8n/salud_parametros.js`) y el mismo valor en `juez_salud.POR_OMISION` (el modo local). `salud_recepcion.json` se volvió a armar.
- **En el servidor vuelve a 07:00–19:00.** Anotado en `planificacion/etapa-07/migracion-servidor.md` (§7 y el paso 7 del día del cambio), con los dos lugares donde se cambia.
- Los topes del cierre (la vuelta completa de 07:30 a 18:10 y la corta de 07:05 a 18:55) no cambian: ya no se juzgan hasta que la PC lleve mandando latidos, sin cortes, el tiempo de su tope.
- **Probado** en `n8n/casos_salud.json` (de 24 a 26 casos, los mismos para el flujo y para `juez_salud.py`): el silencio del viernes a las 16:50 hasta el lunes solo avisa cuando empieza el horario del próximo día hábil; la laptop que llega a las 08:40 y se va a las 17:40 no le manda a nadie un «sin señal»; con el horario del servidor (07:00–19:00) puesto como parámetro, el silencio de las 07:00 sí avisa.

### Ajuste 5 · Las pruebas contra el ERP en vivo salen de la regresión obligatoria

- **`sh cierre_semanal/regresion.sh`** es la obligatoria: la que tiene que estar en verde para etiquetar una fase. Ya no corre `banco_foto` ni `banco_devoluciones`, y al final dice cuáles dejó aparte.
- **`sh cierre_semanal/regresion.sh --en-vivo`** (o `regresion_en_vivo.sh`) corre solo esos dos. Es informativa: dice lo que vio contra el ERP de esa hora, deja su registro en `logs/regresion_en_vivo.log` y termina en 0. Lo que diga se anota aquí; no frena una etiqueta.
- **Por qué esos dos y no otros.** Se revisaron los 41 bancos: son los únicos cuyo resultado depende de lo que el ERP esté haciendo mientras corren. `banco_foto` compara 30 saldos y los tránsitos de ruta, que el despacho edita en sitio por la mañana. `banco_devoluciones` depende de que la carga del día haya repasado la semana de una devolución que entró tarde. `banco_oc` usa un SIC de mentira.
- **La etiqueta `etapa6-F5`** quedó puesta en `80a399b` (F5 más los dos arreglos del 11/11 por la mañana).

### Ajuste 6 · La carga del cierre tiene su propio tope de tiempo

- **`ciclo.carga_tope_min`** (`sql/10_tope_de_la_carga.sql`, aplicado: 20 minutos; la carga de hoy tarda minuto y medio). La de la vuelta corta tiene 5 minutos, fijos.
- **Se mide con la hora de verdad**, mirada cada 5 segundos. El tope de antes era el del proceso, que no cuenta las horas de sueño: el 10/11 la carga «terminó por tiempo» 37,945 segundos después de empezar.
- **Si se pasa:** la carga se detiene y la vuelta **termina con error** (código 124). No juzga ni manda nada. Lo dice en `logs/ciclo.log` («La carga pasó su tope de tiempo y se detuvo: la vuelta que empezó a las 09:30 termina aquí, con error…») y queda anotada en `logs/vueltas.json` como la última vuelta, con su código: el latido lo lleva y el flujo de salud avisa «el cierre terminó con error».
- **Probado** en `banco_vigilante_salud` (de 96 a 105):
  - la vuelta completa y la corta cuya carga devuelve 124 terminan con `Atascada`, sin correr la R00, las reglas ni el mensaje;
  - lo que dice y lo que anota (código 124 en `completa`, sin tocar `abandonada`);
  - el tope sale del parámetro (1,200 segundos) y no acepta menos de 2 minutos;
  - con un proceso de verdad: uno que termina a tiempo sale con su código; uno que duerme 60 segundos con tope de 2 se detiene a los 2; y con un reloj que salta diez horas (la PC dormida) se detiene en la primera mirada.

### Regresión del cierre (11/11, 09:46): la obligatoria, en verde

39 bancos, 1,154 comprobaciones, ninguna en rojo. Aparte, sin contar: `banco_devoluciones` y `banco_foto`.

### Ajuste 4 · Ninguna configuración que falte pasa en silencio

**Lo que pasaba.** El 10/11 el cierre pasó a su propio entorno sin python-dotenv: `base.py` se tragaba el `ImportError`, nadie leía el `.env` y el cierre corría sin claves y sin decirlo. Del lado del servicio, sin `turnos/.env` todo tomaba su valor por omisión, y sin la clave de la API, el secreto o el token del bot arrancaba con un «AVISO» que nadie lee cuando corre sin ventana.

**Lo que pasa ahora.** Lo que falta detiene el programa **al arrancar**: dice qué falta y para qué sirve (nunca el valor de nada) y termina con el **código 78**.

| Dónde | Qué exige | Si falta |
|---|---|---|
| Cualquier programa del cierre (`base.py`, por `configuracion.py`) | python-dotenv en el entorno y el `.env` de la raíz | No arranca: 78, con la orden para instalarla o de dónde copiar el archivo |
| `src/sic.py` | python-dotenv | Igual |
| La vuelta (`ciclo.py`) | El ERP (`SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`), `RECEPCION_API_CLAVE`, el flujo del cierre (`N8N_CIERRE_WEBHOOK`, `N8N_CIERRE_TOKEN`) y, con el bot de auditoría prendido, el suyo | No arranca. Lo dice en `logs/ciclo_<día>.log` y queda en `logs/vueltas.json` como la última vuelta, con código 78: el latido lo lleva y el flujo de salud avisa «el cierre terminó con error» |
| La carga (`cargar.py`) | El ERP | 78, antes de tocar la base |
| El mensaje, los PDF y el aviso (`pulso.py`, `entrega.py`, `notificar.py`) | El flujo del cierre (no con `--mostrar`) | 78. Antes anotaban «no enviado» y terminaban bien |
| El bot de auditoría (`bot_auditoria.py`) | Prendido: su flujo y la clave de recepción | 78 |
| El latido (`vigilante_salud.py`) | La clave de recepción y el flujo de salud (en modo local, el del bot) | 78, y lo deja en `logs/latido_<día>.log`. Antes, sin la clave, el servicio «parecía apagado» |
| El servicio (`correr.py`, por `config.exigir`) | `turnos/.env`; `TURNOS_API_CLAVE`, `TURNOS_SECRETO`, `TURNOS_BASE_URL`; el bot (`TURNOS_BOT_TOKEN`, `TURNOS_BOT_USERNAME`) salvo `TURNOS_TELEGRAM_MODO=apagado`; lo de n8n con `TURNOS_SALIDA=n8n`; el SIC; y `almacenes.json`, `duraciones.json` y `llegadas.json` | No arranca: 78, antes del candado y de abrir la base. El vigía lo anota en `vigia.log` como «falta configuracion» con el registro donde está el detalle |
| El puente (`puente.py`) | `turnos/.env` y `TURNOS_PUENTE_DIR` | 78 |
| El respaldo (`respaldo.py`, `copia_respaldo.py`) | `turnos/.env` | 78 |

**La R00 lo avisa.** Fila nueva `CONFIGURACION` en `salud.py` (va a `ctl.salud` y al renglón «OJO» del mensaje): las variables obligatorias del cierre; con el bot de auditoría prendido, su flujo y los errores de `destinatarios.json`; y si el latido de hoy dijo que no sale por configuración. Si el servicio de recepción no arranca, la R00 ya decía «el servicio no responde» y el latido, «sin señal».

**Los otros `try/except` que tragaban un import o una configuración** (barrido de los dos lados):

| Dónde | Qué hacía | Cómo quedó |
|---|---|---|
| `cierre_semanal/base.py`, `src/sic.py` | `except ImportError: pass` con python-dotenv | Termina con 78. Eran los únicos dos imports tragados |
| `turnos/config.py` (`leer_env`) | Sin `turnos/.env` devolvía vacío | El servicio, el puente y el respaldo no arrancan |
| `turnos/correr.py` | «AVISO» si faltaba la clave de la API, el secreto o el token del bot | No arranca |
| `turnos/sic_lectura.py` (`desde_env`) | Sin `SQL_SERVER` devolvía `None` y el servicio seguía «sin SIC»: el conteo sin la existencia del sistema, las entradas sin ligar, las citas sin regenerar | `correr.py` lo exige |
| `turnos/parametros.py` (`_Archivo.leer`) | Un parámetro obligatorio que no existía o no se entendía era un «AVISO» | Al arrancar, no arranca. Si se daña con el servicio corriendo sigue con lo último bueno y lo dice en la cola del WMS, como antes |
| `turnos/eventos.py` (`_config`, `_calendario`) | `except Exception` → valores por omisión, sin decir nada | Lo dice en el registro, una vez por error |
| `cierre_semanal/atrasados.py` (`feriados`) | `except (OSError, ValueError)` → sin feriados | Lo dice |
| `cierre_semanal/respaldo_cierre.py` | Sin carpeta de copia, no copiaba y no decía nada | Dice que el respaldo queda solo en esta PC |
| `entrega.py`, `pulso.py`, `notificar.py`, `vigilante_salud.py`, `bot_auditoria.py` | Sin su flujo de n8n: «no enviado» y código 0 o 1, sin detenerse | Terminan con 78 al arrancar |

**Lo que queda a propósito, para que lo sepas:**

- **`ctl.parametro` con valor de respaldo.** `reglas.parametro(cur, clave, por_omision)` y `ciclo._parametro` usan el valor escrito en el código si el parámetro no está en la tabla (o, en `ciclo`, si la base no responde). Es el diseño de los parámetros; no lo cambié. Si quieres, la R00 puede revisar que cada parámetro que el código pide exista en `ctl.parametro`.
- **Los parámetros opcionales del servicio** (`aperturas.json`, `avisos.json`, `conteos.json`, `citas.json`, `entradas.json`, `empresa.json`, `devoluciones.json`, `piloto.json`) y las claves que faltan dentro de un JSON toman su valor por omisión sin decirlo.
- **Lo demás de los `.env`** tiene un valor por omisión documentado, que es el de esta PC (la instancia local de SQL, el puerto, los límites, las carpetas).
- **`destinatarios.json`** nunca lanza: devuelve sus errores, que el bot imprime en cada vuelta y ahora también la R00 cuando el bot está prendido.
- **`turnos/rol_prueba.py`** (solo desarrollo) y los `try/except` del hilo de tareas de `correr.py`, que anotan el error en el registro y siguen.

**Dónde quedó probado.**

- `cierre_semanal/banco_configuracion.py` (nuevo, 56 comprobaciones): lo que falta y lo que se dice; importar `base.py` y `sic.py` sin python-dotenv, de verdad (78, sin Traceback); cada programa antes de tocar la base (con una conexión que explota si llega a ella); la R00; y que no vuelva a haber un `except ImportError: pass`.
- `turnos/banco_configuracion.py` (nuevo, 38 comprobaciones): lo mismo del lado del servicio, con `correr.py` y `puente.py` de verdad (una variable vaciada desde el entorno y una base que no existe).
- `turnos/banco_instancia.py` falló en la primera pasada y con razón: arrancaba `correr.py` con una carpeta de parámetros vacía. Ahora le pone los tres obligatorios.

**Regresiones (11/11, 10:01 a 10:10), con este ajuste:**

- **Cierre, la obligatoria:** 40 bancos, 1,208 comprobaciones en verde.
- **Servicio:** 33 bancos, las 79 pruebas Node del WMS y `banco_render`. Todo en verde después de corregir `banco_instancia` (la primera pasada: 1 falla, esa).
- La vuelta de las 09:55 corrió entera con el código nuevo: carga, R00, reglas, mensaje y bot en 0.

### Decisión 3 · Los respaldos en Drive van comprimidos

**Cómo.** Con `zipfile` de la biblioteca estándar (deflate), sin instalar nada. El zip lleva el `.bak` adentro y se abre con el Explorador de Windows.

- El respaldo local no cambia: `.bak` verificado por SQL Server, 7 en `C:\ProgramData\Recepcion\respaldos`.
- **La copia afuera** (`turnos/respaldo.py` y `cierre_semanal/respaldo_cierre.py`, y la tarea de la sesión `turnos/copia_respaldo.py`): se comprime en una carpeta de paso, **se comprueba** (el zip se lee entero y lo de adentro pesa lo mismo que el original) y entonces se copia como `<nombre>.bak.zip`, comparando el tamaño. Si afuera estaba el mismo respaldo sin comprimir, la comprimida lo reemplaza.
- **30 copias por base.** La rotación cuenta las comprimidas y las sueltas de antes, que salen cuando les toca.
- Para la tarea de la sesión, «falta» el respaldo cuyo zip no está afuera o no trae el `.bak` entero (un zip cortado no abre).

**Por qué zip y no lzma.** Medido con los respaldos de verdad:

| Respaldo | Sin comprimir | zip (deflate 6) | lzma (preset 1) | lzma (preset 6) |
|---|---|---|---|---|
| `AuditoriaCierre` | 759.8 MB | 90.0 MB en 7 s | 70.9 MB en 21 s | unos 50 MB en 4 a 5 min |
| `Recepcion` | 18.7 MB | 6.2 MB en 0.3 s | 5.7 MB en 1 s | 5.5 MB en 3 s |

Con zip la copia baja a la octava parte en 7 segundos y cualquiera la abre. lzma ahorra 20 MB más por copia, tarda el triple y pide 7-Zip para abrirla.

**Cuánto pesa la rotación en Drive.**

| | Antes | Ahora |
|---|---|---|
| Lo que hay hoy (7 de `Recepcion` y 1 de `AuditoriaCierre`) | 891.8 MB | **142.1 MB** |
| Con las 30 de cada base | unos 23.4 GB (22.8 + 0.6) | **unos 2.9 GB** (2.7 + 0.2) |

Las 8 copias que ya estaban en Drive se comprimieron el 11/11 a las 10:15 con `copia_respaldo.py`. Cada una tiene su original en esta PC.

**La prueba pedida: la copia comprimida se descomprime y se restaura en una base de pruebas.**

- **`Recepcion`** (`turnos\respaldo.py --probar-copia`, 11/11 10:15): la copia de las 08:50 (6.2 MB; el `.bak` de adentro, 18.7 MB) se restauró en la base de paso `Recepcion_restauracion`: 47 tablas y 969 filas en 0.6 segundos. Contra la base de ahora, 44 tablas con las mismas filas y 3 con otras (lo que entró después de las 08:50). La base de paso se borró al terminar. No usé `Recepcion_pruebas`: restaurar ahí metería los datos de verdad en la base de los bancos.
- **`AuditoriaCierre`** (`cierre_semanal\respaldo_cierre.py --restaurar-copia`): la copia del 10/11 a las 14:05 (90.1 MB; adentro, 759.8 MB) se restauró en `AuditoriaCierre_pruebas` en 6.6 segundos: 27 reglas (27 hoy), 67 parámetros (74 hoy), 3,122 hallazgos (3,152 hoy). Lo descomprimido se borró.
- **En los bancos**, cada vez: `turnos/banco_respaldo.py` (de 27 a 39) saca el `.bak` del zip y lo compara byte por byte con el original, restaura la copia en `Recepcion_restauracion_banco` (las mismas 2,149 tablas) y la borra; una copia dañada lo dice y no lanza; restaurar o borrar sobre la base del servicio se niega. `cierre_semanal/banco_respaldo_cierre.py` (12) restaura en `AuditoriaCierre_pruebas` desde la copia comprimida.

**Queda dicho:** el respaldo de `AuditoriaCierre` no corre a diario todavía (su tarea está en `programar_tareas.ps1`, sin registrar): la única copia es la del 10/11 a las 14:05.

### Decisión 1 · Un bot, un flujo: el de auditoría es el mismo «Cierre Diario DPE»

**Lo que no pude hacer.** El flujo actual del cierre no está en el repositorio ni en esta PC (n8n corre en otro servidor), así que no pude fundir los dos en un solo archivo ni probar con su código de verdad. Hice lo que sí se puede probar aquí y dejé los pasos para n8n.

**Cómo quedó.**

- **`avisos_auditoria.json` ya no trae disparador de Telegram.** Son 11 nodos que se pegan dentro del flujo del cierre. Importado como flujo propio con su disparador, le quitaría el bot al del cierre.
- **El prefijo:** todo botón de auditoría sale con `callback_data` que empieza por `aud:` ([Revisado] es `aud:revisado:<hallazgo>`). La PC no cambió: el prefijo lo pone el flujo.
- **«Solo lo del cierre»:** un filtro entre el disparador y la rama que hoy contesta el paquete. Deja pasar todo tal cual menos los toques `aud:`. Como no sé qué hace esa rama con un botón que no conoce, no le llega ninguno.
- **El disparador va a los dos lados:** a «Auditoría · Revisado o /start» y, por el filtro, a la rama del cierre.
- **El buzón** usa su propia llave en los datos del flujo (`aud_buzon`): no toca el paquete ni la página de cada chat.
- El código de los nodos pasó a archivos legibles (`auditoria_validar.js`, `auditoria_toque.js`, `auditoria_filtro.js`) y `armar_auditoria.js` arma el JSON, como en el flujo de salud.

**Los dos tipos de botón, probados** (`n8n/probar_flujo_auditoria.js`, de 30 a 42; `banco_flujo_auditoria` en la regresión). La prueba sigue las conexiones como quedan en n8n, con un solo disparador:

| Llega | A la rama del cierre | Auditoría |
|---|---|---|
| 13 botones del paquete (`todos/compras`, `a203/compras#2`, `mas`, `resumen` y otros que no empiezan por `aud:`) | Los 13, en orden y tal cual (el mismo item) | Nada: ni contesta ni anota |
| [Revisado] (`aud:revisado:41`), dos veces | Nada | Al buzón una sola vez, y «Anotado» |
| Un `aud:` que no conoce | Nada | «Ese botón ya no está en uso» |
| `/start` | Llega, como hoy | Contesta el número de chat |
| Texto suelto | Llega, como hoy | Nada |
| Los datos del flujo del cierre (el paquete, la página de cada chat) | Intactos | — |

**Lo que hay que hacer en n8n** (el detalle, en `cierre_semanal/n8n/README.md`): guardar una copia del flujo del cierre; pegar los 11 nodos en su lienzo; borrar la flecha del disparador a la rama del paquete y poner disparador → «Solo lo del cierre» → esa rama, y disparador → «Auditoría · Revisado o /start»; poner `N8N_AUDITORIA_TOKEN` y `AUDITORIA_BOT_TOKEN` en el servidor de n8n; copiar la URL del webhook a `N8N_AUDITORIA_WEBHOOK` del `.env`; y probar un botón del paquete y `/start`.

**Falta de tu lado:** una exportación del flujo del cierre (Download). Con ella armo un solo archivo con las dos cosas y lo pruebo con el nodo de verdad que busca la sección.

### Ajuste 7 · GitHub: en qué quedó la revisión de secretos

- **No hubo push.** El repositorio no tiene remoto configurado. Todo sigue en esta PC, en la rama `etapa-6`, con el historial completo guardado aparte en un paquete de git (`Documents/Respaldos-git`).
- **La revisión del 10/11 quedó limpia y con tu visto bueno al plan:** una rama `main` nueva con una sola foto del código (sin el historial viejo, que sí tuvo claves), la etiqueta `base-2026-11-10` y el push solo de esa rama.
- **Repetida el 11/11 sobre lo de hoy** (commit `70df22f`, 569 archivos, después de F4, F5 y estos ajustes):
  - de los 20 valores reales de los `.env`, **ninguno** aparece;
  - de los 2 chats de Telegram reales y los 21 correos de usuarios reales, **ninguno**;
  - ningún archivo de más de 10 MB; `.env`, `destinatarios.json` y `TOKEN_PARA_APPS_SCRIPT.txt` siguen fuera por `.gitignore`, y el gancho de `pre-commit` (`.githooks`) sigue activo.
- **Lo que el escáner lista y no es un secreto:** 37 «claves» y tokens de mentira de los bancos, 16 correos `@prueba.test` y ruido dentro de imágenes, 7 direcciones de QR de mentira y una dirección de n8n de ejemplo (`n8n.ejemplo`).
- **Una cosa para que decidas:** `turnos/parametros/empresa.json` lleva el correo de contacto de la empresa (uno de hotmail), que es el que sale impreso en el conduce. No es una clave, pero es un dato real. Si no lo quieres en GitHub, lo paso a un archivo fuera de git.
- **Lo que falta para el push:** el nombre y el correo `…@users.noreply.github.com` con que quieres que salgan los commits, y tu visto bueno. Los commits de hoy salieron con la identidad de git de esta PC (un correo de trabajo); en la foto limpia van con la que tú digas.

---

## Después de F5 (11/11/2026): la vuelta que revivió al día siguiente, y los reportes del día solo a su hora

**Lo que pasó.**

- El 10/11 la PC se durmió hacia las 16:19, con la sesión abierta. La vuelta de las 18:10 no corrió a su hora: la tarea arrancó a las 18:19, avanzó a las 22:19 y se congeló en la carga.
- El 11/11 a las 08:50 la PC despertó y la vuelta siguió donde estaba: la carga terminó por tiempo (código 124, 37,945 segundos), la R00 no bloqueó y empezaron las reglas de 5 semanas. Lo siguiente era mandar a gerencia y a operación el «reporte del día» con fecha del 11, hecho a las 9 de la mañana.
- El usuario eligió detenerla (08:52). No salió nada: el último envío es el paquete de las 16:01 del 10/11. **El reporte del día del 10/11 no salió.**

**1. La vuelta que empezó otro día se abandona** (`ciclo.py`).

- Antes de cada paso se mira la fecha. Si ya no es el día en que la vuelta empezó, se abandona ahí: no juzga y no manda el mensaje, el bot ni los PDF (`Vencida`).
- No cuenta como vuelta hecha: `logs/vueltas.json` la guarda aparte, en `abandonada`, y para el latido la última vuelta completa sigue siendo la que sí terminó.
- Termina en 0: no es una falla que el Programador tenga que repetir.

**2. Los reportes del día: una vez por día y nunca antes de la hora del cierre** (decisión del usuario del 11/11). Cubre dos casos que el punto 1 no cubre: la vuelta de las 18:10 que se pierde entera y el Programador lanza a la mañana siguiente (empieza hoy, así que no está vencida), y la que termina con error después de mandar y el Programador repite.

- **`entrega.dia_desde`** (`sql/09`, aplicado: 18:00). Un solo parámetro.
- **`entrega.py`:** el operativo y el gerencial del día no salen antes de esa hora, y cada uno sale una sola vez por día (`aud.pulso`: `pdf_op` y `pdf_dia` con `enviado = 1` y fecha de hoy). Uno que n8n no recibió sí se vuelve a mandar. `--mostrar` arma sin mandar, a cualquier hora; `--forzar-dia` manda aunque sea temprano o ya haya salido.
- **`ciclo.py`:** una vuelta del cierre (`--dia`) que arranca antes de esa hora corre como una vuelta normal: sin el mensaje del cierre, sin los informes del bot y sin PDF. `--forzar` la deja ser la del cierre.
- Los de la semana y del mes no cambian: ya salían una sola vez.

**Dónde quedó probado.**

- `banco_vigilante_salud` (de 82 a 96):
  - la vuelta del cierre, la de cada media hora y la corta que empezaron ayer se abandonan al terminar la carga; la que empezó hoy corre entera;
  - si el día cambia durante las reglas, se abandona antes del mensaje;
  - lo que dice («empezó el 10/11 a las 22:19 y ya es 11/11 a las 08:52… no manda nada») y lo que anota, sin tocar la última vuelta buena;
  - antes de las 18:00 la vuelta del cierre es una vuelta normal; desde las 18:00, la del cierre, también si se atrasó hasta la noche; `--forzar` y `--mostrar`.
- `banco_entrega` (de 73 a 89, todas en verde: hoy el operativo cabe en tres páginas):
  - a las 17:59 y a las 9 de la mañana no sale; desde las 18:00, sí;
  - lo que ya salió hoy no se repite; cada reporte por su cuenta; lo no enviado se reintenta; mañana vuelve a tocar;
  - con `entrega.main()` de verdad sobre una sola conexión: antes de la hora no sale ninguno de los dos y lo dice; a su hora salen los dos; si la vuelta se repite, no salen otra vez.

**Regresión del cierre (11/11, 09:05; F5 y estos dos cambios juntos):** 41 bancos, 1,183 comprobaciones en verde y 2 en rojo, las dos de `banco_foto`.

- **`banco_foto` falla a esta hora y no por el código.** Compara 30 saldos y los tránsitos de ruta contra el ERP en vivo, y por la mañana el despacho edita esas líneas en sitio: la revisión del kardex encontró 5 editadas en los ocho minutos anteriores, y en cada corrida fallan productos distintos, por una unidad. El 10/11 a las 15:31 pasó. **La etiqueta `etapa6-F5` se pone cuando pase.**
- **`banco_devoluciones` falló en la primera pasada y pasó después de la carga completa y las reglas de cinco semanas.** Una devolución con fecha del 06/11 entró al ERP el 10/11 por la tarde; `mod.der_devolucion_ciclo` solo repasa las semanas anteriores a las 18:10, y la vuelta del 10/11 no corrió. No era la vuelta corta, como supuse primero.
- La regresión del 10/11 a las 16:15 no vale: la partió el sueño de la PC (un banco «tardó» 59,510 segundos).

**La IP (11/11):** la PC está en otra red (CLAROEX6Q3) y las apps usan la `.186`. Esa red está marcada «Pública» en Windows: el firewall no deja entrar al servicio desde el celular hasta que se marque como privada. El SIC sí se alcanza desde ahí.

---

## F5 · La salud: el latido, el cierre vigilado y la vuelta corta (10/11/2026): hecho en la PC, sin programar

Lo pedido, punto por punto, y dónde quedó probado. El banco es `banco_vigilante_salud.py` (82), que corre además `n8n/probar_salud.js` (52).

**1. El latido** (`vigilante_salud.py`).

- Consulta `/api/v1/salud` y manda `{ok, alertas[], hora}`, más las horas del cierre, a quién avisar y el calendario. Siete campos y nada más.
- **Sin claves, tokens ni direcciones con código:**
  - con un `/salud` de mentira lleno de ellos, el latido no lleva ninguno, ni el detalle de un error (que puede traer el nombre del servidor), ni lo demás que trae `/salud`;
  - el latido de verdad de hoy no lleva ninguno de los 17 valores secretos de los dos `.env`;
  - el token de n8n va en la cabecera, no en el cuerpo ni en el log.
- **Sin sesión de Windows:** la tarea «Cierre semanal - latido» queda en `programar_tareas.ps1` con el mecanismo del vigía (S4U, al iniciar el sistema y cada 5 minutos). El banco comprueba que no es «solo con la sesión iniciada» y que el programa corre con `pythonw.exe`, sin consola, contra un n8n de mentira: sale, termina en 0 y deja su renglón.
  - **Lo que no se pudo probar aquí:** que corra de verdad sin sesión. Hace falta registrar la tarea como administrador; se comprueba junto con la prueba del vigía.
  - Las dos tareas del cierre registradas hoy siguen «solo con la sesión iniciada»: el script nuevo todavía no se ha corrido.

**2. El latido también vigila el cierre.**

- `ciclo.py` anota en `logs/vueltas.json` cuándo terminó cada vuelta y con qué código. La vuelta de las 16:00 ya lo escribió.
- El latido lleva la hora de la última completa y de la última corta. En el flujo: la completa con más de 45 minutos, o la corta con más de 20, en su horario → «El cierre no está corriendo · la última vuelta completa terminó a las 09:58 (hace 52 min)». Se resuelve cuando vuelve a correr.
- **Sin falsas alarmas:** fuera de su horario no se juzga; con la PC recién encendida, tampoco, hasta que lleve mandando latidos el tiempo de su tope; una vuelta que nunca corrió no se vigila.
- **Además de lo pedido:** si la última vuelta completa terminó con error, avisa («… salió con código 1»). Es el otro caso que pasó sin que nadie se enterara: las 18:10 del 02/11 al 06/11. Se apaga con `cierre.avisar_error`.
- **La vuelta corta no existía.** Estaba aprobada (decisión 5) y ninguna fase la había construido; el latido no podía vigilar algo que no corre. Se hizo aquí:
  - `ciclo.py --corta`: `cargar.py --corta` (kardex incremental, compras y recepción del servicio), la R00, `reglas.py --recepcion` (R16–R26 y lo de R04, R08 y R12 de las RECs del servicio) y el bot;
  - **medida de verdad:** 21 segundos (17 de carga, 2 de reglas);
  - va a los minutos 5, 15, 25…; la corta nunca espera y la completa espera hasta 3 minutos a una corta;
  - las reglas de las demás áreas no se tocan: lo abierto de otra regla no queda «Desaparecida».

**3. El flujo de n8n** (`n8n/salud_recepcion.json`).

| Pedido | Caso que lo prueba |
|---|---|
| Alerta nueva → con sonido al Admin y a la lista de fallas | «alerta: sale al segundo latido seguido, con sonido y a cada destino» |
| Silencio de más de 15 minutos en horario | «silencio: sin latido por más de 15 minutos en horario» (a los 15 justos no; a los 20 sí) |
| Al resolverse se edita el mismo mensaje, con cuánto duró | «alerta resuelta» («✓ resuelto · 10:20 · duró 15 min») y «vuelve» («duró 42 min») |
| Sin repetir | «la misma alerta tres veces seguidas sale una vez»; con otros números o en plural es la misma |
| 2 latidos para salir y 2 para resolverse | «una alerta que dura un solo latido no sale»; «falta un latido y vuelve: no se repite, y no se resuelve» |

**4. Los dos modos.** `modo` en el nodo «Parámetros»: `empujado` (hoy) o `directo`. La prueba comprueba que con `directo` el reloj consulta `/salud` y que la palabra no se mira en ningún otro lado fuera del juicio. Dos casos corren el modo directo entero.

**5. Las pruebas.**

- `probar_salud.js`: 24 casos. Los nueve pedidos (ok, alerta, alerta resuelta, silencio, silencio fuera de horario, vuelve, tres veces seguidas, un solo latido, el cierre parado) y 15 bordes: fin de semana y feriado, la corta parada, la PC recién encendida, el cierre con error, el servicio caído con la PC arriba, la limpieza, sin destinos, Telegram que no acepta y el modo directo.
- **Paridad:** el juicio está dos veces, en el flujo y en `juez_salud.py`. Los dos corren los mismos casos y el banco compara los 179 pasos: las mismas 60 acciones, con el mismo texto, y el mismo estado al final.
- **El modo local** (`--sin-n8n`): con un bot de mentira, la alerta sale a la lista de fallas al segundo latido, no se repite y al resolverse edita los mismos mensajes. De verdad, hoy: 0 mensajes (sin alertas) y, sin el flujo de auditoría importado, lo dice y lo reintenta.

**Regresión del cierre:** la del 11/11 a las 09:05, anotada arriba («Después de F5»): 41 bancos, 1,183 en verde y 2 en rojo de `banco_foto`, que compara contra el ERP en vivo.

**Falta, y no es código:**

- importar `salud_recepcion.json` en n8n, con sus variables (`N8N_SALUD_TOKEN`, `AUDITORIA_BOT_TOKEN`), y poner `N8N_SALUD_WEBHOOK` y `N8N_SALUD_TOKEN` en el `.env`;
- los chats en `destinatarios.json` (hoy no existe: el latido sale con `destinos` vacío);
- correr `programar_tareas.ps1` como administrador: registra el latido y la vuelta corta, y pasa las demás a «sin sesión».
- **Ojo con el horario del silencio:** es L–V de 07:00 a 19:00, como se pidió. Esta laptop llega después de las 07:00 y se va antes de las 19:00: mientras sea así, cada mañana saldrá «sin señal» hasta que llegue. Es un parámetro del flujo.

---

## F4 · El cierre diario y la página de recepción (10/11/2026): hecho en la PC, apagado

- **Los números, `recepcion_cierre.py`** (solo lee; lo marcado como prueba no cuenta):
  - `cerro`: recepciones por almacén, entregas por proveedor (incompletas con lo que faltó, con sobrante, averías, líneas devueltas), diferencias confirmadas y el patio (mediana y máximo).
  - `decisiones`: ajustes por aprobar, proveedores con entregas incompletas repetidas (3 en 30 días) e investigaciones vencidas.
  - `viene`: los camiones del próximo día hábil y las OC atrasadas por proveedor, con la regla de la decisión 7.
  - `control` y `semana_control`: lo del Admin.
- **Los informes del bot** (`mensajes_auditoria.py` y `bot_auditoria.informes()`): no suenan, no llevan botones y no se editan después.
  - En la vuelta del cierre (`ciclo.py --dia` pasa `--dia` al bot): el cierre de control al Admin, con el enlace de cada bandera, y el de recepción a gerencia.
  - El lunes después de las 08:00: la semana anterior, al Admin (cuadre a la primera, recuentos por cada 100 líneas, motivos, tiempos de respuesta y entradas tardías) y a gerencia (con la tendencia). El primer día hábil del mes, el mes a gerencia.
  - Si ese día no hubo vuelta, salen en la siguiente: la semana hasta el viernes y el mes hasta el día 7.
- **La página «Recepción»** (`recepcion_pdf.py`): una hoja al final del gerencial del día (página 2), de la semana y del mes (página 3). Nace apagada: `recepcion.pagina_pdf = 0`. Si no se puede armar, el gerencial sale sin ella y lo dice.
- **`sql/08_cierre_diario.sql`**, aplicado en la base real: solo parámetros. F4 no crea tablas.
- **El flujo de n8n** (`avisos_auditoria.json`): `sendMessage` va sin vista previa de enlaces, porque el cierre de control los lleva dentro del texto. `probar_flujo_auditoria.js` lo comprueba (30).
- **`banco_cierre_diario` (78),** con un miércoles sintético y proveedores inventados:
  - los números del día y sus bordes: la REC de prueba y la borrada en el origen no cuentan; el proveedor con 2 incompletas en la ventana y una del día 31 no es «repetidas»; el viernes, lo que viene es el lunes;
  - las OC: atrasada, en plazo, sin historial (15 días), entrega parcial, de más de 180 días, de importación y fuera del alcance;
  - el control: lo crítico primero; fuera lo heredado, lo justificado por prueba, lo de ayer y lo que no es de recepción; el modo prueba aparte;
  - los textos, renglón por renglón; el tope de 12 banderas con «… y 8 más»; el enlace con el `&` escapado;
  - el motor: solo en la vuelta del cierre, una vez, a quien toca; a la mañana siguiente no se editan; sábado, marcha blanca y apagado; la semana y el mes con sus plazos;
  - los PDF de verdad con la página (`entrega.py --mostrar --con-recepcion`, sin mandar nada): el del día con 2 páginas, la semana y el mes con 3.
- **`banco_bot_auditoria` (28)** corre un lunes: ahora apaga el informe de la semana con su parámetro, porque prueba los mensajes por caso.
- **Regresión del cierre:** 40 bancos, 1,073 comprobaciones. Solo falla «el operativo cabe en tres páginas» de `banco_entrega`, con los datos de hoy, como antes de F4.
  - En la primera pasada falló además `banco_cargar_recepcion`: su vigilante de que el cierre no nombre los esquemas `rec.`, `turnos.` ni `av.` del servicio se disparó con una variable llamada `rec` (`rec.startswith`). Se renombró; el vigilante queda como estaba.
  - La vuelta programada de las 15:30 corrió con el bot nuevo: código 0, en seco.
- **En la base real, en seco** (`bot_auditoria.py --seco --dia --ver`): ninguna bandera y ninguna recepción (hoy todo lo del servicio es de prueba), sin agenda para mañana y 34 OC atrasadas de 14 proveedores, con 42 de saldo pendiente. «El día» empezó el 07/11: el lunes 09/11 fue feriado.
- **El ejemplo:** [cierre-diario-ejemplo.md](cierre-diario-ejemplo.md) y [ejemplo-pagina-recepcion.png](ejemplo-pagina-recepcion.png), escritos por el banco con `--ejemplos`.
- **Falta, y no es código:**
  - que el usuario revise los textos y la página, y entonces poner `recepcion.pagina_pdf` en 1;
  - lo mismo que en F3 para el bot: importar el flujo, los chats y prender.

---

## Del plan de migración, en la laptop (10/11/2026): el respaldo del cierre, los requisitos y el entorno del cierre

- **1. El respaldo diario de `AuditoriaCierre`:**
  - `respaldo_cierre.py`, `sql/07` (`ctl.respaldo`) y la tarea «Cierre semanal - respaldo» (18:45) en `programar_tareas.ps1`;
  - `COPY_ONLY`, `CHECKSUM` y `RESTORE VERIFYONLY`; 7 aquí y 30 en la copia afuera, la misma carpeta de Recepción; solo los archivos con fecha.
  - **El primero de verdad:** 760 MB en 4.4 s, copiado a G:. Esa rotación ocupa unos 5.3 GB aquí y 23 GB en Drive.
  - **Restaurado en `AuditoriaCierre_pruebas`:** reglas 27/27, parámetros 67/67, hallazgos 3,122/3,122, eventos 4,871/4,871 y RECs 5/5. `ctl.respaldo`, 1/0: su renglón se escribe después del respaldo.
  - **`banco_respaldo_cierre` (11):** el respaldo verificado con su copia y su renglón, las 23 horas, la rotación sin tocar `AuditoriaCierre_para_pruebas.bak`, la copia que falla, la copia en sesión y la restauración.
  - **`turnos/copia_respaldo.py`** también copia los `AuditoriaCierre_*.bak` fechados cuando la copia es de la sesión. `banco_respaldo` suma una comprobación (27).
- **2. Los requisitos completos:**
  - `turnos/requirements.txt` es el `pip freeze` de `turnos/.venv`, con pyodbc, pillow y fonttools, que faltaban;
  - `cierre_semanal/requirements.txt` es nuevo.
  - **Un entorno del servicio armado solo desde su archivo**, aparte, quedó idéntico a `turnos/.venv` y pasó la regresión del servicio en verde: 1,915 comprobaciones, Node 79/79 y render. `turnos/regresion.sh` acepta `TURNOS_PY`.
- **3. El cierre en su propio entorno:**
  - `cierre_semanal/.venv`, borrado y rearmado solo desde su archivo;
  - `programar_tareas.ps1` usa su `pythonw.exe`; `regresion.sh` lo usa por omisión (`CIERRE_PY` lo cambia); `ciclo.py` ya usaba el intérprete que lo corre.
  - **La primera vuelta encontró dos cosas:**
    - Faltaba `python-dotenv`. `base.py` y `src/sic.py` la cargan dentro de un `try`, y sin ella el cierre corría sin las claves del `.env`, sin avisar. Entró en los requisitos.
    - `banco_cargar_recepcion` recorría también los archivos de `.venv`. Ya no.
  - **Regresión del cierre con su entorno:** 39 bancos, 994 comprobaciones. Solo falla «el operativo cabe en tres páginas» con los datos de hoy (punto 1 de las decisiones de la tarde).
  - **Las tareas registradas hoy siguen con el Python global** hasta que el usuario vuelva a correr `programar_tareas.ps1` como administrador.

---

## F3 · El bot de auditoría (10/11/2026): hecho en la PC, apagado

- **F3a** (cb1a5f4):
  - `mensajes_auditoria.py`: los textos, en dos líneas con el botón debajo, la marca de marcha blanca y la edición «✓ … · hh:mm».
  - `destinatarios.py` y `parametros/destinatarios.ejemplo.json`. `destinatarios.json` no se versiona.
  - `sql/06`, aplicado: `aud.mensaje`, `aud.revisado` y los parámetros, con el bot apagado.
- **F3b, el motor `bot_auditoria.py`, en el ciclo después del mensaje:**
  - Admin: la bandera alta, las diferencias por decidir (una por REC) y la investigación (al abrirse y el día anterior al vencimiento).
  - Gerencia: aprobar ajuste, con su recordatorio a la mañana siguiente.
  - Compras de su almacén: la entrada pendiente, con el recordatorio diario que borra el de ayer.
  - No repite, edita al cerrarse con lo que pasó y reintenta lo fallido. Lleva la marcha blanca (todo al Admin, con «(para …)»).
  - Apagado no manda ni escribe. En seco tampoco pide enlaces al servicio.
- **F3c:**
  - `n8n/avisos_auditoria.json`: el webhook de la PC (enviar, editar, borrar, buzón) y el disparador del bot ([Revisado] al buzón sin repetir, `/start` con el número de chat).
  - `probar_flujo_auditoria.js` y `n8n/README.md`.
  - En la PC, `recoger_revisados`: el hecho abierto queda «Justificada» con quién, evento `revisa`, y el mensaje se edita en la misma vuelta.
- **Bancos:**
  - `banco_mensajes_auditoria` (23).
  - `banco_bot_auditoria` (28): por rol, sin repetir, el martes con los recordatorios y el aviso del vencimiento, las ediciones, el hallazgo reabierto, la marcha blanca, apagado, n8n caído y el buzón.
  - `banco_flujo_auditoria` (29, corre el JS).
  - Regresión del cierre: 38 bancos, 983 comprobaciones; solo `banco_entrega` con el operativo de 4 páginas (datos, punto 1).
  - Una vuelta en seco en la base real: 0 por mandar (0 casos reales). Sin `destinatarios.json`, lo dice.
- **Falta, y no es código:**
  - importar el flujo en n8n;
  - **decidir un bot o dos:** Telegram da un solo disparador por bot, y el del Cierre Diario ya lo tiene su flujo actual. Lo explica `n8n/README.md`;
  - los chats en `destinatarios.json`;
  - prender `auditoria.bot_activo` con el visto bueno, con la marcha blanca.
  - La «vuelta corta» de 10 minutos para las altas no está programada todavía: hoy el bot corre con el ciclo de 30 minutos.

---

## Decisiones del 10/11 (tarde), 5: el plan de la migración al servidor

- **`planificacion/etapa-07/migracion-servidor.md`**, sin mover nada:
  - lo que corre hoy y qué necesita cada pieza;
  - lo que hay que saber del servidor;
  - qué se instala y cómo, con ruedas si no hay pip;
  - las bases y cómo pasan;
  - las cuentas;
  - la red (A: la red del almacén; B: HTTPS publicado, recomendada para el chofer y el WMS de producción);
  - la recogida del WMS y la instantánea del cierre;
  - n8n en el mismo servidor (la salud pasaría a la consulta directa);
  - los respaldos fuera del servidor (también `AuditoriaCierre`, que hoy no tiene);
  - los pasos del cambio y cómo volver atrás, con la reimpresión de los QR;
  - 12 preguntas para TI.
- **El inventario de la etapa 1c nunca volvió.** Falta correr `planificacion\etapa-01c\inventario_servidor.ps1` en el servidor (solo lee) y traer el `inventario_<fecha>.txt`.
- **De paso:** `turnos/requirements.txt` está incompleto (le faltan `pyodbc`, `pillow` y `fonttools`) y el cierre corre con el Python global de la laptop. En el servidor van los dos en su entorno.
- **Sin bancos:** es un documento.

---

## Decisiones del 10/11 (tarde), 4: el vigía, las tareas y la copia del respaldo en la sesión

- **`turnos/vigia.py`:**
  - si existe `turnos/datos/vigia.pausa`, no hace nada;
  - mira el candado de `instancia.py` sin tomarlo: si otro lo tiene, anota «ya corre» y sale con 0;
  - si está libre, corre `correr.py` o `puente.py` con la salida en `turnos/datos/logs/<programa>_<fecha>.log` y sale con el código del programa;
  - anota todo en `vigia.log` y poda los logs de más de 30 días.
  - Contra el servicio y el puente que corren en sus pestañas dijo «ya corre» con sus PID, y no arrancó nada.
- **`turnos/programar_servicio.ps1`** (administrador, ASCII, sin errores de sintaxis; lo corre el usuario):
  - «Recepcion - servicio» y «Recepcion - puente»: S4U, `Limited`, al iniciar el sistema y cada 5 minutos, `IgnoreNew`, sin tiempo límite, prioridad 5;
  - si hay `TURNOS_RESPALDO_COPIA_DIR`, también «Recepcion - copia del respaldo» en la sesión (al entrar y cada hora), y deja `TURNOS_RESPALDO_COPIA_EN_SESION=1` en `turnos/.env`;
  - `-Quitar` deshace todo.
- **`turnos/servicio.ps1`** (sin administrador): `estado`, `parar` (deja la pausa y detiene los procesos) y `arrancar` (quita la pausa y pide las tareas). `estado`, `parar` y `arrancar` se probaron con el servicio de las pestañas, que después se volvió a levantar.
- **`turnos/copia_respaldo.py`:** copia a G: los `.bak` que falten o hayan quedado de otro tamaño y lo anota en `turnos.meta`, igual que el servicio. Si no está la unidad, lo dice. Con `TURNOS_RESPALDO_COPIA_EN_SESION=1`, el servicio solo respalda.
- **El README del servicio** (`planificacion/etapa-02/README.md`, «Arrancarlo») explica las tareas, los logs, `servicio.ps1` y el arranque a mano.
- **Pruebas:**
  - `banco_vigia` (13): candado libre (log, código, `vigia.log`), candado ocupado, el programa arriba no se duplica, la pausa, la poda de logs y los dos programas de verdad. Entró a `turnos/regresion.sh`.
  - `banco_respaldo` 5 (7): la copia desde la sesión, lo que falta, lo cortado, sin unidad, sin carpeta, y la opción en `config`.
- **La falla esporádica de `banco_e1` tenía causa, y no era el servicio.** Los bancos inventaban la factura con 6 caracteres hexadecimales al azar. Si salían todos letras (cerca del 0.3 % por turno), la puerta la rechazaba con razón: «tiene que llevar al menos un dígito». Volvió a pasar esta tarde y quedó en el log.
  - Los 13 bancos con ese generador ahora usan 8 dígitos al azar.
  - Regresión del servicio en verde: 1,914 comprobaciones, Node 79/79 y render.
- **El orden de los scripts de administrador** (los corre el usuario):
  1. `cierre_semanal\energia_pc.ps1`, sin opciones (inicio rápido apagado);
  2. `cierre_semanal\programar_tareas.ps1`;
  3. `turnos\programar_servicio.ps1`;
  4. cerrar las pestañas del servicio y del puente (o `servicio.ps1 parar` y `servicio.ps1 arrancar`);
  5. la prueba de la sección 4.6 de la propuesta, juntos.

---

## Decisiones del 10/11 (tarde), 3: quitar la marca de prueba

- **El servicio** (`turnos/sql/024_desmarcar_prueba.sql`, aplicada en la base real con el servicio detenido unos segundos a las 13:12):
  - **El botón:** el Admin quita la marca desde la ficha («Quitar la marca de prueba»), con motivo obligatorio y bitácora (`desmarcada_prueba`).
  - **Qué se desmarca:** la REC, su turno y su viaje (si no, la REC heredaría la marca de ellos). Lo que cuelga de la REC la sigue en las vistas `aud`.
  - **El barrido no la vuelve a marcar:** `prueba_manual = 1` guarda que lo decidió el Admin, y `marcar_antes_del_piloto` ya no toca esas filas.
  - **El choque de factura:** si la factura de la REC ya está en una REC de verdad, no se desmarca, y lo dice.
- **El cierre no necesitó código:** `registrar` reabre lo «Justificada» cuando la regla lo vuelve a ver.
- **Pruebas:**
  - `banco_aud` 2f (11):
    - el encargado no puede y sin motivo no se quita;
    - el Admin la desmarca y la REC, el turno, el viaje y 15 filas que cuelgan dejan de ser prueba;
    - la bitácora de las tres;
    - el barrido no la vuelve a marcar;
    - marcar otra vez, quitar otra vez, y «no es de prueba»;
    - la REC de prueba de la F-77 no se desmarca porque su factura ya está en una REC de verdad.
  - `banco_prueba_recepcion`: marcada, «Justificada»; desmarcada, los tres renacen («Reabierta», historia nace → justifica → reabre); marcada otra vez, «Justificada» sin duplicarse.
- **Regresiones:**
  - Servicio en verde: 1,894 comprobaciones, Node 79/79 y render.
  - Cierre: `banco_cierre` falló una vez porque la foto que retomé a mano era más nueva que `der_saldo_estado`. Pasa entero después de `reglas.py --semanas 1`.
  - `banco_entrega` sigue con el operativo de 4 páginas (datos, punto 1).

---

## Decisiones del 10/11 (tarde), 2: una factura de prueba no bloquea una real

- **El servicio** (`turnos/sql/023_factura_sin_pruebas.sql`, aplicada en la base real con el servicio detenido unos 40 segundos, 12:58):
  - el índice único `ux_recepcion_factura` ahora filtra `es_prueba = 0`;
  - `repositorio_rec.crear` y `existe_clave` no cuentan las RECs de prueba;
  - entre RECs de verdad la factura sigue siendo única.
- **El cierre:**
  - la R16 del servicio no cuenta un intento contra una REC de prueba;
  - si la REC que ya tenía la factura pasa a prueba, el caso queda «Justificada» (`es_de_prueba` ahora mira también la REC en la factura repetida).
- **Pruebas:**
  - `banco_aud` 2e, con el flujo completo: la REC de la F-77 nace de prueba; con `piloto.inicio`, un camión de verdad con la F-77 entra, su REC se crea y no queda factura repetida en la bitácora; un segundo camión de verdad con la F-77 sí se rechaza, contra la REC de verdad; el índice filtra `es_prueba`.
  - `banco_prueba_recepcion`: solo el intento contra una REC de verdad es caso, y se justifica si esa REC pasa a prueba.
- **Bancos ajustados por la 023:**
  - `banco_atencion` y `banco_recepcion` prueban operación real, así que fijan `piloto.inicio` en el 01/01/2026: sin eso sus RECs nacían de prueba y la factura repetida ya no se rechazaba.
  - La prueba 2b de `banco_aud` trata como de verdad, un momento, la REC de la F-1.
  - `banco_salud` espera el último script de `turnos/sql`, no un nombre fijo.
- **Regresiones:**
  - Servicio: todos los bancos en verde. Los tres que fallaron en la primera vuelta (`salud`, `atencion`, `recepcion`) pasan, corridos uno por uno, con 20, 92 y 110.
  - Cierre: en verde salvo dos fallas de datos. `banco_foto` pasa entero después de `cargar.py --diario`. `banco_entrega` sigue con el operativo de 4 páginas, ya anotado en el punto 1.

---

## Decisiones del 10/11 (tarde), 1: el gerencial de octubre y lo retenido

- **El gerencial de octubre salió** el 10/11 a las 12:51 por el canal de gerencia (http 200), con la nota.
  - Antes de mandarlo, el script comprobó que el PDF y el texto fueran los que se mostraron (sha256).
  - Quedó en `aud.pulso` como `pdf_mes` / `2026-10`, enviado.
- **La semana 45 no se manda.** `entrega.limpiar_retenidos` saca de `entrega.retenidos` lo que ya salió (octubre, ya fuera) y lo de un periodo que ya no es el último cerrado.
  - Sacar hoy las dos de la semana 45 la habría mandado a las 18:10, porque hasta el viernes a las 18:00 la 45 es la semana cerrada.
  - Salen solas el viernes 13/11, en la vuelta de las 18:10, sin mandarse. La 46 y noviembre salen normal.
  - Hoy quedan `pdf_ops:2026-W45,pdf_dir:2026-W45`.
- **`banco_entrega`:** 5 comprobaciones nuevas, en verde. La lista se limpia el miércoles (nada), después de octubre (sale octubre) y el viernes después de las 18:00 (sale la 45 y queda vacía).
  - Una comprobación vieja falla con los datos de hoy: «el operativo cabe en tres páginas o menos» da 4.
  - Con el código del commit anterior también da 4. El operativo de hoy abarca del 07/11 al 10/11 porque el del lunes no salió, y la página de traslados queda casi vacía.
  - Mañana, con el de hoy enviado, vuelve a cubrir un día. No se tocó ni el banco ni el reporte.

---

## Antes de F3: el servicio y la PC, los atrasados, R16, lo de prueba y el interruptor (10/11/2026)

### 1. El servicio y la PC

- **El diagnóstico (registro del sistema).** Cada hueco es un «Apagar» con el inicio rápido de Windows, no una suspensión:
  - Winlogon 7002 y, dos segundos después, Kernel-Power 42 con estado pedido 6, efectivo 5 y motivo «Application API»;
  - al encender, Kernel-Boot 27 tipo 0x1.
  - La PC es una laptop que cambia de red: una de día, otra de noche y los fines de semana.
- **¿Estuvo caído?** Sí. El servicio respalda al arrancar si el último respaldo tiene más de 23 horas. Entre el 06/11 20:03 y el 10/11 09:03 no hay ningún respaldo, así que el 09/11 el servicio no corrió en todo el día, no solo entre las 17:52 y las 19:38. El 10/11 arrancó 48 minutos después de encender la PC.
- **La propuesta, sin aplicar:** `propuesta-servicio-siempre-arriba.md`. Dos tareas S4U (al iniciar el sistema y cada 5 minutos) con un vigía que respeta el candado de `instancia.py`, `servicio.ps1 parar|arrancar|estado` y la copia a G: en la sesión.
- **`cierre_semanal/energia_pc.ps1`**, para que lo corra el usuario como administrador:
  - enchufada, la PC no se suspende ni hiberna y la tapa no hace nada;
  - sin inicio rápido;
  - temporizadores de activación permitidos;
  - `-DesactivarEsperaModerna` (opcional, con la tapa a «hibernar» con batería) y `-Revertir`.
  - La parte que lee se probó; la que escribe necesita administrador.

### 2. Los atrasados

- **`entrega.retenidos`** en `ctl.parametro` (`pdf_ops:2026-W45,pdf_dir:2026-W45,pdf_mes:2026-10`). Las 18:10 ya no mandan solas el semanal de la semana 45 ni el gerencial de octubre. Comprobado con `entrega.py --mostrar`: salen los dos del día y los tres retenidos.
- **El gerencial de octubre** se armó de nuevo con la hora de hoy, porque el de la carpeta de atrasados decía «Preparado el 02/11» con datos del 10/11. Las cifras son las mismas.
  - Queda congelado en `data/cierre/envio_octubre_2026-11-10/`, con su pie (la nota y el pie de siempre, 496 caracteres).
  - Espera tu visto bueno para mandarse.

### 3. R16 a 12 meses

`recepcion.factura_repetida_meses = 12` (`sql/05`). `repetidas_en_meses` agrupa las entradas de la misma factura del mismo proveedor que caen a 12 meses o menos una de otra, en meses de calendario.

`banco_r16` (17 comprobaciones):
- la «001» de Optimar de 2021 y la de 2026 no son caso;
- a 11 meses sí; a 13, no;
- la repetida vieja fuera de la ventana no arrastra a la nueva;
- dos de 2026 y una de 2021 dan un caso sin la de 2021;
- el parámetro manda: con 6 meses, dos entradas a 6 meses y medio no son caso; con 7, sí.

### 4. Lo de prueba: `es_prueba` (022 y `sql/05`)

- **En el servicio:** la `022_es_prueba.sql`, aplicada en la base real. Se detuvo el servicio unos 35 segundos (12:11:33 a 12:12:08).
  - Las 5 RECs, los 5 turnos y el viaje de la base real quedaron de prueba, con lo que cuelga de ellos: 12 líneas, 9 conteos, 14 líneas de conteo, 2 diferencias, 4 entregas y sus movimientos, avisos y copias.
  - Sin marca quedan los usuarios, los avisos del día y de la jornada y las copias de los enlaces de OC, que no son de ninguna REC.
  - `banco_aud` suma 19 comprobaciones:
    - las 18 vistas con `es_prueba` y la herencia;
    - sin `piloto.inicio` todo nace de prueba; con él, lo nuevo nace operación y lo anterior queda marcado (el barrido, en la bitácora); vaciarlo no desmarca;
    - el Admin marca desde la ficha con motivo, y también su turno, con bitácora;
    - el encargado no puede; sin motivo, no; con `piloto.fin` pasado, no y no hay botón; dos veces, «ya estaba».
- **En el cierre:**
  - `sql/05` agrega `es_prueba` a 12 `mod.fct_rec_*`; la carga lo trae.
  - `VIVO` exige `es_prueba = 0`. Lo que se marca después queda «Justificada».
  - El R04 de las tareas del WMS no juzga RECs de prueba.
  - `banco_prueba_recepcion` (11): las RECs como las del 04/11 marcadas como prueba no dan R21, R25 ni R04; las mismas sin marca, sí. Marcadas después, sus tres hallazgos quedan «Justificada» con su evento y no renacen. En la factura repetida del servicio cuenta el turno.

### 5. El interruptor

- **La corrida en seco de las 12:36** (`corrida-en-seco-2026-11-10.md`; reemplaza la de las 11:30, que queda en a328ec9):
  - 0 casos en R16–R26 y en las ampliaciones de R04, R08 y R12;
  - la «001» de Optimar ya no sale; las RECs de prueba del 04/11 ya no dan R21, R25 ni R04;
  - lo de prueba: 5 de 5 RECs, 5 de 5 turnos, 9 de 9 conteos y 2 de 2 diferencias;
  - R01–R15 son iguales al código de F2 (a328ec9): 3,118 contra 3,118, sin cambios.
- **Dónde aparecerían hoy los hallazgos nuevos, antes de F4** (`salidas-reglas-nuevas-2026-11-10.md`, un hallazgo sintético de cada tipo en una transacción que se deshizo):
  - **en el paquete** del bot «Cierre Diario DPE»: todos en «nuevos»; los de R04 también en «compras» (y los B en «top»); el de R08 en «extraños»; el de R12 en «conteos»;
  - **en las cuentas:** el resumen y la semana del paquete (críticos y observaciones), el gerencial del día (los tres de R04 suben «nuevo a vigilar» y «a vigilar» en casos, sin monto) y el texto de las 18:10, que hoy está apagado (`cierre.mensaje = 0`);
  - **en ningún PDF más:** ni el operativo del día ni los de la semana y el mes cambian;
  - **la R18 en «modo prueba»** no aparece en ninguna salida, como se decidió;
  - el escalamiento está apagado (`escalamiento.avisar_desde_nivel = 0`) y `pulso.enviar = 0`: no sale ningún mensaje.
- **Con 0 casos reales, nada aparece donde no debe:** `recepcion.reglas_activas` pasó a 1 a las 12:37:30, en una fila nueva de `ctl.parametro`.
  - Una corrida de `reglas.py --semanas 1` en la base real dio 0 casos y dejó las 13 líneas base (R04E, R08N, R12R, R16, R17, R19–R26) en 0 heredados. La R18 sigue en «modo prueba».
  - Mientras `piloto.inicio` esté vacío, todo lo del servicio es prueba y no nace nada. Al fijarlo, los hallazgos reales aparecerán en el paquete y en las cuentas de arriba hasta que F4 les dé su sección.

### Las regresiones

- **Cierre:** 35 bancos, 896 comprobaciones, en verde.
  - `banco_foto` falló dos veces por frescura del ERP: un tránsito de ruta editado después de la última revisión y, después de `cargar.py --revisar`, la foto de hoy tomada antes de esa revisión.
  - Pasó entero (21) después de `cargar.py --diario`. No tiene que ver con estos cambios.
- **Servicio:** 31 bancos con 1,878 comprobaciones, Node 79/79 y el render, en verde.
  - `banco_salud` esperaba el esquema 021; ahora espera la 022 y, corrido solo, da 20/20.
  - Un descuido: la primera vez lo corrí mientras la regresión seguía, en paralelo.

### Queda abierto

- **La clave de factura del servicio es única también contra las RECs de prueba.** Un camión de verdad con la misma factura que una REC de prueba sería rechazado en la puerta (lo vería la R16 como intento real). No se cambió.
- **La marca del Admin no se deshace** desde la ficha. Una REC marcada por error se desmarca solo en la base.
- **El servicio y la PC:** la propuesta espera tu visto bueno; `energia_pc.ps1` y `programar_tareas.ps1` esperan que los corras como administrador.
- **El gerencial de octubre** espera tu visto bueno para salir.

---

## F2 · Las reglas de la recepción (10/11/2026)

**Lo que hay:**
- `reglas_recepcion.py` trae R16 a R26 y las ampliaciones de R04, R08 y R12, cada ampliación con su propia línea base (R04E, R08N y R12R).
- `sql/04_reglas_recepcion.sql` agrega:
  - `aud.hallazgo.modo_prueba`;
  - `mod.fct_rec_salud`;
  - `mod.der_rec_entrada`;
  - el catálogo de las reglas nuevas;
  - sus parámetros.
- **Un interruptor** decide si corren: `recepcion.reglas_activas`. Sigue en 0 en la base del cierre de verdad. Se prende después de que revises la corrida en seco.

### Lo pedido y dónde se prueba

**1. Cada regla con su banco.** Son 12 bancos nuevos. Cada uno prueba que la regla sale cuando debe y no cuando no.

**Los plazos.** Los de R04, R20, R21 y R22 se miden al minuto: un minuto antes no sale y al cumplirse sí. Se probó también con un feriado en medio (el 25/12, con el fin de semana detrás) y con un fin de semana.
- **Un defecto encontrado:** `reglas.horas_habiles_fn` redondea a la décima de hora. Con ella, 47 h 59 min daban 48.0 y la regla salía hasta 3 minutos antes.
- **El arreglo:** las reglas nuevas cuentan con `reglas_recepcion.horas_exactas`, que no redondea.

R19 se prueba a un minuto de cada lado del vencimiento. R25 se mide en horas de reloj: 2 horas exactas no salen. R26 usa una ventana de 30 días de calendario, como el servicio.

**Los hechos no tienen plazo:** son R16, R17, R18, R23 y R24.

**2. La línea base del día uno** (`banco_linea_base_recepcion`).
- **Día uno:** las 14 reglas encuentran su caso, todo nace heredado y la semana sigue «Limpio». Cada regla deja su fila en `aud.linea_base`.
- **Día dos:** un caso nuevo de cada una no es heredado, y la semana queda «No cerrada».

**3. La guarda de fuentes de distinta edad.**
- Una REC recibida a las 10:00 con el SIC leído a las 09:30 no sale «sin entrada».
- Una REC ligada a las 10:05 a una entrada que el SIC todavía no trae no sale «no existe».
- Una referencia dada después de la lectura del SIC no se juzga.
- Las tres quedan en `mod.der_rec_entrada` como «SIN JUZGAR», con el porqué.

**4. R04 ampliada.**
- **Un caso, un hallazgo:** R04 ya no juzga las tareas del WMS que son RECs del servicio, salvo «registrada antes de llegar». Lo que tenía abierto de ellas se cierra con el motivo. En la corrida real, ninguna REC aparece en las dos.
- **Las tareas manuales del WMS** dan lo mismo que antes. Se comparó con el código de antes sobre la misma copia (punto 10).
- **El escalonamiento:** en plazo no es hallazgo; a las 48 horas hábiles es A, del área Compras; a las 120 es B.
- **La entrada por referencia:** la que el SIC tiene con la REC en su referencia, sin que el servicio la haya ligado, se da por buena y lo dice en `mod.der_rec_entrada` («POR REFERENCIA»).

**5. R12 y la referencia.**
- El margen es el 2 % o media unidad.
- El 101 y el 102 son un mismo edificio.
- Es hallazgo una referencia de otro producto, de otra cantidad o de otro almacén, una que no existe y una que no es un número.
- Se cierra sola cuando ya cuadra.

**6. R16.**
- La clave de la factura es la de `validar.clave_factura` del servicio: paridad en 19 muestras, con ceros a la izquierda, espacios, puntos, barras y minúsculas.
- No cuenta las entradas anuladas, ni las de otro proveedor, ni una factura sin dígitos.

**7. R18 en modo prueba** (`banco_r18`, 15 comprobaciones).
- **Con `true`:** es observación «MISMA PERSONA · MODO PRUEBA», en el estado «Modo prueba», sin línea base, fuera de la semana y de lo que lee el bot.
- **Al pasar a `false`:** queda «Modo prueba cerrado» con su evento, y la R18 arranca limpia.
- **Con `false`:** es B, y la semana queda «No cerrada».

**8. R26.** Hay paridad con el servicio sobre los mismos datos. Se compararon 80 diferencias al azar contra `RepoRecepcion.menores_acumuladas`, la consulta real del servicio sobre su propio esquema en `Recepcion_pruebas`. Salen los mismos 8 productos por almacén, con los mismos montos.

**9. El cierre automático con evidencia.**
- **Se cierra solo, con el motivo en el evento:**
  - la investigación cerrada;
  - el ajuste con referencia, aprobado o rechazado;
  - la diferencia decidida;
  - la entrada ligada que cuadra;
  - la referencia que ya cuadra.
- **Los hechos** (R16, R17, R18, R23 y R24) siguen abiertos en cada corrida hasta [Revisado], que llega en F3. Que el testigo confirme no cierra la R24.
- **Lo demás** que deja de verse queda «Desaparecida» (R19 sin cierre del servicio, R26 cuando la ventana lo deja atrás).

**10. Las reglas de antes.** Se corrieron sobre la misma copia con el código de antes (commit 51ca4b2), en una transacción que se deshizo, y luego con el de ahora.
- R01 a R15 dan los mismos veredictos (estado, severidad y tipo, por huella): 3,114 hallazgos antes y 3,118 ahora.
- Las 4 diferencias son las ENTRADA PENDIENTE nuevas de RECs del servicio. No cambia ningún otro.

**11. La corrida en seco** (`corrida_en_seco.py`). La lista completa está en `corrida-en-seco-2026-11-10.md`.

| Regla | Tipo | Casos | Heredados | Nuevos |
|---|---|---|---|---|
| R16 | FACTURA REPETIDA EN EL SIC | 1 (B) | 1 | 0 |
| R21 | DIFERENCIA SIN DECIDIR | 2 | 2 | 0 |
| R25 | CAMIÓN EN PATIO | 2 | 2 | 0 |
| R04 | ENTRADA PENDIENTE | 4 | 4 | 0 |
| Las demás | — | 0 | — | — |

- **Ningún caso nuevo:** el día uno no avisaría nada.
- **Lo de R21, R25 y R04** sale de las RECs del 04/11, que parecen ser de la prueba con los teléfonos y están en la base Recepción de verdad.
- **El R16 parece un falso positivo:** la factura «001» de OPTIMAR IMPORTACIONES SRL, de 2021 y de 2026.
- **El texto de R25** ahora pone la fecha de la salida cuando no es el mismo día.

**La regresión del cierre: 34 bancos y 878 comprobaciones, en verde.**

En una vuelta anterior `banco_cierre` falló una vez: «descuadres guardado/kardex: 78, los mismos que la foto». Solo pasó con la vuelta programada de las 11:30 recién terminada (la foto se toma otra vez y las reglas corren). Solo pasó de una vez y no tiene que ver con F2. La copia del registro de esa vuelta quedó en `cierre_semanal/logs/regresion_20261110_113537_falla.log`.

## Antes de F2: el cierre detenido, la OC atrasada, los feriados, el 021 y banco_e1 (10/11/2026)

Al cerrar este bloque, las dos regresiones quedaron en verde:
- **Servicio:** 1,859 comprobaciones, Node 79 y render.
- **Cierre:** 21 bancos y 786 comprobaciones.

### 1. Por qué no corrían las tareas del cierre

**Lo que se vio:**
- Las dos tareas («Cierre semanal - pulso» y «… reporte del dia») sí se disparan, pero terminan en **0x800710E0** («el operador o el administrador rechazó la solicitud»). Último intento del pulso: hoy 9:50. Del reporte: el 09/11 a las 19:44.
- Corren como `Owner`, **solo con la sesión iniciada** (Interactive) y **sin privilegios** (Limited). No despiertan la PC, no recuperan la hora perdida y no se reintentan.
- Las condiciones no estorban: no hay restricción por batería (la PC está enchufada al 100 %), ni por inactividad ni por red.
- **La sesión de Windows se cierra y se abre varias veces al día.** Lo muestran los eventos 7001 y 7002 de Winlogon: hoy es la sesión 49 desde el arranque del 15/10. Por ejemplo, el 09/11 se cerró a las 17:52 y no se volvió a abrir hasta las 19:38, así que a las 18:10 no había sesión.
- Además, la PC entra en espera moderna (Kernel-Power 506/507) y se suspende (el 09/11 a las 21:38).
- Sin sesión, una tarea «solo con la sesión iniciada» no corre y queda en 0x800710E0.
- Lanzada a mano, la vuelta corre completa: carga 73 s, R00, reglas 14 s y el paquete, código 0x0. El disparo programado de las 10:30 también corrió (0x0).
- **El historial del Programador de tareas estaba apagado,** y activarlo pide administrador. Por eso no hay detalle de cada rechazo. Hoy hubo uno (9:50) con la sesión abierta que, sin ese historial, no se puede explicar.

**Lo que cambié:**
- **Ya hecho** (las tareas son del usuario, no hace falta administrador): las dos despiertan la PC (WakeToRun) y corren en cuanto se pueda si se perdió la hora (StartWhenAvailable). Se reintentan 3 veces cada 5 minutos, con un tope de 40 minutos.
- **`cierre_semanal/programar_tareas.ps1`,** para correr una vez como administrador (lo tiene que correr el usuario):
  - las registra **sin sesión iniciada** (S4U: Windows no guarda la clave) y **con privilegios** (RunLevel Highest);
  - activa el historial del Programador;
  - permite los temporizadores de activación del plan de energía.

  Sin sesión no hay unidad G: si Google Drive no corre. Esa vuelta no trae la instantánea nueva del WMS, la carga lo dice y la R00 avisa que el WMS es viejo; lo demás corre.

**Lo que no salió.** El gerencial del día no sale desde el **09/10**, no desde el 02/11. El error de `dinero.py` aparece en la vuelta de las 18:10 desde el 13/10, y varios días la vuelta ni corrió. `atrasados.py` armó los 40 reportes que faltan en `data/cierre/atrasados_2026-11-10/`, con un `indice.csv`. No se mandó nada ni se anotó en `aud.pulso`.

| Reporte | Cuáles |
|---|---|
| Gerencial del día | 20: del 12/10 al 06/11 |
| Operativo del día | 11: 12, 14, 15, 16, 20, 21, 23, 26 y 29/10; 04 y 05/11 |
| Semana (operativo y gerencial) | Semanas 42, 43, 44 y 45 |
| Mes | Gerencial de octubre |

Lo «del día» de esos PDF sale de las tablas por fecha y es lo que pasó. Lo «abierto» y lo «nuevo» es el estado de hoy, porque las reglas no corrieron esos días.

### 2. La OC atrasada con la regla del 10/11

- **Atrasada:** sin ninguna entrada en el SIC (ninguna recepción que no esté anulada; en las OC abiertas solo hay «Completa» y «Transito») y con la edad pasada de su plazo. El plazo es el P90 del proveedor, o 15 días sin historial.
- **Entrega parcial:** va en «N OC con saldo pendiente», sin lista.
- **Fuera:** las de más de 180 días, las de importación (Optimar o el almacén 102) y las del 204, que está fuera del alcance del cierre.
- **La consulta de pendientes** ahora trae lo recibido. Se midió en 2.35 s y 1.6 s (antes 1.3 s), con el tope en 120 s.
- **Con los datos de hoy,** son 81 vigiladas: las 80 de la mañana más una que entró hoy.

  | Situación | OC |
  |---|---|
  | Atrasadas | **34** (30 por su P90, 4 por los 15 días) |
  | Con saldo pendiente | **42** |
  | En plazo | 5 |

  Las de importación y las del 204 ya estaban fuera porque todas pasan de 180 días.
- `banco_oc` (37) prueba cada caso y los bordes: 15 días de 15 no es atrasada, lo recibido de menos de 0.01 no cuenta y 180 días todavía se vigila.

### 3. GUANGZHOU

- **Sus 8 OC son de Optimar** (dbSICOptimar), del almacén 102:
  - 5 siguen «Abierta», de 2022 a 2024;
  - 3 están «Completa», de 2026, y son las que le daban un P90.
- **Por eso no estaba en `citas.json`,** que solo lee DPE.
- **La exclusión es general:** toda OC de Optimar (`oc.empresas_importacion`) o del almacén 102 (`oc.sucursales_importacion`) queda fuera de la vigilancia y del P90. El plazo quedó en 19 proveedores.

### 4. Los feriados

Antes de cargarlos se corrieron las reglas completas de 5 semanas (como a las 18:10) dos veces sobre la misma base, sin feriados y con los 12 de 2026. Cada corrida fue una transacción que se deshizo: 306 s y 280 s.

- No apareció ni desapareció ningún hallazgo (3,114 en las dos), y ninguno cambió de estado, severidad, vencimiento ni tipo.
- **Cambia la edad:** 425 hallazgos abiertos cuentan unas 24 horas hábiles menos (el 09/11 deja de contar). De ellos, **23 bajan del nivel de escalamiento 1 al 0**, es decir, ya no llegan a 24 horas hábiles:

  | Regla | Hallazgos |
  |---|---|
  | R13 | 12 |
  | R04 | 6 |
  | R06 | 2 |
  | R10 | 2 |
  | R12 | 1 |

Después se cargaron con `cargar.sincronizar_feriados`, que es ahora el primer paso de `--diario`. Lo que sale de la lista vuelve a su día. La R00 sigue avisando en los dos calendarios que faltan los de 2027.

### 5. El 021

**`aud.salud`.** Ya no trae la clave `sal` de `turnos.meta`, ni ninguna otra que se llame como un secreto (token, clave, secreto, password, hash, huella).

**La prueba nueva (`banco_aud`, sección 2c)** encontró una fuga más: **`aud.copias` traía la dirección completa del QR de cada OC** (copias `oc.enlace`). Con esa dirección cualquiera puede avisar «voy de camino» por esa OC. La vista ahora la deja en NULL y conserva su largo.

La prueba revisa dos cosas:
- **Nombres de columna:** ninguna columna de las 21 vistas se llama como un secreto.
- **Valores:** busca en cada celda de cada vista los secretos reales de la base de pruebas, y no aparece ninguno:
  - la sal;
  - las huellas de IP, de los viajes y de las OC;
  - los códigos de las OC y los de vinculación;
  - las sesiones;
  - la clave de la API, el token del bot y el secreto de las cookies.

El 021 está aplicado en la base real: la sal ya no sale en `aud.salud`, y ninguna de las 10 copias `oc.enlace` lleva datos.

### 6. La falla aislada de banco_e1

- **No se repitió:**
  - 20 corridas seguidas, sin fallas;
  - 10 corridas con otro banco cargando el SQL Server al mismo tiempo, sin fallas;
  - dos regresiones completas.
- **Lo que hace esa línea.** La falla fue la puerta respondiendo sin `turno`, y eso pasa solo cuando algo de la base levanta un error: el servicio responde 500 «Error interno».
- **La causa más probable** es un interbloqueo: SQL Server elige una víctima (1205) cuando está cargado.
  - **Lo que lo apoya:** en la prueba con carga, el banco que hacía de carga perdió las 5 corridas por interbloqueo, por rehacer su esquema a la vez que el otro. La falla fue a las 8:45, recién despertada la PC.
  - **Por qué no se confirma:** el traceback se perdió, porque la regresión sobreescribía su registro.

**Lo arreglado:**
- La puerta repite hasta 3 veces la operación que SQL Server eligió como víctima de un interbloqueo (`base_sql.reintenta_bloqueos`, en `anotar`, `espera_para`, `crear_turno` y `registrar_intento`). Antes le respondía «Error interno» al chofer.
- `banco_e1` (sección 7) lo prueba de dos formas:
  - crear el turno pierde un interbloqueo, se repite y el chofer recibe su turno;
  - si sigue bloqueado después de 3 intentos, responde «Error interno» y no inventa un turno.
- Si la puerta no registra, el banco dice qué respondió.
- Las dos regresiones guardan una copia con fecha del registro cuando algo falla.

## F1 · La recepción y las OC en el cierre (10/11/2026)

Se probaron los seis puntos del pedido del 10/11. Hay dos bancos nuevos y la regresión del cierre queda en verde.

- `banco_cargar_recepcion.py`: 53 comprobaciones.
- `banco_oc.py`: 31 comprobaciones.
- La regresión del cierre (`sh cierre_semanal/regresion.sh`, nueva): 21 bancos y 780 comprobaciones, todo en verde.

### 1. Solo lectura de verdad

La conexión a Recepción (`lector_recepcion.py`) abre con `ApplicationIntent=ReadOnly`. En una instancia sin réplicas eso no basta por sí solo, así que el seguro va en tres capas:

- **El seguro del código** deja pasar solo un SELECT sobre vistas `aud`. Un INSERT o un UPDATE por esa conexión se niega antes de llegar al servidor y queda anotado en `ctl.escritura_negada`, con el motivo. También se niegan: SELECT INTO, dos sentencias, otro esquema, otra base, comentarios y un nombre sin esquema.
- **El servidor.** La sesión toma la identidad de `aud_lector` (`EXECUTE AS USER … WITH COOKIE`). Aunque se salte el seguro con el cursor crudo, el servidor niega el UPDATE y el INSERT («The UPDATE permission was denied…»). Funciona aunque la instancia siga en modo solo Windows.
- **El servidor del ERP.** Con el servidor del ERP en la cadena, se niega a conectar.

**El banco revisa el código.** Lee 29 archivos del cierre (`.py`, `.sql`, `.ps1`, `.json`, `.sh`, sin los bancos) y falla si alguno nombra `rec.`, `turnos.` o `av.`. No hay ninguno.

### 2. La carga

Para estas pruebas, el banco arma en `Recepcion_pruebas` el esquema `p_crec_aud`:

- tablas con la misma forma que las vistas `aud` reales, copiadas de su estructura;
- su propio usuario de lectura;
- el código de producción corre sin cambios contra ese esquema.

Del lado del cierre, todo corre en una transacción que se deshace al final.

- **Ventana más lo abierto:**
  - entra la REC de hace 100 días sin recibir; no entra la de hace 100 días ya ligada;
  - entran el conteo provisional abierto de hace 60 días, la diferencia persistente de hace 70, el ajuste aprobado de hace 60 y la investigación abierta de hace 50;
  - no entran lo ajustado ni lo registrado de entonces;
  - las líneas van con su REC; los turnos, por su estado y su salida.
- **Lo que el cierre tenía abierto y se cerró fuera de la ventana:** la REC de hace 100 días y la diferencia de hace 70 que se cerraron en el servicio se releen por su llave y se ven cerradas.
- **Idempotente:** dos cargas seguidas no insertan, cambian ni borran nada. Las 14 tablas quedan idénticas, `extraccion_id` incluido.
- **Su lote:** hay un lote por vista en `ctl.extraccion` (fuente `RECEPCION`) y cada fila lleva el `extraccion_id` de su vista. `ctl.marca_agua` guarda hasta dónde se leyó cada una.
- **En su lugar:** la REC que pasa a «Recibida» es la misma fila, con el lote nuevo; conserva `cargado_ts` y estrena `actualizado_ts`. Las demás no se tocan.
- **Lo borrado en el origen:** la REC que desapareció y su línea quedan marcadas con `borrado_en_origen_ts`, sin borrarse. Si vuelve, se desmarca.
- **Una vista que no se puede leer:** la carga sigue con las demás, la anota con estado de error en su lote y al final lo dice.

### 3. Las fechas

| Valor en Recepción | En el cierre |
|---|---|
| `2026-12-14 23:30 −04:00` | 14/12 23:30, no pasa al día siguiente |
| `2026-12-15 00:10 −04:00` | 15/12 00:10, no vuelve al día anterior |
| `2026-12-15 03:30 +00:00` (otra zona) | 14/12 23:30: se convierte el instante, no se recorta la zona |
| `2026-12-14T23:30:00-04:00` (texto, turnos) | 14/12 23:30 |
| `entrada_erp_fecha` (date) | no se toca |

`a_local` también acepta `Z`, `-0400` y valores sin zona (se dejan como vienen).

### 4. La R00 de recepción

Fuentes nuevas `RECEPCION` y `FERIADOS` en `salud.py`. Todas avisan y ninguna bloquea:

- **El servicio:** avisa si `/api/v1/salud` no responde o trae alertas, y dice cuáles. El endpoint pide la clave; quedó en el `.env` de la raíz como `RECEPCION_API_CLAVE` (la misma `TURNOS_API_CLAVE`).
- **Las vistas:** avisa si una no se pudo leer en la última carga, si nunca se cargó o si la carga tiene más de `r00.recepcion_minutos` (45).
- **El seguro:** avisa si negó alguna sentencia en 24 h.
- **Los feriados:** avisa si `almacenes.json` o `ctl.calendario_operativo` no cubren los próximos `r00.feriados_dias` (60). Hoy avisan los dos:
  - recepción termina el 31/12/2026 y faltan los de 2027;
  - el calendario del cierre no tiene ningún feriado.
- **Cada lote guarda la última lectura del SIC**, para la guarda de F2:
  - `sic_cierre_ts`: la del cierre, la más vieja de compras y kardex de las dos empresas;
  - `sic_servicio_ts`: la del servicio (`entrada_erp_revisado`).

### 5. Las OC del SIC: tiempos medidos antes de darlas por buenas

`cargar_oc.py --medir` corre cada consulta con un tope de 120 s y no escribe nada. Se midió dos veces el 10/11:

| Consulta | DPE: filas | DPE: segundos | OPT: filas | OPT: segundos |
|---|---|---|---|---|
| Pendientes (Abierta con algo por recibir, por artículo, como el servicio) | 646 | 1.26 / 1.39 | 9 | 1.19 / 1.21 |
| Historial de OC (54 semanas, como `citas.sql_oc`) | 495 | 0.62 / 0.56 | 4 | 0.51 / 0.60 |
| Entradas completas (54 semanas, como `citas.sql_recepciones`) | 819 | 0.38 / 0.32 | 18 | 0.30 / 0.37 |

**Restricciones.** Las consultas cumplen las restricciones del SIC: un SELECT, sin CTE ni `--`, subconsultas en el FROM, fechas `'YYYYMMDD'` y `NOLOCK`. `revisar_sql` lo comprueba antes de mandar cada una. No comparan texto entre bases, así que no llevan `COLLATE`.

**Dentro de `--diario`,** con la caché caliente, las pendientes tardan 0.4 s (DPE) y 0.3 s (OPT).

**Cómo se reparte la carga:**
- **Cada vuelta:** las pendientes.
- **Una vez por día:** el historial, la primera entrada de cada OC y el plazo por proveedor.

### 6. Paridad del P90 con `citas.parametros_desde`

Para los mismos datos, el cierre da el mismo n, P25, mediana, P75, P90 y `con_plazo` que el servicio:
- **Tres proveedores a mano:**
  - A, con historial: P90 9.6, sin la cancelada, la de entrada anterior a la OC ni la de tránsito; con dos entradas cuenta la primera;
  - B, sin la muestra mínima (3 de 5): vigilancia a 15 días;
  - C, con una OC de hace 400 días (fuera del año en los dos) y una pendiente de hace 200 días, que queda fuera de la vigilancia.
- **300 OC al azar:** 15 proveedores, todos iguales.
- **El SIC real de hoy (DPE):** 495 OC y 819 entradas, 19 proveedores iguales.

**Contra `citas.json` del 05/11:** 13 proveedores iguales y 7 distintos. La ventana de un año corrió cinco días (n baja en 1) y GUANGZHOU aparece en el cierre y no en `citas.json`; no confirmé de dónde vienen sus tres OC. Sobre las mismas filas y el mismo día dan igual.

### Lo que se cargó de verdad

- **Recepción:**

  | Vista | Filas |
  |---|---|
  | REC | 5 |
  | Líneas | 12 |
  | Líneas por OC | 12 |
  | Conteos | 9 |
  | Líneas de conteo | 14 |
  | Diferencias | 2 |
  | Turnos | 5 |
  | Avisos | 92 |
  | Movimientos | 1 |
  | Usuarios | 26 |
  | Agenda | 0 |

  La agenda se escribe por primera vez hoy a las 17:00. La segunda carga no cambió ninguna fila.

- **OC:** 992 en `mod.fct_oc`, de ellas 655 pendientes (646 de DPE y 9 de OPT). El plazo quedó para 20 proveedores: 15 con su P90 y 5 con los 15 días.

**Las OC atrasadas, para calibrar en F2:**
- 575 de las 655 pendientes tienen más de 180 días y quedan fuera.
- De las 80 vigiladas, 75 pasan su plazo: 68 por su P90 y 7 por los 15 días.

Con la regla tal cual, casi todo lo vigilado saldría atrasado. Muchas OC quedan «Abierta» con entregas parciales. Hay que mirarlo antes de que la regla avise.

**Tiempos de carga:**

| Carga | Tiempo |
|---|---|
| `cargar_oc.py` completo, primera vez (inserta 992 OC) | 5.4 s |
| `cargar_oc.py` completo, segunda vez (sin cambios) | 5.0 s |
| `cargar_recepcion.py`, 14 vistas | ≈ 0.7 s (0.02 a 0.10 s cada una) |
| `cargar.py --diario` entero, con los dos pasos nuevos (los dos juntos, menos de 2 s) | 67 s |

### La regresión del cierre: lo que estaba en rojo antes de F1

Antes de tocar nada, la regresión del cierre tenía 9 bancos en falla. Ninguna falla venía de F1.

**Las causas:**

1. **Un error real en el pulso de las 18:10.** `dinero.documentos_de_salida` mandaba los R10 de familia («PAR-20260120-SVASOS FOAM», 225 hallazgos) a una columna `bigint`. La consulta reventaba (nvarchar a bigint) y con ella `pulso.py --dia` y `entrega.py`. Las 18:10 salen con código 1 al menos desde el 02/11: sin reporte del día ni PDF. Se corrigió: solo un número puede ser un ajuste de salida. Eso desbloqueó `banco_dinero`, `_entrega`, `_envio`, `_pulso` y `_valor`.
2. **`banco_pareo`.** Las grabaciones del WMS del 28/08 y del 28/09 vivían en una carpeta temporal que ya no existe. Ahora esa paridad no se mide y el banco lo dice («no cuenta como falla»). Se mide de nuevo si se vuelven a grabar.
3. **`banco_conteos_base`.** La instantánea del 06/11 ya no está en la carpeta de Drive, porque el WMS solo guarda las últimas. Ahora usa la copia que el cierre extrajo de esa misma instantánea (`data/stg/wms/<lote>`).
4. **`banco_entrega`.** Esperaba que todo lo extra fuera a «gerencia». Desde el 06/10 el operativo de la semana va a «operación» (`entrega.py`), y el banco ahora lo comprueba así.
5. **`banco_pulso`.** Un R11 de préstamo sin almacén (H42-0019, PRESTAMO-DESECHABLES SM) solo puede salir en «Todos». El reparto por edificio ahora lo descuenta y comprueba que sea R11.
6. **`banco_foto`.** Sumaba los movimientos que la revisión ya marcó como borrados en el origen; la foto real no los suma. Sin ellos cuadran 29 de 30. El otro difiere en 0.0008, redondeo sobre 9,176 movimientos fraccionarios.
7. **`banco_devoluciones` y `banco_foto` (los datos).** El cierre no carga desde el viernes 06/11 a las 18:10, y la R00 lo dice («BLOQUEA ERP»). Se corrió una vez `cargar.py --diario` (67 s) y `reglas.py` de 1 semana (11 s) y de 5 (273 s), sin pulso ni mensajes.

### Queda abierto

- **Las tareas programadas del cierre** no corren desde el viernes 06/11 18:10.
- **Los feriados.** Faltan los de 2027 en `almacenes.json`, y `ctl.calendario_operativo` no tiene ninguno. Pasar los de recepción al calendario del cierre (riesgo 7) cambia los días hábiles de reglas que ya corren: es decisión tuya.
- **`aud.salud` expone la clave `sal` de `turnos.meta`,** la sal de las huellas de IP. Contradice «sin huellas ni hashes». Se arregla filtrándola en la vista, con un script 021 del lado de recepción.
- **La OC atrasada se calibra en F2,** con los números de arriba.

---

## F0 · Recepción: la 020 y `auditoria_cubre` (10/11/2026)

- **`banco_aud`:** 10 comprobaciones nuevas:
  - la confirmación por ausencia y el conduce sin firma en las vistas;
  - la factura repetida en `aud.movimientos`;
  - `aud.agenda` a las 17:00, una vez por día;
  - `conteos.recuento_misma_persona` en `aud.salud`;
  - `auditoria_cubre`, que deja el evento sin avisos.
- **Regresión del servicio** en verde: 1,852 comprobaciones, Node 79 y render. Una falla de una sola vez en `banco_e1` no se repitió.
- **La 020** está aplicada en la base real.
