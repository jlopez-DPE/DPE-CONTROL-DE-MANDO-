# Etapa 3 · Corte 2 · Plan técnico: el servicio de recepción como dueño del proceso

**Estado:** **visto bueno del 16/10/2026**, con las decisiones y ajustes de la sección 0.5. En construcción desde F0. Rama `corte-2`, creada desde `corte-1-1` (V40 @86 en el clon).

Lo leí antes de escribir: E1 (`levantamiento-recepcion.md`: modelo de hojas, estados, los 18 pasos, A3–A13), E1b (`mapa-wms.md`: columnas, lectura del cierre, C1–C5), los planes del corte 1 y 1.1, `resultados-pruebas.md`, el código de `turnos/`, `Turnos_Logica.js`, `Controller_Turnos.js`, `Controller_Logistica.js`, `Controller_Inventario.js` (crear tarea, foto de stock, diferencias, recuento, ajuste), y del cierre `cargar.py` (`cargar_conteos`, `cargar_recepciones_wms`), `reglas.py` (R04) y `regla_r12.py`. Lo que el cierre lee de las hojas está resumido en la sección 4, porque la copia al WMS se diseña a partir de eso.

---

## 0. Las decisiones tomadas, y tres cosas que vi en ellas

Las respeto todas. Tres observaciones para que las tengas presentes al dar el visto bueno (no las reabro; digo lo que implican):

1. **«Hasta RD$ 200 la diferencia se cierra sola».** Si «cerrar» no toca el SIC, el libro queda con la diferencia y nadie la ve: R12 solo mira los conteos `Cerrado con Ajuste`, y un `Finalizado` con renglones distintos de cero pasa de largo. Propongo que la copia al WMS las escriba como `Finalizado` con `MotivoCierre` = «Diferencias menores (n renglones, RD$ x) cerradas sin ajuste» y que el servicio las acumule por master; cuando un master junte RD$ 200 de diferencias menores acumuladas en 30 días, sale al auditor como un evento (`diferencia.menor_acumulada`). Así el umbral ahorra trabajo sin volverse ciego. Si prefieres que se registren en el SIC igual, dímelo y cambio la copia a `Cerrado con Ajuste`.
2. **La mini app dentro de Telegram necesita HTTPS.** Telegram no abre una web app por `http://`. En esta PC se prueba en el navegador con el usuario de prueba y con `initData` firmada de prueba, como dices; los botones del bot en desarrollo llevan el enlace como texto (Telegram tampoco acepta `localhost` en un botón). Nada de esto cambia el código de producción: es el mismo servicio con otra dirección.
3. **Atención del turno: WMS → mini app.** Hoy los encargados atienden en el WMS. Propongo un interruptor por almacén, `atencion_en` = `wms` | `miniapp`, en `almacenes.json`, para pasar un almacén cuando su gente ya esté vinculada; mientras esté en `wms`, la cola del corte 1.1 sigue funcionando. Sin el interruptor, el día del cambio todos tienen que tener Telegram vinculado.

Dos aclaraciones de alcance que asumo:
- **La REC manual del WMS no cambia** (sigue con su hoja impresa, sus recuentos y Logística). Lo único que recibe es el bloqueo de edición sobre las REC que vienen del servicio y la lista de sus REC abiertas hacia el servicio, para descontar lo pendiente de la OC por las dos vías.
- **La carpeta sigue siendo `turnos/`** (código, `.venv`, `.env`, bancos) aunque el servicio pase a llamarse «servicio de recepción». Renombrarla toca `launch.json`, el puente, los bancos y toda la documentación sin aportar nada en este corte; lo hago en el corte 3 si lo quieres.

### 0.5 Visto bueno del 16/10/2026: decisiones y ajustes

**Decisiones:** 0.1 como está propuesto (`Finalizado` + motivo «Diferencias menores…», acumulación por master, `diferencia.menor_acumulada` al auditor a los RD$ 200 en 30 días); 0.3 aprobado (`atencion_en` por almacén); el alcance de arriba; los parámetros de la sección 7 y el catálogo de la 9 como valores iniciales; el resumen diario por n8n (en desarrollo, archivo en `turnos/datos/salida/`).

**Ajustes (ya incorporados en las secciones que siguen):**
1. **Un solo receptor de Telegram: el servicio.** Comandos y `callback_query` entran por `getUpdates` en desarrollo y por un webhook propio del servicio en producción. **n8n solo envía**: el flujo no lleva `Telegram Trigger` ni llama a `/api/v1/avisos/<id>/accion`; los botones los procesa el bot del servicio.
2. **Recordatorios y escalamientos en el servicio**, una sola lógica con `avisos.json`. El despachador tiene dos salidas con la misma interfaz: directo a Telegram (desarrollo) o a n8n (producción), que solo entrega por el canal que toque (Telegram o correo) y **devuelve el ID del mensaje**. El flujo de n8n queda: `Webhook → validar token → enviar (Telegram o correo) → responder con el ID`, sin `Wait` ni consultas de «atendido». Editar un mensaje («Lo tomó Pedro») es un paquete `editar`.
3. **Las funciones de recepción viven en el servicio.** No se agrega `AUDITOR` a la columna Rol del WMS (un solo valor por persona; un valor nuevo puede tocar sus pantallas). El WMS da el rol base y los almacenes; el servicio tiene `id.funcion` (`usuario_id`, `funcion` ∈ {`auditor`, `aprobador_ajustes`, `compras`, `contabilidad`}, `almacenes`, `asignada_por`, `asignada_en`, `activa`), que maneja un ADMIN en `/app/vinculos`. Destinatarios = rol + función + almacén + vínculo activo.
4. **Capacidad.** SQL Server Express tiene un tope de 10 GB por base: se mide cuánto pesan las fotos en la base y se anota en `estado-del-proyecto.md`; la retención de 30 días se queda.
5. **`FechaCierre` en `Cerrado con Ajuste`.** El banco del cierre comprueba que R12 da el mismo veredicto que hoy con esa columna llena.

**Lo que hace el usuario, avisado en el momento:** bot de prueba con @BotFather y `TURNOS_BOT_TOKEN` en `turnos/.env`, más el `username`; credenciales de solo lectura del SIC en `turnos/.env`; vincular su Telegram y conseguir uno segundo para el alias. **Autorizado:** crear `Recepcion` y `Recepcion_pruebas` en `localhost\SQLEXPRESS` con su sesión, nivel 120; instalar `pyodbc` en `turnos/.venv`.

---

## 1. Arquitectura del servicio de recepción

```
                 Telegram (api.telegram.org)
                    ▲ long polling (dev)        ▲ sendMessage / editMessage
                    │ webhook (prod)            │
     ┌──────────────┴───────┐        ┌──────────┴─────────────────────────────────┐
     │ bot.py               │        │ despachador: programa recordatorios y       │
     │ único receptor:      │        │ escalamientos (avisos.json); dos salidas:   │
     │ comandos y botones   │        │ Telegram directo (dev) · n8n (prod), que    │
     │                      │        │ solo entrega y devuelve el ID del mensaje   │
     └──────────┬───────────┘        └──────────▲─────────────────────────────────┘
                │ acciones (módulo, mismo proceso)         │ eventos nuevos            flujo n8n versionado: turnos/n8n/avisos_recepcion.json
     ┌──────────▼────────────────────────────────────────┴─────────┐
     │ servicio.py (Flask + Waitress, :8080)                         │
     │  /t/<puerta>        página del chofer (corte 1 y 1.1)         │
     │  /app/…             mini app (atención, conteos, diferencias, │
     │                     llegada) · sesión por initData o por PC   │
     │  /api/v1/…          WMS (sincronizar, eventos, usuarios),      │
     │                     puente DRIVE; en prod, el webhook propio   │
     │                     de Telegram (/api/v1/telegram/<secreto>)   │
     │  reglas: recepcion.py · conteos.py · diferencias.py · eventos.py│
     │  identidad.py · sic_lectura.py (pyodbc, solo SELECT)           │
     │  copia_wms.py (qué viaja al WMS y en qué columna)              │
     └──────────────┬───────────────────────────────────────────────┘
                    │ pyodbc, Windows auth
     ┌──────────────▼───────────────┐      ┌──────────────────────────┐
     │ SQL Server (SQLEXPRESS)      │      │ SIC (solo lectura)       │
     │ base Recepcion, compat 120   │      │ OC, productos, stock,    │
     │ esquemas turnos·rec·id·av·   │      │ costo, proveedores, RNC  │
     │ copia·bit (bitácora)         │      └──────────────────────────┘
     └──────────────────────────────┘
                    ▲ cada minuto: POST /sincronizar  (HTTP)  ó  carpeta puente (DRIVE, solo clon)
     ┌──────────────┴───────────────────────────────────────────────┐
     │ WMS (Apps Script): turnosRecoger aplica las «copias»:        │
     │ WMS_Conteos_Header / Detalle / Logistica_Historial /         │
     │ WMS_Recepcion_Llegada; pantallas en solo lectura;            │
     │ publica WMS_Usuarios (sin contraseña) y sus REC manuales     │
     └──────────────────────────────────────────────────────────────┘
```

**Procesos.** Un solo programa, `turnos/correr.py`, arranca cuatro hilos; con `--solo web|bot|despachador|tareas` corre uno solo (en producción podrán ser cuatro servicios de Windows con el mismo código):

| Hilo | Qué hace | Cadencia |
|---|---|---|
| `web` | Waitress sirviendo `servicio.py` | permanente |
| `bot` | **el único receptor de Telegram:** `getUpdates` con espera larga (25 s) en desarrollo, webhook propio (`POST /api/v1/telegram/<secreto>`) en producción; comandos `/start`, `/vincular <código>`, `/pendientes`, `/pc`; botones (`callback_query`) → acciones del servicio; `answerCallbackQuery` siempre | permanente |
| `despachador` | lee `av.aviso` pendientes y los entrega por una de dos salidas con la misma interfaz: Telegram directo (desarrollo) o n8n (producción, que solo entrega y devuelve el ID del mensaje). **Los recordatorios y escalamientos los decide él**, con `avisos.json`. Reintentos con espera creciente (10 s, 1, 5, 15 min) | cada 5 s |
| `tareas` | recalibración (lunes 06:00 y al arrancar si pasaron 7 días), retención de fotos, cierre de códigos y sesiones vencidos, vencimientos de investigaciones (aviso), resumen diario (18:30) | cada minuto |

**Cómo arranca en esta PC.** `preview_start` con la configuración `turnos` de `.claude/launch.json` (igual que hoy) levanta `correr.py` con los cuatro hilos; el puente DRIVE sigue en su pestaña del Terminal mientras el clon use DRIVE. Al arrancar, `correr.py` comprueba la base (`SELECT 1` y la versión del esquema en `bit.version`) y, si falta algo, lo dice y no arranca el web: no hay modo SQLite de respaldo.

**Dónde viven las reglas.** En `recepcion.py`, `conteos.py` y `diferencias.py`, como funciones puras sobre objetos (igual que `estimador.py`): entran el estado y la acción, salen el nuevo estado, los eventos y los cambios a copiar. El repositorio (`repositorio.py`) las persiste. El bot, la mini app y el WMS son tres entradas a las mismas funciones; ninguna regla vive en una plantilla ni en n8n.

**Librerías nuevas, en el `.venv` de `turnos/`:** `pyodbc` (SQL Server; es la misma que usa el cierre). Nada más: Telegram se habla con `urllib` (como `notificar.py`), la firma de `initData` es HMAC de la biblioteca estándar, las plantillas siguen en Jinja2 (Flask). Dímelo antes de que la instale.

---

## 2. Modelo de datos en SQL Server

**Base:** `Recepcion`, en `localhost\SQLEXPRESS` (SQL Server 2025 Express, 17.0.1000.7; tu usuario de Windows es `sysadmin`, lo comprobé con una consulta), **nivel de compatibilidad 120**. En 120 no hay funciones JSON, `STRING_AGG` ni `CREATE OR ALTER`: los JSON se guardan como `nvarchar(max)` y se interpretan en Python; los scripts de esquema son `IF OBJECT_ID(…) IS NULL CREATE …`; los ID se numeran con `SEQUENCE` (existe desde 2012). Las fechas van en `datetimeoffset(0)` (el servicio ya trabaja en UTC−4 explícito).

**Scripts:** `turnos/sql/000_crear_base.sql` (la base y el nivel 120; lo corres tú o `preparar_base.py` con tu sesión), `001_esquema.sql` … `0NN_*.sql` idempotentes, aplicados por `preparar_base.py`, que anota cada uno en `bit.version`. En producción se repite el mismo camino sobre la instancia que decidas.

### 2.1 Esquemas y tablas

**`turnos`** — lo que hoy está en SQLite, tabla por tabla, con los mismos nombres de columna: `puertas`, `contadores`, `turnos` (36 columnas más `rec_id` hacia `rec.recepcion`), `fotos` (`datos varbinary(max)`), `eventos` (los del WMS), `cambios`, `intentos`, `intentos_turno`, `pantallas`, `proveedores_almacen`, `aperturas_reales`, `meta`. Lo que en SQLite era `INSERT … ON CONFLICT` pasa a `MERGE` o a `UPDATE`+`INSERT` dentro de una transacción; `BEGIN IMMEDIATE` pasa a `UPDLOCK, HOLDLOCK` sobre la fila.

**`rec`** — el proceso:

| Tabla | Clave | Columnas principales |
|---|---|---|
| `recepcion` | `rec_id` (`REC-yyyyMMdd-HHmm-NNN`) | `turno_id`, `almacen`, `proveedor_id`, `proveedor_nombre`, `proveedor_rnc`, `factura` (documento), `clave_factura` (única entre no canceladas: índice filtrado), `estado`, `creada_en`, `creada_por` (UsuarioID del WMS), `encargado_id`, `referencia` («REC - nombre - dd/MM»), `placa`, `chofer`, `hora_llegada`, `hora_salida`, `salida_origen`, `wms_uid`, `cerrada_en` |
| `linea` | `linea_id` (uuid) | `rec_id`, `master_id`, `descripcion`, `umb`, `esperado` (suma por OC), `vino` (bit), `no_esperado` (bit), `autorizacion_no_esperado` (`pendiente`/`autorizado`/`rechazado`, `por`, `en`), `recibido` (conteo de llegada), `averiado`, `foto_averia_id`, `comentario` |
| `linea_oc` | (`linea_id`, `orden`) | `fecha_oc`, `pendiente_sic`, `reservado_otras_rec`, `esperado` (lo asignado a esta OC, de la más vieja a la más nueva), `recibido` (igual, al contar la llegada) |
| `conteo` | `conteo_id` (`REC-…` para el de existencia, `RCT-yyyyMMdd-HHmm-NNN` para recuentos; el de llegada no tiene ID propio: vive en `recepcion`) | `rec_id`, `tipo` (`existencia` / `recuento`), `numero` (1 = existencia, 2 = primer recuento…: **aquí vive el contador**), `padre_id`, `estado`, `asignado_a`, `tomado_en`, `iniciado_en`, `finalizado_en`, `cerrado_en`, `motivo_cierre`, `referencia_sic`, `cerrado_por` |
| `conteo_linea` | (`conteo_id`, `master_id`) | `stock_foto`, `costo_foto`, `foto_en`, `contado_master`, `contado_presentaciones` (JSON `[{articulo_id, factor, cantidad}]`), `fisico_total`, `diferencia`, `impacto_rd`, `contado_por`, `contado_en`, `estado_linea` (`sin_contar`/`contada`/`menor`/`a_recontar`/`persistente`/`ajuste`/`investigacion`/`cerrada`) |
| `diferencia` | `dif_id` | `rec_id`, `master_id`, `conteo_id` (el último que la midió), `cantidad`, `impacto_rd`, `motivo_id`, `motivo_texto`, `salida` (`ajuste`/`investigacion`), `estado`, `decidida_por`, `decidida_en` |
| `ajuste` | `ajuste_id` | `dif_id`, `monto_rd`, `requiere_gerencia` (bit, > 5,000), `aprobado_por`, `aprobado_en`, `rechazado_motivo`, `referencia_sic` (obligatoria para cerrar), `registrado_en` |
| `investigacion` | `inv_id` | `dif_id`, `auditor_id`, `abierta_en`, `vence_en` (3 días hábiles, `siguiente_dia_habil` del estimador), `cerrada_en`, `hallazgo`, `accion` |
| `entrega` | `rec_id` | `tipo` (`completa`/`incompleta`/`sobrante`), `foto_conduce_id`, `nota`, `decision_compras`, `decidido_por`, `decidido_en` |
| `foto` | `foto_id` | `rec_id`, `uso` (`factura`/`stock`/`averia`/`conduce`/`otro`), `linea_id`, `tipo`, `bytes`, `sha256`, `datos varbinary(max)`, `subida_por`, `subida_en`, `url_wms` (cuando el WMS la bajó a Drive) |
| `motivo_diferencia` | `motivo_id` | catálogo (sección 9), `activo`, `exige_investigacion` |
| `secuencia_id` | (`prefijo`, `minuto`) | `ultimo` — para `REC-`/`RCT-` únicos |
| `rec_wms_abierta` | (`conteo_id`) | copia de las REC **manuales** del WMS no exportadas (lo que hoy entra a `turnosCalcularPendiente`): `almacen`, `estado`, `lineas` JSON; la manda el WMS en cada sincronización |

**`id`** — identidad: `usuario_wms` (copia sin contraseña: `usuario_id`, `nombre`, `almacenes`, `rol`, `activo`, `correo`, `copiado_en`), `funcion` (`usuario_id`, `funcion` ∈ {`auditor`, `aprobador_ajustes`, `compras`, `contabilidad`}, `almacenes`, `asignada_por`, `asignada_en`, `activa`; la maneja un ADMIN en `/app/vinculos`), `vinculo` (`usuario_id`, `telegram_id`, `telegram_nombre`, `vinculado_en`, `desactivado_en`, `desactivado_por`), `codigo_vinculacion` (`codigo`, `usuario_id`, `creado_por`, `vence_en`, `usado_en`), `sesion_pc` (`token_hash`, `usuario_id`, `creada_en`, `vence_en`, `usada_en`, `ip`), `sesion_app` (`sesion_id`, `usuario_id`, `origen` (`telegram`/`pc`/`dev`), `creada_en`, `vence_en`).

**`av`** — avisos: `evento` (`evento_id` uuid, `tipo`, `entidad`, `entidad_id`, `almacen`, `datos` JSON, `creado_en`, `atendido_en`, `atendido_por`), `aviso` (`aviso_id`, `evento_id`, `destinatario_id`, `canal` (`telegram`/`correo`), `clase` (`aviso`/`recordatorio`/`escalamiento`/`edicion`), `estado` (`pendiente`/`enviado`/`fallido`/`cancelado`), `intentos`, `proximo_intento`, `programado_para` (los recordatorios y escalamientos nacen programados por el servicio), `mensaje_id` (el que devuelve Telegram o n8n, para editarlo), `enviado_en`).

**Tiempos en `turnos.*`:** las columnas de fecha y hora de las tablas migradas se conservan como texto ISO (`nvarchar(25)`, `+/-04:00`), igual que en SQLite, porque el código y la página del chofer recortan y comparan esos textos; los esquemas nuevos (`rec`, `id`, `av`, `copia`, `bit`) usan `datetimeoffset(0)`.

**`copia`** — hacia el WMS: `cambio` (`seq` IDENTITY, `tipo`, `rec_id`, `conteo_id`, `datos` JSON, `creado_en`, `aplicado_en`, `aplicado_por` = `wms`/`drive`), con un índice por `aplicado_en IS NULL`. Es el equivalente de `turnos.cambios` para la REC.

**`bit`** — bitácora de solo agregar: `movimiento` (`mov_id` IDENTITY, `ts`, `entidad`, `entidad_id`, `accion`, `de_estado`, `a_estado`, `actor_id`, `actor_origen` (`miniapp`/`bot`/`wms`/`sistema`/`n8n`), `datos` JSON). Un disparador `INSTEAD OF UPDATE, DELETE` lanza error: nadie la corrige, ni el servicio. También `version` (scripts aplicados) y `error` (fallos del despachador y de la copia, con su reintento).

### 2.2 Migración desde SQLite

`turnos/migrar_sqlite.py`: lee `turnos/datos/turnos.sqlite`, vuelca tabla por tabla a `turnos.*` dentro de una transacción, compara cuentas y sumas (turnos, fotos y sus bytes, eventos, cambios) y escribe `migracion.md`. Se corre una vez con el servicio apagado; el SQLite queda como respaldo y `TURNOS_DB` deja de usarse. El banco `banco_migracion.py` migra una base sintética y comprueba que `Almacen` devuelve lo mismo antes y después (la clase conserva su interfaz: `cola`, `evento`, `sincronizar_cola`…, con `repositorio.py` detrás).

---

## 3. Estados

### 3.1 La recepción (`rec.recepcion.estado`)

```
Creada ──► Existencia pendiente ──► Existencia en curso ──┬──► Existencia cerrada ──► Llegada en curso ──► Recibida
 (REC)      (bot: «Tomar»)          (foto SIC tomada)     │        (sin diferencia,        (conteo ciego)    completa | incompleta | con sobrante
                                                           │         o diferencias
                                                           └──► Existencia con diferencia ──► (recuento / ajuste / investigación) ──► Existencia cerrada
Cualquiera ──► Cancelada (ADMIN, con motivo)                                          «Nada de esto frena la recepción»: la llegada se
                                                                                      habilita cuando el conteo de existencia está Finalizado
                                                                                      o Cerrado, aunque la diferencia siga en investigación.
```

El bloqueo (etapa 5) es exactamente: `Llegada en curso` exige que el conteo de existencia (`numero` 1 y sus recuentos) esté en `Finalizado`, `Cerrado con ajuste` o `En investigación`; no exige que la investigación esté resuelta ni que el ajuste esté registrado.

### 3.2 El conteo (`rec.conteo.estado`), vale para existencia y recuento

| De → A | Quién | Cómo |
|---|---|---|
| (nace) → `Por tomar` | Servicio, al crear la REC (existencia) o al pedir recuento | evento `conteo.asignar` al equipo del almacén |
| `Por tomar` → `Tomado` | El primero del equipo que toca «Tomar» | bot o mini app; con bloqueo de fila: el segundo recibe «ya lo tomó X» |
| `Tomado` → `Por tomar` | Quien lo tomó («Soltar») o ADMIN | |
| `Tomado` → `Iniciado` | Quien lo tomó, «Iniciar conteo» | **aquí se toma la foto de stock y costo del SIC**, una sola vez por conteo |
| `Iniciado` → `Finalizado` | Quien lo tomó, «Finalizar» | todas las líneas contadas; cada línea con \|dif\| × costo ≤ 200 se marca `menor` y se cierra |
| `Finalizado` (con líneas > 200) → `Con diferencia` | Servicio | nace el recuento `numero + 1` solo con esas líneas, `Por tomar` para **otra persona** (el servicio no deja que lo tome el mismo usuario) |
| `Con diferencia` → `Recontado` | Servicio, al finalizar el hijo | el padre queda cerrado; la verdad es el hijo (como `reemplazado_por` del cierre) |
| hijo `Finalizado` con diferencia persistente → `Cerrado con ajuste` o `En investigación` | Encargado (motivo obligatorio) | ver 3.3 |
| `Cerrado con ajuste` → `Cerrado` | Servicio, al registrar la referencia del SIC | copia: `ReferenciaERP_Cierre` |
| `En investigación` → `Cerrado` | Auditor, al cerrar la investigación | |
| cualquiera → `Cancelado` | ADMIN | motivo obligatorio |

El conteo de **llegada** no es un `rec.conteo`: es la captura de `linea.recibido` y `linea.averiado` por el encargado con la REC en `Llegada en curso`; termina con «Confirmar recibido» → `Recibida` (y `entrega.tipo`).

### 3.3 La diferencia por línea (`rec.diferencia.estado`)

```
Persistente ─┬─► Ajuste propuesto ──┬─► Ajuste aprobado (≤ 5,000: el encargado; > 5,000: gerencia, botón) ──► Ajustada (con referencia del SIC)
             │                      └─► Ajuste rechazado ──► vuelve a Persistente (otra salida)
             └─► En investigación (auditor, 3 días hábiles) ──┬─► Investigada (hallazgo + acción: ajuste, traslado, nada)
                                                              └─► Vencida (aviso al auditor y a gerencia; sigue abierta)
Menor (≤ 200) ──► Cerrada sola (acumulada por master para el auditor, sección 0.1)
```

Reglas fijas: el motivo sale del catálogo (sección 9) y es obligatorio antes de elegir la salida; un ajuste no se cierra sin `referencia_sic`; la persona del recuento es distinta de la del conteo (`contado_por`), y en desarrollo un parámetro lo relaja con aviso en pantalla.

### 3.4 El turno

Igual que en el corte 1.1 (`espera → atencion → atendido`, `me voy`, `salida`), con un cambio: cuando el almacén está en `atencion_en = miniapp`, la transición `espera → atencion` la hace el servicio al tocar «Atender» en la mini app, y el WMS la recibe por la copia (hoy es al revés).

---

## 4. Contrato de la copia al WMS

### 4.1 Lo que el cierre lee hoy de las hojas (lo que la copia tiene que respetar)

| Hoja · columna | Quién lo lee | Para qué |
|---|---|---|
| Header: `ConteoID`, `FechaCreacion`, `TipoOrigen` (`Recepcion`/`Recuento`), `AlmacenID`, `Estado`, `FechaCierre`, `ConteoPadreID`, `ReferenciaOrigen` (`REC - <proveedor> - dd/MM`: el proveedor sale de partirla), `Estado_Logistica`, `Transporte_Datos` (`placa`, `chofer`, `docs[]`, `fotos[]`), `EntradaERP_Datos` | `cargar_conteos`, `cargar_recepciones_wms`, R12 (`raiz_del_conteo` por `ConteoPadreID`; `Cerrado con Ajuste` + `FechaCierre`), R04 | origen (recepción/conteo), cadena de recuentos, estado, proveedor, transporte, entradas tecleadas |
| Detalle: `DetalleID`, `ConteoID`, `ArticuloID` (master con `'`), `Cantidad_Esperada`, `Stock_Snapshot`, `Costo_Snapshot`, `Conteo_Unidades` (vacío = no contado), `Conteo_Cajas`, `Total_Convertido`, `Diferencia`, `Cantidad_Averiada`, `Cantidad_Recibida_Logistica` (vacío = Logística no confirmó), `Metadata_Ordenes` (`[{orden}]`; una clave `cantidad` extra se ignora) | ídem; R12 usa `Diferencia`, `Costo_Snapshot`, `Comentario_Linea` | contado, teórico, físico, diferencia, recibido, OC |
| `WMS_Logistica_Historial` | nadie en el cierre; `getReporteRecepcionProveedor` en el WMS | historial de Logística |
| `WMS_Recepcion_Llegada` | declarada `OPCIONAL` en el cierre; la cola y Logística del WMS | el turno |
| **No se leen:** `HoraLlegada` (col L), `HoraSalida` (M), `ReferenciaERP_Cierre` (K) en el cierre; L es a la vez el contador de recuentos del WMS | — | el servicio **nunca escribe L**; el contador vive en `rec.conteo.numero` |

Columnas nuevas solo **al final** y con encabezado (E1b, sección 5): la copia no agrega ninguna en este corte.

### 4.2 Qué viaja y cuándo

El servicio no escribe en el libro: deja **cambios** en `copia.cambio` y el WMS los aplica en su recogida de cada minuto (`turnosRecoger`), por HTTP o por el puente DRIVE (`copias/<seq>.json`), con el mismo cursor y el mismo acuse (`aplicadoCambio`) que hoy tienen los `cambios` de turnos. Cada cambio es idempotente: trae `rec_id`/`conteo_id` y los valores completos de las celdas que toca; aplicarlo dos veces deja lo mismo.

| Cambio | Cuándo nace | Qué escribe el WMS |
|---|---|---|
| `rec.crear` | al crear la REC en la atención | Header: fila nueva con `ConteoID` = `rec_id`, `FechaCreacion`, `TipoOrigen=Recepcion`, `ReferenciaOrigen`, `AlmacenID`, `Estado=Abierto`, `UsuarioAsignado` = UsuarioID del encargado, `Prioridad=Alta`, `Transporte_Datos` = `{placa, chofer, docs:[factura], fotos:[], turno, llegada, placa_motivo}`. Detalle: una fila por línea con `DetalleID` = `linea_id`, `ArticuloID` = `'`+master, `Descripcion`, `UMB_Principal`, `Cantidad_Esperada`, `Factor_Caja=1`, `Metadata_Ordenes` = `[{orden, cantidad}]`, `Comentario_Linea` = «No esperado – pendiente de autorización de Compras» o «No vino» (las no marcadas se copian con esperado 0 y ese comentario, para que no desaparezcan) |
| `rec.fotos` | cuando el WMS termina de bajar las fotos (ya existe en la recogida) | `Transporte_Datos.fotos` += URL de Drive; el WMS sube la foto a Drive como hoy y devuelve `url_wms` |
| `conteo.foto_sic` | al «Iniciar conteo» | Detalle: `Stock_Snapshot`, `Costo_Snapshot` de cada línea; Header: `Estado=Conteo Iniciado` |
| `conteo.capturado` | al «Finalizar» (una sola vez, no por tecleo) | Detalle: `Conteo_Unidades`, `Total_Convertido`, `Diferencia`; Header: `Estado=Finalizado` + `FechaCierre` (sin diferencias > 200) o `Estado=Cerrado` + `MotivoCierre` «Reenvío n/3: <motivo>» (con recuento) |
| `rct.crear` | al nacer un recuento | Header: fila `RCT-…` con `TipoOrigen=Recuento`, `ReferenciaOrigen` «Recuento de <padre>», `ConteoPadreID`, `Estado=Abierto`; Detalle: solo las líneas recontadas, esperado 0 |
| `conteo.cerrado_ajuste` | al elegir «ajuste» (aprobado) | Header del conteo que midió la diferencia: `Estado=Cerrado con Ajuste`, `FechaCierre` (hoy el WMS no la pone; el cierre la usa si está: la ponemos), `MotivoCierre` = motivo del catálogo |
| `conteo.referencia_sic` | al registrar la referencia | Header: `ReferenciaERP_Cierre` |
| `conteo.investigacion` | al elegir «investigación» | Header: `Estado=Cerrado con Ajuste`? **No.** `Estado=Finalizado`, `MotivoCierre` = «En investigación (auditor X, vence dd/mm): <motivo>»; al cerrar la investigación con ajuste, nace `conteo.cerrado_ajuste` sobre el mismo conteo. Así R12 no la cuenta como ajuste hasta que lo sea |
| `rec.llegada` | al «Confirmar recibido» | Detalle: `Cantidad_Recibida_Logistica` (Q) y `Cantidad_Averiada` (K) por línea; Header: `HoraLlegada` **no**; `Transporte_Datos` sin cambios; Historial: una fila con las 16 columnas de hoy (usuario = nombre del encargado, totales, URL de fotos) |
| `rec.entrega` | incompleta o sobrante | Header: `MotivoCierre` no se toca; `Transporte_Datos.docs` += «conduce»; Historial: fila con la nota; el detalle ya trae recibido < esperado o la línea sobrante |
| `rec.salida` | ya existe (corte 1.1) | `HoraSalida` (M) + historial |
| `rec.cancelar` | ADMIN cancela | Header: `Estado=Cancelado`, `FechaCierre`, `MotivoCierre` |
| `turno.*` | los de hoy | `WMS_Recepcion_Llegada` |

**Las pantallas del WMS** reciben todo esto en solo lectura: `guardarAvanceConteo`, `registrarImpresionConteo`, `cerrarConRecuento`, `cerrarConAjuste`, `guardarReferenciaSIC` y la parte de almacén de `guardarLogisticaAlmacen` rechazan una REC o un RCT cuya raíz sea del servicio («Esta recepción la lleva el servicio: ábrala en la mini app»), y «Mis tareas», Ejecución y Logística muestran la insignia «Servicio». La raíz se conoce como hoy: `_turnosDeRECs_()` más la cadena `ConteoPadreID`. **Compras conserva su parte:** `cerrarConciliacionCompras` (P y Q `Exportado ERP`) sigue en el WMS hasta el corte 3.

### 4.3 Quién es dueño de cada columna

| Columna | Dueño cuando la REC viene del servicio | Dueño en una REC manual |
|---|---|---|
| Header A–H (identidad, estado operativo) | servicio | WMS |
| I `FechaCierre`, J `MotivoCierre`, K `ReferenciaERP_Cierre` | servicio | WMS |
| L `HoraLlegada` | **nadie** (queda vacía) | Logística / contador de recuentos |
| M `HoraSalida`, N `Transporte_Datos` (menos `fotos`, que agrega el WMS al subirlas) | servicio | Logística |
| O `ConteoPadreID` | servicio | WMS |
| P `EntradaERP_Datos`, Q `Estado_Logistica` | **Compras en el WMS** (corte 3 lo mueve) | Compras |
| Detalle A–H, J, L–P | servicio | WMS |
| Detalle K `Cantidad_Averiada`, Q `Cantidad_Recibida_Logistica` | servicio (conteo de llegada) | Logística |
| `WMS_Logistica_Historial` | se agregan filas desde la copia; nadie edita | Logística |

### 4.4 ID de REC y RCT

Mismo formato que hoy, para que nada del WMS ni del cierre distinga el origen por la forma: `REC-yyyyMMdd-HHmm-NNN` y `RCT-yyyyMMdd-HHmm-NNN`. La diferencia: `NNN` sale de `rec.secuencia_id` por prefijo y minuto (001, 002, …), dentro de la transacción que crea la fila; el `rec_id` es clave primaria. No hay azar ni colisiones; si el minuto llegara a 999 se usa el minuto siguiente. El `DetalleID` es el `linea_id` (uuid), así el cierre versiona por el mismo ID que el servicio.

### 4.5 Las dos vías y lo pendiente de la OC

`pendiente(OC, master)` = (cantidad + oferta − recibido − oferta recibida) del SIC × factor, menos lo reservado por **REC abiertas de las dos vías**: las del servicio (`rec.linea_oc.esperado`, o `recibido` si ya se contó la llegada) y las manuales del WMS (`rec.rec_wms_abierta`, que el WMS manda en cada sincronización con la misma forma que hoy consume `turnosCalcularPendiente`). La función pasa a Python (`recepcion.pendiente_por_oc`) con paridad probada contra la JS actual sobre los mismos casos del banco de `Turnos_Logica`.

---

## 5. Identidad

**Usuarios.** El WMS publica cada 15 minutos `WMS_Usuarios` sin la columna de contraseña (`POST /api/v1/usuarios`, en el disparador que hoy publica proveedores; los proveedores pasan a leerse del SIC desde el servicio, sección 8). El servicio guarda la copia en `id.usuario_wms` y no la edita. Un usuario que llega con `Activo = FALSE` pierde el acceso en la siguiente copia.

**Roles y funciones por almacén.** El WMS da el **rol base** (columna E: `ADMIN`, `ALMACEN`, `COMPRAS`, y los que ya existen en su código, `GERENCIA` y `FINANZAS`) y los **almacenes**; el servicio agrega las **funciones de recepción** en `id.funcion`, que un ADMIN asigna en `/app/vinculos` (ajuste 3 del visto bueno: no se agregan valores a la columna Rol del WMS). Los destinatarios de cada evento salen de rol + función + almacén + vínculo activo.

| Rol base (WMS) o función (servicio) | Puede |
|---|---|
| `ALMACEN` (en sus almacenes) | atender turnos, tomar y hacer conteos y recuentos, decidir ajustes ≤ RD$ 5,000, contar la llegada, marcar incompleta/sobrante |
| `ADMIN` | todo, en todos los almacenes; cancelar; asignar funciones y vínculos |
| función `compras` (y rol `COMPRAS`) | autorizar no esperados, decidir sobrantes, ver todo; recibe avisos de incompletas |
| función `aprobador_ajustes` (y rol `GERENCIA`) | aprobar ajustes > RD$ 5,000; recibe escalamientos |
| función `auditor` | llevar investigaciones; recibe diferencias menores acumuladas y vencimientos |
| función `contabilidad` (y rol `FINANZAS`) | resumen diario; en el corte 3, el cierre del caso |

Una función puede limitarse a ciertos almacenes (`almacenes`) o valer para todos (vacío). Si el usuario pierde el vínculo o queda inactivo en el WMS, sus funciones dejan de contar aunque sigan `activa`.

**Vinculación.** En una página del servicio solo para `ADMIN` (`/app/vinculos`, desde la PC), se genera un código de 6 dígitos para un usuario (vence en 15 minutos, un solo uso). La persona abre el bot y manda `/vincular 483921` (o toca el enlace `t.me/<bot>?start=v_483921`). El servicio une `telegram_id` ↔ `usuario_id` y avisa al ADMIN. «Desvincular» en esa misma página corta el acceso; también lo corta el `Activo = FALSE` del WMS. Un Telegram solo puede estar unido a un usuario y viceversa.

**Verificación de `initData`** (`identidad.verificar_init_data`): se ordenan los pares menos `hash`, se firma con `HMAC_SHA256(clave = HMAC_SHA256("WebAppData", token_del_bot), data_check_string)` y se compara en tiempo constante; `auth_date` no mayor a 24 h; el `user.id` tiene que tener vínculo activo. El token del bot vive en `.env` (`TURNOS_BOT_TOKEN`); el banco firma datos de prueba con un token de prueba y comprueba aceptación, rechazo por firma, por fecha y por usuario sin vínculo.

**Acceso desde la PC.** `/pc` en el bot (o el botón «Continuar en la PC» de cualquier aviso) crea un enlace `http://<servicio>/app/pc/<token>` de un solo uso, 10 minutos; al abrirlo nace una sesión de 12 horas (cookie `HttpOnly`, firmada con `TURNOS_SECRETO`). **Usuario de prueba:** `TURNOS_DEV_USUARIO=<UsuarioID>` abre sesión en `/app/dev` solo si la petición llega por `127.0.0.1`; en cualquier otra dirección responde 404, y el arranque lo advierte en el registro.

**La mini app no guarda datos en el teléfono:** sin `localStorage` ni caché; la sesión es la `initData` en cada petición (cabecera `X-Init-Data`) o la cookie de PC. Las fotos van directo al servicio desde el `<input type=file capture>`, achicadas en el navegador como hoy en la página del chofer.

---

## 6. Pantallas de la mini app y mensajes del bot

Misma base que `turno.html`: una sola página por tarea, botones grandes, sin menús. Las pantallas (`/app/…`):

**Inicio (`/app`):** «Mis pendientes» del usuario en sus almacenes: turnos por atender, conteos por tomar o en curso, diferencias por decidir, llegadas por contar, autorizaciones (Compras), aprobaciones (gerencia), investigaciones (auditor).

**Atención (`/app/turno/<id>`):**
```
Turno 3 · 101 · 10:42 · placa A123456 · Juan P.
Dijo venir de: PLASTIFAR SA            [Confirmar proveedor] [Cambiar]
Factura 90541310   [📷 foto de la factura: 1]  [+ foto]
─ Productos pendientes de PLASTIFAR (3 OC de los últimos 10 días) ─
☑ VASO 7 OZ          pend. 120 CAJAS     ☐ TAPA 7 OZ   pend. 40
☑ PLATO 9"           pend. 60            ☐ CUBIERTO    pend. 10
[Buscar producto no esperado…] (desde 3 letras)
[Crear REC]      Lo no marcado queda como «no vino».
```
Al crear: «REC-20261020-1043-001 creada. Conteo de existencia avisado al equipo del 101.» La factura repetida (RNC + documento) sale antes de crear, con el turno y la REC donde ya está.

**Conteo de existencia / recuento (`/app/conteo/<id>`):**
```
Conteo de existencia · REC-…-001 · PLASTIFAR · 101      [Iniciar conteo]  ← toma la foto del SIC
VASO 7 OZ  (master 1651)                  contado: [   ] CAJAS
  presentaciones: PAQUETE ×12 [  ]  UNIDAD ×1 [  ]      total convertido: 0
PLATO 9"                                   contado: [   ]
… (sin cantidades esperadas ni stock: a ciegas)
[Finalizar conteo]
```
Al finalizar: «2 renglones con diferencia mayor a RD$ 200. Recuento asignado al equipo (otra persona). 1 diferencia menor cerrada.» El recuento muestra solo esas líneas, también a ciegas.

**Diferencia (`/app/diferencia/<id>`), después del recuento:**
```
VASO 7 OZ · físico 118 · sistema 120 · −2 CAJAS · RD$ 1,240
Motivo: [▼ lista]  (obligatorio)
( ) Ajuste  → referencia del SIC: [        ]   (≤ 5,000: usted decide; > 5,000: pide aprobación a gerencia)
( ) Investigación → auditor: Carla M. · vence 23/10
[Guardar]
```

**Llegada (`/app/llegada/<rec>`):** habilitada cuando el conteo de existencia terminó.
```
Conteo de llegada · PLASTIFAR · REC-…-001        (a ciegas: no ve la factura)
VASO 7 OZ   recibido [   ]   averiado [   ] [📷]
PLATO 9"    recibido [   ]   averiado [   ] [📷]
Entrega: ( ) completa  ( ) incompleta  ( ) con sobrante   [📷 conduce firmado]
[Confirmar recibido]
```
Al confirmar: el servicio compara con lo esperado, marca la entrega y avisa a Compras si es incompleta o con sobrante; el sobrante queda retenido.

**Mensajes del bot** (cortos, un dato por renglón, botones debajo; el detalle se abre en la mini app):

| Momento | Texto | Botones |
|---|---|---|
| Conteo por tomar | «Conteo de existencia · 101 · PLASTIFAR · 8 productos» | [Tomar] [Ver] |
| Tomado por otro | se edita el mensaje: «Lo tomó Pedro a las 10:45» | — |
| Recuento (a otra persona) | «Recuento · 101 · 2 productos · lo contó Pedro» | [Tomar] |
| Aprobación (> 5,000) | «Ajuste RD$ 12,400 · VASO 7 OZ · −20 · motivo: Entrada sin registrar» | [Aprobar] [Rechazar] [Ver] |
| No esperado | «No esperado · PLASTIFAR · BOLSA 20×30 · REC-…» | [Autorizar] [Rechazar] |
| Incompleta / sobrante | «Entrega incompleta · PLASTIFAR · 2 productos · conduce 📷» | [Ver] |
| Investigación | «Investigación · VASO 7 OZ · −20 · vence 23/10» | [Tomar] [Ver] |
| Llegada bloqueada | solo al encargado que la intenta: «Falta terminar el conteo de existencia (lo tiene Pedro)» | [Ver conteo] |
| Continuar en la PC | «Enlace de un solo uso, 10 min: http://…/app/pc/…» | — |

---

## 7. Catálogo de eventos y su despacho

Cada evento nace con `evento_id` único; de él salen avisos, **uno por destinatario**, y todos se cancelan cuando alguien actúa (`atendido_en`). Los destinatarios los resuelve el servicio (rol × almacén × vínculo activo) y van en el paquete; n8n no consulta el WMS.

| Evento | Entidad | Destinatarios | Botón | Recordar | Escalar a | Plazo |
|---|---|---|---|---|---|---|
| `conteo.asignar` | conteo | rol ALMACEN del almacén | Tomar | 10 min | ADMIN del almacén a los 30 min | — |
| `conteo.recuento` | conteo hijo | rol ALMACEN del almacén menos quien contó | Tomar | 10 min | ADMIN a los 30 min | — |
| `conteo.tomado` | conteo | los que recibieron `asignar` | (edita el mensaje) | — | — | — |
| `diferencia.decidir` | diferencia | quien hizo el recuento + ADMIN | Decidir | 30 min | ADMIN a las 2 h | — |
| `ajuste.aprobar` | ajuste > 5,000 | función `aprobador_ajustes` | Aprobar / Rechazar | 2 h | ADMIN a las 24 h | — |
| `ajuste.referencia` | ajuste aprobado sin referencia | quien decidió | Registrar referencia | 24 h | función `auditor` a las 72 h | — |
| `investigacion.asignada` | investigación | función `auditor` | Tomar | 4 h | `aprobador_ajustes` a las 24 h | 3 días hábiles |
| `investigacion.vence` | investigación | `auditor` + `aprobador_ajustes` | Ver | — | — | al vencer, y aviso previo el día hábil anterior |
| `no_esperado.autorizar` | línea | función `compras` | Autorizar / Rechazar | 4 h | `aprobador_ajustes` a las 24 h | — |
| `entrega.incompleta` | entrega | función `compras` | Ver | — | — | informativo + resumen |
| `entrega.sobrante` | entrega | función `compras` | Ver (informativo desde el 21/10: lo que llegó de más lo decidió el almacén en la puerta; Compras lo registra como oferta si fue bonificación) | — | — | — |
| `diferencia.menor_acumulada` | master | función `auditor` | Ver | — | — | semanal |
| `llegada.lista` | recepción | encargado que atendió | Contar llegada | 20 min | ADMIN a la hora | — |
| `resumen.diario` | día | funciones `compras` y `contabilidad` (correo); `aprobador_ajustes` (Telegram) | — | — | — | 18:30 |

Los plazos van en `turnos/parametros/avisos.json` (por tipo: `recordar_min`, `escalar_min`, `escalar_a`), releídos solos como `almacenes.json`; estos valores son los iniciales y los ajustas tú.

**Despacho (ajustes 1 y 2 del visto bueno).** Los recordatorios y los escalamientos los decide **el servicio**: al nacer un aviso, el despachador programa su recordatorio y su escalamiento (`av.aviso.programado_para`) con `avisos.json`; cuando alguien actúa, `atendido_en` cancela lo programado y nace un paquete `editar` para los mensajes ya enviados («Lo tomó Pedro a las 10:45»). Interfaz única `Salida.enviar(paquete)` → `(ok, mensaje_id | detalle)` y `Salida.editar(paquete)`, con dos salidas:
- `SalidaTelegram` (desarrollo): habla con `api.telegram.org` desde esta PC (`sendMessage` con teclado en línea, `editMessageText`), guarda `mensaje_id`.
- `SalidaN8n` (producción): `POST` al webhook con `X-Turnos-Token`, el mismo esquema que `notificar.enviar`. El paquete: `{tipo: "enviar" | "editar", aviso_id, canal: "telegram" | "correo", destinatario: {telegram_id | correo}, texto, html, botones: [{texto, accion, datos}], mensaje_id (al editar)}`. n8n valida el token, entrega por el canal que toque y **responde con el ID del mensaje**; no espera, no recuerda, no consulta.

**El único receptor de Telegram es el servicio** (`bot.py`): comandos y `callback_query` llegan por `getUpdates` en desarrollo y por el webhook propio en producción; el bot valida el vínculo y la función, ejecuta la acción, contesta `answerCallbackQuery` y el servicio emite la `edicion`. n8n no tiene `Telegram Trigger` ni llama a ninguna ruta de acciones. En los bancos, `api.telegram.org` se reemplaza por un **Telegram simulado** en proceso (`telegram_falso.py`: guarda lo enviado, devuelve IDs, inyecta `updates`).

**El flujo de n8n** queda en `turnos/n8n/avisos_recepcion.json`, escrito a mano: `Webhook → Code (validar token, elegir canal) → IF canal → Telegram (sendMessage / editMessageText) | Email (resumen y correos) → Respond to Webhook (con el ID del mensaje)`. Importable; se prueba de verdad al subir, porque n8n no está aquí. El resumen diario sale por el mismo camino con `canal: "correo"`; en desarrollo la salida directa lo deja en `turnos/datos/salida/resumen_<fecha>.html`.

---

## 8. Lectura del SIC desde el servicio

Conexión: `pyodbc`, solo lectura, con las mismas variables que el cierre (`SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`, `SQL_DRIVER`) copiadas a `turnos/.env`, y el mismo guardia de `src/sic.py` (rechaza todo lo que no sea `SELECT`). Reglas: sin CTE ni `--`, subconsultas en el `FROM`, fechas `'YYYYMMDD'`, `COLLATE DATABASE_DEFAULT` al cruzar texto entre bases, `WITH (NOLOCK)`, `con.timeout` por consulta y **medición antes de dar por buena cada una** (lo de siempre: una forma inocente puede multiplicar por cien).

| Consulta | Cuándo | Base | Notas |
|---|---|---|---|
| OC `Abierta` del proveedor en el almacén con pendiente con oferta, dentro de su ventana P90 (y «un mes más atrás» a pedido) | al confirmar el proveedor en la atención; caché 60 s por (proveedor, almacén) | DPE | la de `turnosSqlOCs` traducida; devuelve líneas por OC y artículo; el pendiente por las dos vías lo calcula el servicio (4.5) |
| Proveedor: nombre y RNC | con la anterior | DPE | sustituye a `turnosSqlProveedor` |
| Resumen de proveedores con OC abierta por almacén (para «Dice venir de») | cada 15 min | DPE | sustituye a lo que hoy publica el WMS; `proveedores_almacen` se llena desde aquí |
| Catálogo de masters activos con factor, UMB y proveedor | cada 15 min, y a pedido | DPE | para el buscador de no esperados (desde 3 letras, en el servicio) y las presentaciones del conteo |
| Stock y costo de una lista de masters en el almacén | al «Iniciar conteo» | DPE + OPT | la lógica de `getStocksBatch` (101 = 101 + 102, costo consolidado) **sin `COALESCE` en el `WHERE`**: se expande la familia (master + dependientes) a códigos crudos en código y se filtra por `ArticuloID IN (...)`; medida |
| Traslados entrantes (sucursal como origen) | en la atención cuando el «proveedor» es una sucursal | DPE + OPT | igual que `getTrasladosEntrantes`, sin la CTE |

Nada del servicio escribe en el SIC. El SOAP del WMS no hace falta.

---

## 9. Catálogo inicial de motivos de diferencia

| Código | Motivo | Exige investigación | Nota |
|---|---|---|---|
| `ERROR_CONTEO` | Error del primer conteo (el recuento lo corrigió) | no | se usa solo si el recuento cuadró con el sistema |
| `ENTRADA_NO_REGISTRADA` | Compra recibida sin entrada en el SIC | no | lo más común: el camión anterior |
| `ENTRADA_ANTICIPADA` | Entrada registrada antes de llegar la mercancía | no | R04 lo marca «registrada antes de llegar» |
| `VENTA_SIN_DESPACHAR` | Facturado y todavía en el piso (packing abierto) | no | el kardex ya la descontó |
| `TRASLADO_SIN_REGISTRAR` | Mercancía en otro almacén o en tránsito sin documento | sí | 101/102 incluido |
| `DEVOLUCION_SIN_REGISTRAR` | Devolución recibida sin registrar | no | |
| `CODIGO_CRUZADO` | Está en el código hermano (misma familia) | no | los «gemelos espejo» |
| `FACTOR_PRESENTACION` | Factor o unidad de la presentación mal aplicados | no | |
| `AVERIA_MERMA` | Avería, merma o vencido sin dar de baja | sí si > 5,000 | |
| `FALTANTE_SIN_EXPLICAR` | Faltante sin causa conocida | **sí** | no admite «ajuste» directo |
| `SOBRANTE_SIN_EXPLICAR` | Sobrante sin causa conocida | **sí** | ídem |
| `OTRO` | Otro (texto obligatorio, 10 caracteres o más) | no | |

Los motivos viven en `rec.motivo_diferencia`; se agregan o apagan sin tocar código.

---

## 10. Plan de pruebas

| Banco | Qué prueba | Cómo |
|---|---|---|
| `banco_reglas.py` | las máquinas de estado de 3.1–3.3 como funciones puras: cada transición permitida y cada prohibida, umbral 200, tope 5,000, recuento con otra persona, bloqueo de la llegada, reparto FIFO por OC, factura repetida, no esperados retenidos | sin base ni red |
| `banco_repositorio.py` | el repositorio contra una base de pruebas `Recepcion_pruebas` (misma instancia, compat 120): secuencias de ID, bitácora que rechaza `UPDATE`/`DELETE`, concurrencia de «Tomar» (dos hilos, uno gana), MERGE de proveedores y usuarios | crea y limpia su esquema en cada corrida |
| `banco_migracion.py` | SQLite sintético → SQL Server: mismas cuentas y los mismos resultados de `Almacen` | |
| `banco_identidad.py` | `initData` firmada (acepta / firma mala / vieja / sin vínculo), códigos de un solo uso, enlace de PC de 10 min, usuario de prueba solo por `127.0.0.1`, baja del usuario en la copia | cliente de Flask |
| `banco_bot.py` | Telegram simulado: `/start`, `/vincular`, botones `Tomar` (dos personas, una gana), `Aprobar`, `answerCallbackQuery` siempre, mensaje editado al atenderse (`editar`), recordatorio y escalamiento programados por el servicio con tiempos acelerados, y la salida n8n simulada que devuelve el ID del mensaje | `telegram_falso.py`, `n8n_falso.py` |
| `banco_miniapp.py` | cada pantalla con el usuario de prueba: atención → REC; conteo a ciegas (la respuesta no trae esperado ni stock); finalizar con 200/5,000; recuento; diferencia con motivo; llegada bloqueada y luego habilitada; incompleta con conduce | cliente de Flask + `banco_render.js` para el HTML |
| `banco_copia.py` | cada evento del proceso produce exactamente los cambios de 4.2 y aplicarlos dos veces es idempotente | sin WMS |
| `pruebas_wms/copia.test.js` | el WMS aplica cada tipo de cambio en las columnas correctas (por índice, como `crearTareaConteo` y `guardarLogisticaAlmacen`), acusa recibo, rechaza la edición de una REC del servicio en las seis funciones y muestra la insignia | `gas_falso` |
| `cierre_semanal/banco_copia_wms.py` | **el banco del cierre:** una recepción completa simulada (REC, foto SIC, conteo con diferencia, recuento, cierre con ajuste, llegada) aplicada en hojas de mentira se lee con las mismas funciones del cierre (`dict(zip(cabecera, fila))`, `_txt`, `_momento`, `Metadata_Ordenes`, `raiz_del_conteo`, `veredicto` de R12) y da: origen `recepción`, cadena padre→hijo, `contado`, `diferencia`, `Cerrado con Ajuste` con `FechaCierre`, proveedor partido de la referencia, `recibido` y `averías`. **Ajuste 5:** el mismo conteo con `FechaCierre` llena y vacía (como hoy lo deja el WMS) recibe el mismo veredicto de R12 (`AL DIA`, `REFLEJADO TARDE`, `SIN REFLEJO`), porque `f_cierre = FechaCierre or FechaCreacion` y la fecha de cierre real es la del día. Segundo nivel, con tu permiso: cargar esa instantánea sintética en la base local del cierre como lote de prueba y correr `--reglas R04,R12` | reutiliza `cargar.py` y `regla_r12.py` sin modificarlos |
| `simular_wms.py` (extendido) | el puente DRIVE lleva `copias/` y `usuarios`, y el acuse vuelve | |
| Recorrido en el clon | las fases 2–7 en el clon V40, con el servicio en esta PC, el bot de prueba y dos usuarios (tú y tu alias) | guiado, con resultados en `resultados-pruebas.md` |

Los bancos actuales (turnos 77, corte 1.1 77, estimador 59, recalibración 36, llegadas 16, Node 67) tienen que seguir en verde después de la fase 0.

---

## 11. Fases internas, en orden

| Fase | Entrega | Se prueba con |
|---|---|---|
| **F0 · Base** — **hecha el 16/10** | `Recepcion` y `Recepcion_pruebas` en SQL Server compat 120 (`preparar_base.py`, `sql/001_turnos.sql`), `base_sql.py` (conexión, esquemas con prefijo, `{t}`/`{b}`), `almacen.py` portado con la misma interfaz, `migrar_sqlite.py` (los 8 turnos, 14 fotos, 16 eventos y 5 cambios reales migrados con sus `seq`: [migracion.md](migracion.md)); los bancos usan `Recepcion_pruebas` con prefijo `p_<banco>_`. El `repositorio.py` separado no hizo falta: `Almacen` quedó como repositorio sobre `base_sql`. **Respaldo diario** (pedido del 16/10): `respaldo.py` desde el hilo de tareas, verificado, 7 copias en `C:\ProgramData\Recepcion
espaldos`, fallo en el registro y en la cola del WMS, restauración en el README | turnos 77, corte 1.1 77, recalibración 36, simulación 30, Node 67, más `banco_repositorio` (28) y `banco_migracion` (14), todos en verde |
| **F1 · Identidad y bot** — **construida el 19/10** | `sql/002_identidad_avisos.sql` (esquemas `id`, `av`, `bit.movimiento` con disparador de solo agregar); `identidad.py` (reglas puras: normalización de usuarios, `puede`, `destinatarios`, `initData`), `repositorio_id.py`, `repositorio_av.py`; el WMS publica `WMS_Usuarios` sin contraseña en el disparador de proveedores (HTTP y DRIVE; `/api/v1/usuarios`); `/app/vinculos` con códigos, funciones y desvincular; `initData`, enlace de PC, usuario de prueba solo por `127.0.0.1`; `bot.py` único receptor (`getUpdates` o webhook `/api/v1/telegram/<secreto>`), `telegram_api.py` con `urllib`; `eventos.py` (Avisador: emitir, recordatorio y escalamiento programados, atender con edición, despachar con reintentos) y `salidas.py` (Telegram directo + correo a archivo; n8n que solo entrega y devuelve el ID); `avisos.json`. Falta el primer `/vincular` real (el token del bot) | `banco_identidad` (56), `banco_bot` (41), `banco_miniapp` (33), simulación 31, Node 67; tú vinculas tu Telegram con el bot de prueba |
| **F2 · Atención y REC** — **construida el 19/10** | `sql/003_recepcion.sql` (esquemas `rec` y `copia`, `atendido_por` en turnos); `recepcion.py` (reglas puras con paridad contra los casos de Node: pendiente por las dos vías, OC por mes, clave de factura, consolidar por master, FIFO, armado con «no vino» y «no esperado», transiciones del turno, textos de los avisos y los datos de cada copia); `sic_lectura.py` (solo SELECT, sin CTE, caché; medido contra el SIC real: catálogo 1.1 s, 589 líneas de OC de PLASTIFAR en 0.5 s); `repositorio_rec.py`; `atencion.py` (el proceso: atender/soltar/rechazar/cancelar, proveedor y productos dentro de la ventana P90 con «un mes más atrás», la REC, fotos nuevas, cancelar la REC); mini app `/app/cola`, `/app/turno/<id>`, `/app/rec/<id>`; avisos `turno.nuevo` (botón Atender → enlace de un solo uso al turno) y `turno.rechazado` (correo a Compras); `sincronizar` con `recs_abiertas`, `copias_aplicadas`, `copias` y `atencion`; el WMS aplica las copias (`rec.crear`, `turno.estado`, `rec.cancelar`, `rec.fotos`) con `AtendidoEn = Servicio`, manda sus REC manuales, y con el almacén en `miniapp` su cola es de solo lectura para los turnos del servicio y las funciones de conteo, cierre, referencia SIC y Logística se niegan sobre una REC del servicio. Lo «no vino» va al Detalle con esperado 0 (4.2). **Pendiente:** el recorrido en el clon con el 101 en `miniapp` (`almacenes.json`) y las credenciales del SIC en `turnos/.env` (hoy el servicio las toma del `.env` de la raíz, el del cierre) | `banco_recepcion` (98), `banco_atencion` (83), simulación 38, Node 69 (dos pruebas nuevas de la recogida + copias por DRIVE); los demás bancos en verde |
| **F3 · Conteo de existencia** — **construida el 19/10** | `sql/004_conteos.sql` (`rec.conteo`, `rec.conteo_linea`, `rec.diferencia`); `conteos.py` (reglas puras: transiciones de 3.2, captura a ciegas por master y presentaciones, evaluación con el umbral, motivos del Header, datos de cada copia); `sic_lectura.stock_costo` (la lógica de `getStocksBatch` sin CTE ni COALESCE: la familia se expande en código; medida contra el SIC real: tres consultas en 0.35 s para 4 masters); `parametros/conteos.json` (umbral 200, acumulado 200/30 días, tope 5,000, `recuento_misma_persona` solo en desarrollo); `existencia.py` (el proceso): el conteo nace con la REC (mismo ID, las líneas que vinieron) y avisa `conteo.asignar`; «Tomar» por el bot o la mini app con la fila bloqueada (dos a la vez: uno gana); «Iniciar» toma la foto del SIC una sola vez (`conteo.foto_sic`); «Guardar» no copia; «Finalizar» exige todas las líneas, cierra las menores, deja las mayores a recuento: nace el RCT `numero + 1` solo con esas líneas, **para otra persona** (`conteo.recuento` excluye a quien contó), y copia `conteo.capturado` + `rct.crear`; el recuento que cuadra deja la REC «Existencia cerrada» y el padre «Recontado»; el que no cuadra deja la diferencia `Persistente` para F4; las menores se acumulan por master y almacén (`diferencia.menor_acumulada` al auditor). Mini app `/app/conteos`, `/app/conteo/<id>`; el WMS aplica las tres copias (G/H, J/M/O, F/I/J y la fila RCT con `ConteoPadreID`) y bloquea el RCT como a su REC. **Pendiente:** el recorrido en el clon con un conteo real en el 101 y comprobar la foto contra el Reporte de Stock del WMS en un master con presentaciones (la división `Exist/factor` de `getStocksBatch` se replicó tal cual) | `banco_conteos` (81), `banco_atencion` (83), Node 70; los demás bancos en verde |
| **F4 · Diferencias** — **construida el 19/10** | `sql/005_diferencias.sql` (`rec.motivo_diferencia` con el catálogo de la sección 9, `rec.ajuste`, `rec.investigacion`); `diferencias.py` (reglas puras: la decisión con motivo obligatorio, los motivos que exigen investigación, el tope de gerencia, la referencia con forma de documento, 3 días hábiles con feriados, el estado del conteo según sus diferencias, los datos de las copias); `resolucion.py` (el proceso): «Diferencia por decidir» a quien recontó y al ADMIN; ajuste hasta el tope aprobado por el encargado (con referencia queda Ajustada; sin ella, aviso «falta la referencia»); más del tope, propuesto a gerencia (Aprobar desde el bot; Rechazar con motivo desde la mini app devuelve la diferencia a Persistente); investigación a la función `auditor` (Tomar, vencimiento con aviso previo y vencida desde el hilo de tareas, cierre con hallazgo y acción; «ajuste» abre un ajuste con las mismas reglas); el conteo que midió la diferencia se refleja en el WMS («Cerrado con Ajuste» + FechaCierre + motivo, la referencia en K, «En investigación» en el motivo) y la REC queda «Existencia cerrada» en cuanto todas las diferencias tienen salida (nada frena la recepción). El recuento con otra persona y `rct.crear` quedaron hechos en F3. Mini app `/app/diferencias`, `/app/diferencia/<id>`. **Pendiente:** el recorrido en el clon con tu alias como segunda persona y como gerencia | `banco_diferencias` (70), `cierre_semanal/banco_copia_wms.py` (22: el cierre lee la recepción completa con sus propias funciones y R12 da el mismo veredicto con `FechaCierre` llena; sin ella, un ajuste a 2 días hábiles del cierre saldría «REFLEJADO TARDE»), Node 70; los demás bancos en verde |
| **F5 · Llegada** — **construida el 19/10** | `sql/006_llegada.sql` (`rec.entrega`; `sobrante`, `recibido_por/en` en la línea; `llegada_iniciada_en`, `recibida_en/por` en la REC); `llegada.py` (reglas puras: el bloqueo por el último conteo de la cadena, la captura a ciegas, la entrega por comparación con lo esperado, averías con foto y conduce, el reparto de lo recibido por OC, los datos de las copias); `recibo.py` (el proceso): «Llegada lista para contar» al encargado cuando el conteo termina; `/app/llegada/<rec>` bloqueada hasta entonces («Falta terminar el conteo de existencia, lo tiene X»); guardar deja la REC «Llegada en curso»; confirmar la deja «Recibida», reparte lo recibido por OC y copia `rec.llegada` (Q y K, el conduce en `Transporte_Datos.docs`, la fila del historial de Logística); incompleta avisa a Compras por correo; con sobrante, los de más quedan retenidos en la línea y Compras decide aceptar o devolver (`rec.entrega` → historial); los no esperados nacen avisados a Compras con Autorizar / Rechazar (`rec.no_esperado` → `Comentario_Linea`). Las REC recibidas siguen reservando la OC por lo recibido (4.5). El WMS aplica las tres copias y Logística muestra lo recibido en solo lectura (el bloqueo de F2). **Ajuste del 21/10 (recorrido):** la pantalla no pide marcar la entrega: el servicio clasifica sin discutir; el conduce sigue obligatorio si falta mercancía o algo vuelve en el camión; lo que llega de más lo decide el almacén en la puerta por producto (`s_<master>` = bonificación entra / no se recibe y vuelve en el camión; `linea.sobrante_tipo`, `sql/008_sobrante.sql`); `POST …/resumen` arma la única confirmación; `entrega.sobrante` pasa a informativo y los eventos informativos se cierran solos al salir. **Pendiente:** el recorrido en el clon con una entrega incompleta y una con bonificación | `banco_llegada` (76), Node 72; los demás bancos en verde |
| **F6 · Avisos completos** — **construida el 20/10** | `sql/007_resumen.sql` (`av.aviso.html`); `resumen.py` (reglas: `toca_enviar`, `armar`; el proceso `ResumenDiario`: datos del día por almacén desde `turnos.*` y `rec.*`, lo que sigue abierto, emisión a las 18:30 una sola vez por día, por correo a `compras`/`contabilidad`/FINANZAS y por Telegram a `aprobador_ajustes`/GERENCIA; los días sin recepción solo con actividad); `repositorio_rec.datos_resumen`; `Avisador.emitir(html=)` y la salida de desarrollo escribe el HTML propio del correo; el hilo de tareas pasa a mirar cada minuto (`correr.limpieza`); `turnos/n8n/avisos_recepcion.json` (Webhook → Code → IF → Telegram HTTP \| Correo → Respond con el ID; sin Trigger ni Wait) con `README.md` y `probar_flujo.js`, que corre el nodo Code con los paquetes reales de `SalidaN8n`. El catálogo entero (16 eventos) comprobado con los plazos reales de `avisos.json` y el reloj acelerado: destinatarios, recordatorio, escalamiento a rol o función, cancelación y edición al atender | `banco_avisos` (103), `probar_flujo.js` (22); los demás bancos en verde |
| **F7 · WMS en solo lectura y retiro de la cola** — **construida el 20/10** | **WMS:** `turnosRaizServicio` (pura) sigue `ConteoPadreID` hasta la REC del servicio; Mis tareas (`obtenerMisConteos`) y Logística (`getRecepcionesPendientesLogistica`) traen `servicio: true` y las pantallas muestran la insignia «mini app» y abren en solo lectura (Ejecución con su aviso; la zona de almacén de Logística tapada); `turnosCola` retira los turnos del servicio (lista y patio) cuando el almacén está en `miniapp` y dice cuántos hay (`delServicio`); `turnoSalida` los rechaza. **Mini app:** «Camión salió» desde la cola («En patio», `POST /app/turno/<id>/salida`, cambio `salida` al WMS con origen miniapp); y el **rediseño de las pantallas de trabajo** (mensaje del 20/10): rótulo de modo (ESTANTE · existencia / recuento, CAMIÓN · llegada, DIFERENCIA · contra el SIC), contador fijo con barra y buscador, una lista con un producto abierto, campo vacío con teclado decimal, −1/+1, presentaciones sueltas con su factor, «Guardar y siguiente» por línea (fetch JSON al mismo endpoint, verde solo cuando el servidor confirma, siguiente sin contar, rojo y reintento si falla), vacío = no contado con «faltan N por contar», cero con aviso suave y una sola confirmación con la lista de ceros; la llegada con averiado y foto obligatoria; la diferencia con rótulo neutro, la marca de stock negativo, la evidencia (SIC al iniciar, primer conteo y quién, recuento y quién, diferencia), el nivel según las reglas, los motivos como botones (más usados primero), «Otro» con texto y las salidas con nombre habilitadas después del motivo; MainButton y BackButton de Telegram, `themeParams`, claro y oscuro, vibración háptica o `navigator.vibrate`; la CSP deja el script de Telegram. **Navegación (mensaje del 21/10):** el inicio es «Para usted ahora» (tareas por urgencia: lo que tengo a medias, el camión que espera, el estante, el papel; cada tarjeta con verbo y contexto abre su tarea) y «Hoy en el almacén» (cola, recepciones de hoy, conteos, llegadas, diferencias, con cantidad); administración al final solo para el ADMIN; el selector de almacén solo con más de uno, recordado en la sesión (`alm_app`), y las rutas y botones ya no repiten el almacén; la **ficha de la recepción** `/app/recepcion/<rec_id>` (`ficha.py`, pura) con los pasos en orden (atención, conteo del estante con su recuento, diferencias, llegada, salida), el actual resaltado y el botón principal al paso («Camión salió» desde la ficha con `volver`); `/app/rec/<id>` redirige a ella; las pantallas de tarea con el contexto arriba, la tarea en medio, una acción principal y lo secundario en «Más acciones»; **atrás siempre** (`pagina()` exige la dirección; flecha en la cabecera fuera de Telegram, BackButton nativo dentro, a la dirección y no al historial: tarea → ficha → inicio); los avisos junto al campo; `rutas.json` dice qué pantalla abre cada botón del bot y cada evento (`servicio.py` arma los enlaces con `ruta_app`). **Documentación:** contrato, README (13), subida a producción (corte 2), `diccionario.md`, estado. **Pendiente:** el recorrido final en el clon | Node 72 (recoger, render_cola, turnos_logica), `banco_render.js` (72, captura.js con DOM de mentira + comprobaciones de la navegación), `banco_navegacion` 103, `banco_miniapp` 42, `banco_conteos` 87, `banco_llegada` 76, `banco_atencion` 88, `banco_diferencias` 71; capturas claro/oscuro en `capturas-f7/` (01–14 pantallas de trabajo, 20–28 navegación) |
| **C1 · Citas por proveedor en la TV** — **construida el 28/10** ([propuesta](propuesta-tv-citas.md)) | El análisis OC → entrada en el ERP (`tiempos_oc_erp.py`, Excel) demostró que la OC no anuncia la llegada (55% el mismo día); la TV pasa de «Llegadas probables» por edad de OC a la **agenda de hoy** por franjas de 2 h desde la apertura (`citas.py`, reglas puras): esperados por origen (acordada para C2, por OC solo con plazo real, habitual con 1 de cada 3 semanas), estado por el turno del QR (esperado, llegó con hora y turno, fuera de su franja, en atención, salió, no vino al cerrar la franja), los que llegan sin cita en su franja, la carga contra la capacidad (duración estimada del turno) y «Mañana». `citas.json` (día habitual, franja P25–P75 de la hora, plazo real) lo rehace el servicio desde el SIC los lunes a las 06:00 y al arrancar si tiene más de 7 días. Con los datos de hoy solo PLASTIFAR es habitual (101 todos los días; 202 los viernes); seis proveedores tienen plazo real. **Pendiente (C2):** citas acordadas en la mini app y el cumplimiento en el resumen diario | `banco_citas` (30), `banco_corte11` (sección 9 con la agenda), `banco_turnos`; captura de la TV en `capturas-f7/30_tv_agenda.jpg` |

Cada fase termina con un push al clon (regla 2: evidencia antes del primero) y una nota en `resultados-pruebas.md`. Las fases 2 a 5 son las etapas 2 a 7 del flujo; F0, F1 y F6 son la base que las sostiene.

---

## 12. Riesgos y lo que necesito de ti

**Riesgos:**
1. **Esta PC como servidor.** Si se apaga, no hay turnos, ni conteos, ni avisos. Ya pasa con el corte 1; con el corte 2 el daño es mayor. Mientras no esté el servidor de la empresa (etapa 1c), el riesgo se acepta y el servicio deja todo en SQL Server, que arranca solo con Windows.
2. **SQL Server local como dependencia dura.** Sin la instancia no arranca el servicio. `correr.py` lo dice claro; no hay SQLite de respaldo (sería una segunda verdad).
3. **HTTPS.** La mini app dentro de Telegram y los botones con enlace no se pueden ver hasta producción; lo que se prueba aquí es el mismo código en el navegador. El primer día en producción puede traer sorpresas de Telegram (tamaño de `initData`, caché de la web app).
4. **Dos vías para la misma factura.** El servicio bloquea la factura repetida entre turnos; una REC manual del WMS con la misma factura no se bloquea (el WMS no cambia). El pendiente sí se descuenta por las dos vías.
5. **Las diferencias menores** (sección 0.1): si no se acumulan ni se miran, el libro se desvía sin que nadie lo vea.
6. **Cuotas y tiempo de Apps Script.** Más cambios por minuto en la recogida; los de hoy caben con holgura (34 min/día). Se mide en el recorrido y, si hace falta, la recogida aplica por lotes de 20 cambios.
7. **El puente DRIVE** tarda hasta 3.5 min en el primer archivo: para el recorrido sirve; en producción la recogida es HTTP.
8. **Fotos en SQL Server.** 150–400 KB cada una y **SQL Server Express topa cada base en 10 GB**; con retención de 30 días después de que el WMS las subió a Drive, la base no crece sin tope. Se mide lo que pesan las fotos (`sys.dm_db_partition_stats` de `turnos.fotos` y `rec.foto`) y se anota en `estado-del-proyecto.md` (ajuste 4).
9. **n8n sin probar aquí.** El flujo se escribe a mano; se valida al importarlo en el servidor. El despachador directo garantiza que el proceso funciona sin n8n.
10. **Aprobadores, auditor y Compras en Telegram.** Si no se vinculan, los ajustes grandes, las investigaciones y los no esperados quedan esperando; el escalamiento a ADMIN lo hace visible, no lo resuelve.

**Lo que falta de ti** (lo decidido el 16/10 ya no está aquí: base, `pyodbc`, parámetros, catálogo, 0.1 y el correo quedaron en 0.5):
1. **El bot de prueba:** el token en `turnos/.env` como `TURNOS_BOT_TOKEN` (nunca en el chat) y el `username` para los enlaces `t.me`. F1 se construye con el Telegram simulado; el primer `/vincular` real lo necesita.
2. **Las credenciales del SIC** de solo lectura (las del cierre) copiadas a `turnos/.env` (`SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`, `SQL_DRIVER`), para F2.
3. **Las funciones**, cuando exista `/app/vinculos` (F1): quién es `auditor`, quién `aprobador_ajustes`, quién `compras` y quién `contabilidad`; se asignan ahí, en `id.funcion`, sin tocar `WMS_Usuarios`. En el clon solo hace falta tu alias como segundo usuario `ALMACEN` del 101 para el recuento.
4. **Tu Telegram** vinculado al bot de prueba y, si puedes, un segundo Telegram (el de tu alias) para ver el «Tomar» entre dos personas.

**Deuda anotada (16/10):**
- Las fechas de `turnos.*` siguen como texto ISO y las de los esquemas nuevos (`rec`, `id`, `av`, `copia`, `bit`) van en `datetimeoffset(0)`. Al comparar o cruzar entre los dos se convierte explícitamente (`_dt()` de un lado, `datetime` con zona del otro); si conviene unificarlas, es trabajo del corte 3.
- `Almacen` quedó como repositorio de `turnos.*`; para `rec.*` las reglas puras (`recepcion.py`, `conteos.py`, `diferencias.py`) van separadas de la persistencia (`repositorio_rec.py`), como dice la sección 1.
- Renombrar la carpeta `turnos/` a `recepcion/`: corte 3.

---

## 13. Ajustes de control pendientes para producción (revisión del 20/10/2026)

Decididos al revisar el informe de evidencia del 20/10. **No se implementan mientras el servicio esté en modo prueba:** quedan anotados aquí y en `etapa-02/subida-produccion.md` (paso 0b) y se construyen, con sus bancos y su recorrido en el clon, antes de la subida. Lo que implica cada uno en el código de hoy:

| # | Ajuste | Qué toca |
|---|---|---|
| 1 | **Función `encargado` por almacén:** atiende turnos, decide diferencias y cuenta la llegada; **nunca decide una línea que contó o recontó** | `identidad.ACCIONES`: `atender`, `decidir_diferencia` y `llegada` pasan del rol `ALMACEN` a la función `encargado` (por almacén; `contar` y `recontar` siguen con `ALMACEN`). `resolucion.decidir` rechaza si quien decide es `contado_por` del conteo o del recuento que midió esa diferencia. Pantalla y bot lo dicen («usted contó esta línea; la decide otro encargado»). `/app/vinculos` ofrece la función |
| 2 | **El auditor no investiga una diferencia en la que contó, recontó o decidió** | `resolucion.tomar_investigacion` rechaza si el auditor es `contado_por` del padre o del hijo, o `decidida_por` de la diferencia; el aviso `investigacion.asignada` excluye a esas personas de los destinatarios |
| 3 | **Quien aprueba un ajuste de más de RD$ 5,000 no puede ser quien lo propuso** | `resolucion.aprobar` rechaza si `aprobado_por` = `decidida_por`; el aviso `ajuste.aprobar` lo excluye |
| 4 | **Función `admin_recepcion`:** los `ADMIN` del WMS no tienen poderes especiales en el servicio sin ella | `identidad.puede`: `ADMIN` deja de ser comodín; cancelar REC y conteos, dar códigos, asignar funciones, actuar en cualquier almacén y recibir escalamientos pasan a `admin_recepcion`. La sesión de desarrollo (`/app/dev`) sigue siendo solo de esta PC |
| 5 | **Escalamientos a `supervisor_recepcion` del almacén**, nunca a todos los ADMIN | `avisos.json`: `escalar_a` → `{"funcion": "supervisor_recepcion"}` en todos los eventos que hoy escalan a `ADMIN`; `Avisador.emitir` resuelve la función por almacén; sin supervisor en ese almacén, el escalamiento queda registrado como «sin destinatario» (bitácora) y entra en el resumen diario |
| 6 | **`recuento_misma_persona` apagado en producción**, con comprobación al arrancar | `correr.py`: si el entorno es producción (`TURNOS_BASE_URL` con `https://`, o `TURNOS_ENTORNO=produccion`) y `conteos.json` trae `recuento_misma_persona: true`, el servicio no arranca y lo dice; `parametros.py` lo avisa también en la validación |
| 7 | **Stock negativo en la foto del SIC:** marcar la línea; esa diferencia no puede atribuirse a `ERROR_CONTEO` | `rec.conteo_linea.stock_negativo` (bit) al tomar la foto; la pantalla del conteo y de la diferencia lo muestran; la copia `conteo.foto_sic` lo lleva en `Comentario_Linea` («stock negativo en el SIC al iniciar: −40»); `diferencias.validar_decision` rechaza `ERROR_CONTEO` en esa línea |
| 8 | **Corte 3: la reserva de la OC termina cuando su entrada del SIC queda vinculada**, no a los 30 días | `repositorio_rec.recs_abiertas_servicio`: una REC recibida reserva por lo recibido hasta que la entrada del ERP (clase 2, por la referencia) quede vinculada a la REC; los 30 días quedan como tope de seguridad. Depende de que el servicio vea la entrada del ERP (corte 3) |

Ninguno cambia el contrato de la copia al WMS; el 7 agrega texto en una columna que ya se escribe.
