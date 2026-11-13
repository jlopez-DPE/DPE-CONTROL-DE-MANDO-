# Etapa 2 · Corte 1 · Turnos con QR: cómo correrlo y probarlo

Rama `corte-1-turnos`; el corte 1.1 sigue en la rama `corte-1-1` (plan: [etapa-02b/plan.md](../etapa-02b/plan.md), sección 5 de este README). Plan del corte 1: [plan.md](plan.md). API: [contrato-api.md](contrato-api.md). Producción: [subida-produccion.md](subida-produccion.md). Resultados: [resultados-pruebas.md](resultados-pruebas.md).

Este corte tiene tres piezas:

| Pieza | Dónde | Qué hace |
|---|---|---|
| Servicio de turnos | `turnos/` (Python) | La página del chofer (QR) y la API privada |
| WMS de pruebas | `WMS - CLON/` | Recoge los turnos, los muestra en la cola y desde ahí se crea la REC |
| Cierre | `cierre_semanal/extraer_wms.py` | Declara `WMS_Recepcion_Llegada` como pestaña opcional |

Los comandos van en PowerShell, desde la carpeta del repositorio.

---

## 1. El servicio en esta PC

### Una sola vez

```powershell
python -m venv turnos\.venv
turnos\.venv\Scripts\python -m pip install -r turnos\requirements.txt
turnos\.venv\Scripts\python turnos\preparar.py
turnos\.venv\Scripts\python turnos\qr.py
```

- **`preparar.py`** crea `turnos/.env` (fuera de git) con dos valores:
  - `TURNOS_API_CLAVE`, aleatoria y **nunca mostrada**;
  - `TURNOS_BASE_URL`, con la IP de esta PC en la red local.
- **`qr.py`** crea el código de cada puerta (101, 202, 203) y deja `turnos/qr/imprimir.html`: una hoja por almacén con su QR, lista para imprimir. Con `--rotar 101` se cambia el código de una puerta, y el QR viejo deja de servir.
- **Las demás opciones** (puerto, límites, tamaños, retención) están en `turnos/.env.example` con su valor por omisión.

### Arrancarlo

**Desde el 10/11/2026, el Programador de tareas lo levanta solo** (`propuesta-servicio-siempre-arriba.md` de la etapa 6). Se instala una vez, en una consola de PowerShell **como administrador**, desde `turnos`:

```powershell
powershell -ExecutionPolicy Bypass -File programar_servicio.ps1
```

- **Qué registra:**
  - «Recepcion - servicio» y «Recepcion - puente»: sin sesión (S4U), al iniciar el sistema y cada 5 minutos, corren **`vigia.py`**. Si el programa ya corre (el candado de `instancia.py`), no hace nada; si no, lo arranca y espera. Si muere, vuelve en 5 minutos o menos.
  - Si hay `TURNOS_RESPALDO_COPIA_DIR`, también «Recepcion - copia del respaldo», en la sesión: `copia_respaldo.py` copia a G: los `.bak` que falten, porque sin sesión no hay G:.
- **La salida va a archivos, no a una pestaña:** `turnos\datos\logs\servicio_<fecha>.log`, `puente_<fecha>.log` y `vigia.log`. Se guardan 30 días.
- **`-Quitar`** deshace todo y devuelve la copia del respaldo al servicio.
- **Antes**, `cierre_semanal\energia_pc.ps1`: enchufada la PC no se duerme y el inicio rápido queda apagado (si no, «al iniciar el sistema» no corre).

**Ver, parar y arrancar** (sin administrador), desde `turnos`:

```powershell
powershell -ExecutionPolicy Bypass -File servicio.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File servicio.ps1 parar
```

```powershell
powershell -ExecutionPolicy Bypass -File servicio.ps1 arrancar
```

- **`parar`** deja `turnos\datos\vigia.pausa`, que el vigía respeta, y detiene los procesos. Hace falta antes de `preparar_base.py`: matar el proceso no basta, porque el vigía lo vuelve a levantar.
- **`arrancar`** quita la pausa y pide a las tareas que corran ya.
- **Sin parámetro,** dice el estado: la pausa, las tareas, los procesos y lo último de los logs.

**A mano, en una pestaña** (como antes, para probar algo): `turnos\.venv\Scripts\python turnos\correr.py`. Si la tarea ya lo tiene arriba, este sale diciendo que ya corre otro. Al revés, el vigía ve el de la pestaña y no arranca otro.

**Si la PC cambió de IP.** El router puede darle otra dirección (pasó el 14/10: de `192.168.4.31` a `192.168.4.47`), y entonces el QR impreso deja de servir. `correr.py` lo avisa al arrancar. Para corregirlo:

```powershell
turnos\.venv\Scripts\python turnos\preparar.py --actualizar-ip
turnos\.venv\Scripts\python turnos\qr.py
```

Para no repetirlo, pida que el router reserve una IP fija para esta PC. En producción el servicio va con un nombre fijo (ver `subida-produccion.md`).

Escucha en `0.0.0.0:8080`, es decir, en toda la red local.

- **La primera vez,** Windows pregunta si permite que Python reciba conexiones. Acepte en **redes privadas**: sin eso el celular no llega.
- **Si ya se respondió antes:** el 14/10 la regla de Python estaba solo para redes **públicas** y la red «DPE-OPT» es **privada**, así que el celular no llegaba. Se corrige en **Seguridad de Windows → Firewall y protección de red → Permitir una aplicación a través del firewall → Cambiar la configuración**: marque la casilla **Privada** en las filas de `python.exe`.
- **Para detenerlo:** `servicio.ps1 parar` (o Ctrl+C si corre en una pestaña).
- **Con la tarea sin sesión** el programa es el mismo `python.exe`: la misma regla del firewall vale.

### Probar desde un celular

1. Conecte el celular a la misma red (Wi-Fi) que esta PC.
2. Abra `turnos/qr/imprimir.html` en la PC y escanee con el celular el QR del almacén.
3. Llene los datos, tome la foto de la factura y envíe. Debe aparecer «Turno N registrado» con la hora.
4. Pruebe también los rechazos:
   - sin el número (documento) de la factura, se rechaza con su mensaje;
   - sin placa y sin elegir motivo, se rechaza;
   - escribir «NO TIENE» en el lugar de la placa también se rechaza: hay que elegir el motivo.

**Ver los turnos registrados**, sin pasar por el WMS: el comando hace una vuelta de salud y lista los turnos, sin cambiar nada.

```powershell
turnos\.venv\Scripts\python turnos\simular_wms.py --url http://127.0.0.1:8080
```

---

## 2. Llevar los turnos al clon: puente DRIVE (solo pruebas)

Google no llega a esta PC, así que en este corte el clon recoge por una carpeta sincronizada con Drive para escritorio (decisión D1 = C).

### Preparación (una vez)

1. **Crear la carpeta en Drive** (la sincroniza la cuenta que publica el original), por ejemplo `G:\Mi unidad\Turnos puente`.
2. **Compartirla** con la cuenta del clon como **editor**, igual que la carpeta de instantáneas.
3. **En `turnos/.env`**, agregar `TURNOS_PUENTE_DIR=G:\Mi unidad\Turnos puente`.
4. **Arrancar el puente** con el servicio ya en marcha, en otra consola:

   ```powershell
   turnos\.venv\Scripts\python turnos\puente.py
   ```

   La primera vez crea dentro de la carpeta `pendientes`, `fotos`, `confirmados` y `hecho`.
5. **Pegar el id de la carpeta** (el que aparece en su dirección de Drive) en la propiedad `TURNOS_PUENTE_CARPETA` del clon.

### Cómo funciona

- Cada 20 segundos, el puente deja los turnos nuevos en `pendientes/` y `fotos/`.
- El clon los lee y escribe la confirmación en `confirmados/`.
- El puente se la pasa al servicio.
- Drive tarda unos segundos en sincronizar cada cambio, así que entre el envío del chofer y la cola del WMS pueden pasar uno o dos minutos.

---

## 3. El WMS de pruebas (clon)

### Propiedades del script (Configuración del proyecto → Propiedades del script)

| Propiedad | Valor de prueba | Para qué |
|---|---|---|
| `TURNOS_ACTIVO` | `SI` | Enciende la recogida automática |
| `TURNOS_TRANSPORTE` | `DRIVE` (en producción, `HTTP`) | Cómo llegan los turnos |
| `TURNOS_PUENTE_CARPETA` | id de la carpeta del puente | Solo con `DRIVE` |
| `TURNOS_URL` | dirección del servicio | Solo con `HTTP` |
| `TURNOS_API_CLAVE` | la de `turnos/.env` | Solo con `HTTP`. Se copia de ahí, nunca se escribe en el código ni en el chat |
| `TURNOS_HORARIO` | `L-V 07:00-19:00` (por omisión) | Ventana de recogida. Días: D L M X J V S; varios tramos se separan con `;` |
| `DRIVE_FOLDER_ID` | ya existe | Carpeta de las fotos (la de Logística). Las fotos de los turnos quedan **privadas** |

Con `TURNOS_TRANSPORTE = DRIVE`, la recogida solo corre en el libro del clon; en cualquier otro sale con error. Es un puente de prueba y no puede activarse en producción.

### La pestaña y el disparador

1. **Crear la pestaña:** en el libro del clon, menú **WMS Admin V15 → ⚡ Actualizar Estructura BD (V15.3)** crea `WMS_Recepcion_Llegada` con sus 29 columnas. La recogida no la crea sola.
2. **Instalar los disparadores:** en el editor de Apps Script, ejecute `turnosSincronizarDisparador`.
   - Con `TURNOS_ACTIVO = SI` instala dos: la recogida cada minuto y la lista de proveedores cada `TURNOS_PROVEEDORES_MIN` minutos (15; Apps Script solo acepta 1, 5, 10, 15 o 30). Con otro valor los retira.
   - Se puede correr las veces que haga falta: no duplica. El Registro de ejecución dice qué quedó.
3. **Probar a mano:** ejecute `turnosProbarRecogida` y `turnosProbarProveedores` en el editor y mire el **Registro de ejecución** (lo que devuelve una función no se ve ahí). La recogida tiene que terminar con `"errores":[]`; la de proveedores deja los tiempos por almacén (`msResumen`, `msRecientes`, `msEnvio`).

### Correos en el clon

El clon copió `WMS_Usuarios` de producción con los correos reales. Crear una REC avisa a los usuarios del almacén, como siempre (`notificarCreacionTarea`), y el rechazo sin OC escribe a los usuarios `COMPRAS` del almacén.

**Antes de probar** (decisión D7):
- cambie `EmailNotificacion` en el `WMS_Usuarios` **del clon** por direcciones de prueba;
- deje al menos un usuario `COMPRAS` activo con el almacén de la prueba y un correo suyo.

### Usar la cola

1. **Abrir la cola:** Recepción → **Cola de llegadas**, con el almacén activo de la barra lateral (101, 202 o 203).
2. **Tomar el turno:** «Atender». Aparecen los datos del chofer y la foto.
3. **Elegir proveedor y OC.** Se ven las OC del último mes. «Buscar un mes más atrás» vuelve a buscar con un mes más cada vez, y dice cuántas OC abiertas quedan antes.
4. **Marcar los productos** que trae la factura. Lo que no marque queda como «no vino» en el turno.
5. **Agregar los no esperados**, si los hay.
6. **Cerrar el turno** con una de estas acciones:
   - «Crear REC»;
   - «Rechazar: sin OC»;
   - «Soltar», para que otro lo tome;
   - «Cancelar turno».

La pestaña **Recepción sin turno** es la pantalla de siempre, sin cambios.

**Logística:** en una REC que viene de un turno, placa, chofer, hora de llegada y documentos se ven en solo lectura.

---

## 4. Pruebas automáticas

```powershell
python cierre_semanal\banco_llegadas.py
python cierre_semanal\banco_extraccion.py
turnos\.venv\Scripts\python turnos\banco_turnos.py
turnos\.venv\Scripts\python turnos\banco_corte11.py
turnos\.venv\Scripts\python turnos\banco_estimador.py
turnos\.venv\Scripts\python turnos\banco_recalibrar.py
turnos\.venv\Scripts\python turnos\simular_wms.py
node --test "pruebas_wms/*.test.js"
```

| Prueba | Qué cubre |
|---|---|
| `node --test` | Corre el código real del WMS en un Apps Script de mentira (`pruebas_wms/gas_falso.js`). `recoger.test.js` levanta el servicio Python real en un puerto libre y recoge contra él |
| Los bancos de Python | No tocan `data/` ni la base del servicio: usan carpetas y bases temporales |

Las pruebas Node van fuera de `WMS - CLON/` a propósito: `clasp` sube todas las subcarpetas.

---

## 5. Corte 1.1 (15/10/2026): empresa, hora estimada, llamado, salida por QR y pantalla

Lo que cambia para quien usa el sistema. El detalle técnico está en [contrato-api.md](contrato-api.md) y el plan en [etapa-02b/plan.md](../etapa-02b/plan.md).

### El chofer

1. Al registrarse puede decir **de qué empresa viene**: escribe 3 letras y elige de la lista (solo proveedores con OC abierta en ese almacén). Si no está, escribe el nombre.
2. Recibe su número y **cuántos camiones tiene delante** (hasta el 28/10 también «Le podemos atender a las HH:MM aprox.»; se quitó porque condiciona al chofer y crea problemas si no se cumple: la hora estimada sigue calculándose para el almacén y el WMS). La página se actualiza sola cada 45 s. Si la hora pasa del cierre, dice «Puede que hoy no alcancemos a atenderle; el encargado le confirmará» (D13: el turno se da igual).
3. Cuando el encargado pulsa «Atender», el celular muestra **«Turno N: pase a recepción»**, vibra (Android) y suena (si tocó la página antes; si no, hay un botón «Activar el aviso con sonido»).
4. Mientras espera puede pulsar **«Me voy sin ser atendido»**: el turno se cancela con ese motivo.
5. Si vuelve a escanear el QR, la página reconoce su turno (cookie, o el token guardado en el teléfono). Cuando ya está atendido, ofrece **«Registrar salida»**.

### El encargado (cola de llegadas)

- Cada turno muestra **«Dice venir de …»**, la hora que vio el chofer y, si aplica, la marca **«Fuera de horario: atender o cancelar»** con un botón que cancela con ese motivo.
- Al atender, si el chofer eligió la empresa de la lista, el proveedor queda **preseleccionado**; se confirma o se cambia.
- Debajo de la cola, **«En patio»**: los atendidos que todavía no tienen hora de salida, con **«Camión salió»**. La hora llega a la pestaña, a la **columna M de la REC** y al historial de Logística. En Logística, la salida de una REC de turno es solo lectura.
- Arriba de la cola salen los **avisos del servicio**: horarios en blanco en `almacenes.json`, feriados que no cubren 60 días, archivo roto.

### Los parámetros (sin tocar código)

`turnos/parametros/almacenes.json`: feriados, días sin recepción, redondeo y, por almacén, apertura, cierre de recepción, almuerzo, capacidad (1 o 2) y el interruptor `negar_fuera_de_horario` (apagado: con él encendido, pasado el cierre no se da turno). Se edita con el Bloc de notas; el servicio lo relee solo. Validar con:

```powershell
turnos\.venv\Scripts\python turnos\parametros.py
```

Los horarios de apertura, cierre de recepción y almuerzo de cada almacén los carga el usuario en ese archivo. **Al 16/10 están cargados, iguales en 101, 202 y 203:** apertura 10:00, cierre 17:00 (hasta esa hora se empieza a atender un camión) y sin almuerzo (`"almuerzo": null`; `null` o `[]` es «no hay almuerzo» dicho a propósito y no se avisa; la clave ausente o `["", ""]` sí se avisa como faltante). **Cómo validarlos:** después de editar, corra el comando de arriba. Si todo está bien, cada almacén sale con sus horas (`101: apertura 10:00:00 · cierre 17:00:00 · almuerzo — · capacidad 1 · negar fuera de horario: no`) y no aparece ningún `AVISO:` de horarios; si una hora está mal escrita, lo dice con el almacén y el campo (`almacén 101, cierre: hora no válida: «16h» (use HH:MM)`) y el servicio sigue con lo último válido. No hay que reiniciar el servicio: relee el archivo solo.

**La apertura (16/10/2026).** La estimación empieza en el máximo entre la apertura y la hora actual; pero si ya hay un camión en atención antes de abrir (la carga de los camiones propios terminó temprano), la cola se calcula desde esa atención, no desde las 10:00. Al chofer que se registra antes de abrir la página le dice: «La recepción de proveedores empieza después de la carga de nuestros camiones, normalmente a partir de las 10:00. Le podemos atender a las HH:MM aprox.». La apertura de `almacenes.json` es el valor por omisión: el servicio guarda la hora del primer «Atender» de cada día y almacén, y la recalibración, cuando un día de la semana junta 4 o más días, escribe la mediana en `turnos/parametros/aperturas.json` (por almacén y día: L M X J V S D) y la anota en `recalibracion.md`; desde entonces esa es la apertura de ese día. `parametros.py` muestra las aperturas reales que haya.

La recalibración (abajo) también corre **al arrancar** el servicio si la última tiene más de 7 días: si estaba apagado el lunes a las 06:00, recalibra cuando vuelve.

### La duración y la recalibración

- `turnos/parametros/duraciones.json` arranca con el historial de Logística (mediana 111 min; es pesimista, incluye la espera en patio). Ver [duraciones.md](../etapa-02b/duraciones.md).
- Los lunes a las 06:00 el servicio corre `recalibrar.py`: con 20 turnos completos entre los tres almacenes reemplaza la base general; cada almacén se recalibra al llegar a 20 por sí solo; en cada corrida mide el error (hora real contra estimada) y lo deja en `turnos/parametros/recalibracion.md`. A mano: `turnos\.venv\Scripts\python turnos\recalibrar.py` (con `--ver` solo muestra).

### La pantalla de la TV

`turnos\.venv\Scripts\python turnos\qr.py --tv` deja las direcciones en `turnos\qr\pantallas.txt`. Preparación de la Mini PC: [mini-pc.md](../etapa-02b/mini-pc.md). Muestra solo número y hora de los turnos, el llamado con sonido y, desde el 28/10 (C1), la **agenda de hoy** por franjas con las citas por proveedor (acordada / por OC / habitual / sin cita) y su estado por el turno del QR; la lista «Llegadas probables» por edad de OC se retiró porque la OC no anuncia la llegada ([propuesta-tv-citas.md](../etapa-03/propuesta-tv-citas.md)). Los parámetros (`turnos/parametros/citas.json`) los rehace `turnos\.venv\Scripts\python turnos\citas.py` desde el SIC; el servicio lo hace solo los lunes a las 06:00.

### Propiedades nuevas del clon

| Propiedad | Valor | Para qué |
|---|---|---|
| `TURNOS_PROVEEDORES_MIN` | `15` (por omisión) | Cada cuánto el WMS manda la lista de proveedores al servicio |
| `TURNOS_CURSOR` | la escribe el WMS | Hasta qué cambio del servicio aplicó (solo HTTP) |

En `turnos/.env`: `TURNOS_SECRETO` (lo crea `preparar.py`; firma la cookie del turno).

### Por el puente DRIVE

Las carpetas nuevas (`eventos`, `estado`, `cambios`, `proveedores`) las crea el puente al arrancar; el WMS también las crea si faltan. Por Drive, entre «Atender» y el celular pasan 1 o 2 minutos.

## 6. Corte 2, F0 (16/10/2026): la base del servicio en SQL Server

Desde el corte 2 el servicio guarda todo en **SQL Server** (`localhost\SQLEXPRESS`, base `Recepcion`, nivel de compatibilidad 120) con la autenticación de Windows; el SQLite de `turnos/datos/` quedó como respaldo de lo migrado. Las tablas son las mismas (esquema `turnos`), y `bit.version` anota qué scripts de `turnos/sql/` están aplicados.

```powershell
turnos\.venv\Scripts\python turnos\preparar_base.py --pruebas   # crea Recepcion y Recepcion_pruebas si faltan, nivel 120, y aplica turnos\sql\*.sql
turnos\.venv\Scripts\python turnos\preparar_base.py --ver       # qué scripts hay aplicados
turnos\.venv\Scripts\python turnos\migrar_sqlite.py --ver       # cuenta lo que hay en el SQLite y lo compara con la base (no escribe)
```

- **Configuración** (`turnos/.env`, opcional: los valores por omisión son estos): `TURNOS_SQL_SERVER=localhost\SQLEXPRESS`, `TURNOS_SQL_BASE=Recepcion`, `TURNOS_SQL_DRIVER=ODBC Driver 17 for SQL Server`. Con `TURNOS_SQL_USUARIO` y `TURNOS_SQL_CLAVE` se usa un login de SQL en vez de Windows. `TURNOS_DB` solo lo lee `migrar_sqlite.py`.
- **Librería nueva** en `turnos/.venv`: `pyodbc` (la misma del cierre).
- **La migración** se hizo una vez el 16/10 con el servicio y el puente apagados: 8 turnos, 14 fotos, 16 eventos y 5 cambios, con los `seq` de `cambios` conservados (el cursor del WMS sigue valiendo). El informe está en [etapa-03/migracion.md](../etapa-03/migracion.md). Volver a correrla sobre una base con turnos se detiene sola.
- **Los bancos** no tocan `Recepcion`: usan `Recepcion_pruebas` con un prefijo de esquema por banco (`p_bturnos_1_turnos`, `p_brecal_a_turnos`, …), que se borra y se vuelve a crear en cada corrida. Dos bancos nuevos: `banco_repositorio.py` (numeración concurrente, eventos idempotentes, apertura real, retención, medición) y `banco_migracion.py`.
- **Si la instancia no responde,** el servicio no arranca y lo dice: no hay modo SQLite de respaldo. SQL Server Express arranca con Windows (servicio `MSSQL$SQLEXPRESS`).
- **Medir el tamaño** (SQL Server Express topa cada base en 10 GB): `preparar_base.py` lista filas y MB por tabla; el 16/10 las 14 fotos pesan 2.6 MB.

### 6.1 Respaldo diario y cómo restaurar

El hilo de tareas del servicio hace un `BACKUP DATABASE Recepcion` cuando el último tiene más de 23 horas (al arrancar y después cada hora lo comprueba), lo verifica (`RESTORE VERIFYONLY`) y conserva los últimos 7 en `TURNOS_RESPALDO_DIR` (por omisión `C:\ProgramData\Recepcion\respaldos`: la escribe la cuenta de SQL Server y la lee y borra el servicio; una carpeta del perfil del usuario no sirve, SQL Server no puede escribir ahí). No depende de tareas programadas de Windows. Si falla, queda en el registro del servicio y como aviso en la cola del WMS («Respaldo de la base fallido: …»). A mano: `turnos\.venv\Scripts\python turnos\respaldo.py` (`--ver` muestra el estado y los archivos).

**Restaurar** (con el servicio y el puente apagados; sobrescribe la base):

```powershell
sqlcmd -S localhost\SQLEXPRESS -E -Q "ALTER DATABASE [Recepcion] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; RESTORE DATABASE [Recepcion] FROM DISK = N'C:\ProgramData\Recepcion\respaldos\Recepcion_AAAAMMDD_HHMMSS.bak' WITH REPLACE, CHECKSUM; ALTER DATABASE [Recepcion] SET MULTI_USER;"
turnos\.venv\Scripts\python turnos\preparar_base.py --ver
```

Después se levanta el servicio con normalidad. El respaldo incluye `turnos.meta`, así que el cursor del WMS y las huellas de IP vuelven tal cual; lo que el WMS recogió después del respaldo elegido vuelve a aparecer como nuevo solo si su turno no está en la base (el WMS lo descarta por `ServicioID`).

## 7. Corte 2, F1 (19/10/2026): identidad, bot de Telegram y avisos

**Qué hay.** El servicio recibe del WMS la copia de `WMS_Usuarios` sin contraseña (en el disparador de proveedores, cada 15 minutos), guarda las funciones de recepción (`auditor`, `aprobador_ajustes`, `compras`, `contabilidad`) y los vínculos de Telegram, y atiende la mini app en `/app`. El bot es el único receptor de Telegram; los avisos salen por el despachador (Telegram directo aquí; n8n en producción, que solo entrega).

**Configurar (`turnos/.env`):**
- `TURNOS_BOT_TOKEN`: el token del bot de prueba (BotFather). Sin él, el bot no escucha y los avisos por Telegram quedan pendientes (el servicio arranca igual y lo avisa).
- `TURNOS_BOT_USERNAME`: el `username` del bot, para los enlaces `t.me/<bot>?start=v_<código>`.
- `TURNOS_TELEGRAM_MODO`: `polling` (aquí) o `webhook` (producción, con `TURNOS_TELEGRAM_WEBHOOK_SECRETO` y `TURNOS_BASE_URL` con HTTPS).
- `TURNOS_DEV_USUARIO`: el `UsuarioID` del WMS con el que `http://127.0.0.1:8080/app/dev` abre sesión en el navegador de esta PC (solo desde esta PC; en cualquier otra dirección la ruta no existe). Para la primera vez, el ADMIN (`1`), que es quien da códigos y funciones.
- `TURNOS_DEV_TODAS_FUNCIONES` (28/10/2026): el `UsuarioID` que, **solo mientras se desarrolla**, tiene todos los roles y funciones en todos los almacenes y es destinatario de todos los avisos (almacén, Compras, gerencia, auditor), para recorrer el flujo completo con un solo Telegram sin cambiar de usuario. El inicio de la mini app lo dice. En producción (`TURNOS_ENTORNO=produccion` o `TURNOS_BASE_URL` con https) el servicio **no arranca** con ese ajuste puesto.
- `TURNOS_SALIDA`: `telegram` (directo) o `n8n` (con `TURNOS_N8N_WEBHOOK` y `TURNOS_N8N_TOKEN`). Los correos en desarrollo quedan en `turnos/datos/salida/`.
- Los plazos de recordar y escalar, por tipo de evento, en `turnos/parametros/avisos.json`.

**Vincular a una persona:** el ADMIN entra a `/app/vinculos` (desde `/app/dev` en esta PC, o desde su Telegram ya vinculado), toca «Generar código» junto al usuario y se lo pasa; la persona abre el bot y manda `/vincular 123456` (o toca el enlace `t.me`). El código dura 15 minutos y sirve una vez. En la misma página se asignan las funciones con sus almacenes y se desvincula; desvincular corta el bot, la mini app y las sesiones. Un usuario que el WMS deja de mandar (fila borrada o `Activo = FALSE`) queda inactivo en la siguiente copia.

**Comandos del bot:** `/pendientes` (lo que tiene por hacer, con sus botones), `/pc` (un enlace de un solo uso, 10 minutos, para seguir en el navegador de la PC), `/ayuda`. Los botones de los avisos llevan `accion:datos`; el bot siempre contesta el toque.

**Probar en esta PC:** `banco_identidad.py`, `banco_bot.py` (Telegram y n8n simulados) y `banco_miniapp.py`. La mini app se ve en el navegador con `/app/dev`; dentro de Telegram recién en producción (necesita HTTPS).

## 8. Corte 2, F2 (19/10/2026): la atención en la mini app y la REC desde el servicio

**Dónde se atiende cada almacén** lo dice `turnos/parametros/almacenes.json`: `"atencion_en": "miniapp"` o `"wms"` (lo que falte es `wms`). El servicio lo relee solo y se lo manda al WMS en cada sincronización (propiedad `TURNOS_ATENCION`). Con `miniapp`:

- al registrarse un turno, los ALMACEN del almacén con Telegram reciben «Turno N · almacén · dice venir de · llegó/placa/factura» con el botón **Atender**; a los 10 minutos se repite y a los 30 se escala al ADMIN (`avisos.json`, `turno.nuevo`);
- el botón toma el turno y manda un enlace de un solo uso que abre la mini app en ese turno; también se puede entrar por `/app/cola` (desde el bot con `/pc`, o `/app/dev` en esta PC);
- en el turno: el proveedor (el que dijo el chofer, o búsqueda), los productos pendientes **por las dos vías** (lo que reservan las REC del servicio y las REC manuales del WMS) dentro de la ventana P90 del proveedor, «buscar un mes más atrás», los no esperados por nombre o código, **Crear REC**, soltar, rechazar sin OC (correo a Compras) y cancelar;
- la REC nace en el servicio (`REC-yyyyMMdd-HHmm-NNN`, estado «Creada») y llega al WMS en la recogida siguiente: fila en `WMS_Conteos_Header` y `WMS_Conteos_Detalle` (con `DetalleID` del servicio; las líneas «no vino» con esperado 0) y la fila del turno en «Atendido» con `AtendidoEn = Servicio`. En el WMS esa REC es **de solo lectura**: guardar avance, imprimir, cerrar con recuento o ajuste, referencia SIC, cancelar y Logística se niegan con el aviso «la lleva el servicio de recepción»;
- la cola del WMS muestra esos turnos sin botones; los turnos **sin QR** (registrados por el encargado en el WMS) se siguen atendiendo en el WMS, porque el servicio no los conoce.

Con `wms` todo sigue como en el corte 1.1 y el aviso del bot se cierra cuando el encargado toma el turno en el WMS.

**El SIC** lo lee el servicio solo con SELECT (`sic_lectura.py`): toma `SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`, `SQL_DRIVER`, `SQL_DATABASE` y `OPT_DATABASE` de `turnos/.env`; si no están, del `.env` de la raíz (el del cierre). Sin SIC, la cola y las acciones del turno funcionan, y la pantalla del proveedor lo dice.

**El puente** (solo pruebas) lleva además `copias/<seq>.json` al clon, lee el acuse en `estado/copias.json`, manda las REC manuales en `estado/cola.json` y exporta las fotos nuevas de las REC a `fotos/rec_<rec>_<foto>.<ext>`. Hay que reiniciarlo después de actualizar el código (`turnos\.venv\Scripts\python turnos\puente.py`).

**Bancos:** `banco_recepcion.py` (reglas, SIC de mentira, repositorio) y `banco_atencion.py` (todo el proceso con Flask, TelegramFalso y SIC de mentira); en Node, dos pruebas nuevas en `recoger.test.js`.

## 9. Corte 2, F3 (19/10/2026): el conteo de existencia a ciegas

Al crearse la REC nace su **conteo de existencia** (mismo ID) con los productos que vinieron, y los ALMACEN del almacén reciben «Conteo de existencia · 101 · proveedor · n productos» con **Tomar** (a los 10 minutos se repite; a los 30 escala al ADMIN). Quien lo toma ve el enlace a `/app/conteo/<id>`; también está en `/app/conteos`.

- **Iniciar conteo** toma la foto de stock y costo del SIC, una sola vez (101 = 101 + 102; el costo mayor de la familia con existencia, como `getStocksBatch`). El WMS recibe `Stock_Snapshot` y `Costo_Snapshot` y el Header pasa a «Conteo Iniciado».
- **La captura es a ciegas:** por cada producto se teclea lo que hay en su unidad y por presentación (la caja ×12, etc.); la pantalla no muestra ni lo esperado ni el stock. «Guardar avance» no copia nada al WMS.
- **Finalizar** exige todas las líneas (un cero cuenta) y evalúa con `turnos/parametros/conteos.json`: las que cuadran se cierran; las de |diferencia × costo| ≤ RD$ 200 se cierran solas como **menores** (quedan en `rec.diferencia` y, si un master junta RD$ 200 en 30 días, la función `auditor` recibe un aviso); las mayores nacen como **recuento** (`RCT-…`, solo esas líneas) para **otra persona** del equipo, que lo cuenta igual, a ciegas. El WMS recibe `Conteo_Unidades`, `Total_Convertido`, `Diferencia` y el Header: «Finalizado» con fecha de cierre (y el motivo de las menores), o «Cerrado» con «Reenvío 1/3» cuando hay recuento, más la fila del RCT con `ConteoPadreID`.
- Si el recuento cuadra, la REC queda «Existencia cerrada» y el conteo padre «Recontado». Si no, la diferencia queda **Persistente** y la decide F4 (motivo, ajuste o investigación). **29/10:** el recuento no frena la recepción (sección 18): si la REC ya se recibió, sigue «Recibida» y el cierre de existencia queda solo en el historial.

En el WMS esas REC y RCT son de solo lectura (sección 8). `recuento_misma_persona` en `conteos.json` solo sirve en esta PC para probar con un usuario; la pantalla lo avisa.

**Bancos:** `banco_conteos.py` (reglas, foto del SIC de mentira, el flujo entero con Flask y TelegramFalso, dos «Tomar» en hilos); en Node, la prueba de las tres copias en `recoger.test.js`.

## 10. Corte 2, F4 (19/10/2026): las diferencias

Cuando el recuento confirma una diferencia mayor de RD$ 200, quien recontó (y el ADMIN) recibe «Diferencia por decidir» y la abre en `/app/diferencia/<id>` (también desde `/app/diferencias`).

- **Motivo obligatorio**, del catálogo `rec.motivo_diferencia` (sección 9 del plan; se agregan o apagan en la tabla, sin tocar código). «Otro» exige texto. Faltante y sobrante sin explicar exigen investigación; avería, solo desde RD$ 5,000.
- **Ajuste.** Hasta el tope (`tope_gerencia_rd` de `conteos.json`, RD$ 5,000) lo aprueba el mismo encargado; si ya tiene la referencia del SIC la teclea ahí y la diferencia queda **Ajustada**; si no, recibe «falta la referencia» hasta que la registre. Más del tope queda **propuesto**: GERENCIA y la función `aprobador_ajustes` reciben Aprobar / Rechazar (Aprobar vale desde el bot; Rechazar pide motivo en la mini app y devuelve la diferencia a quien decidió).
- **Investigación.** Va a la función `auditor` con 3 días hábiles (feriados y días sin recepción de `almacenes.json`). El auditor la toma (botón o mini app), recibe aviso el día hábil anterior al vencimiento y, si vence, él y `aprobador_ajustes` lo saben (la diferencia queda Vencida y sigue abierta). Cierra con hallazgo y acción: ajuste (nace con las mismas reglas del tope), traslado o nada.
- **En el WMS**, el recuento que midió la diferencia pasa a «Cerrado con Ajuste» con `FechaCierre` y el motivo, luego recibe la referencia en `ReferenciaERP_Cierre`; una investigación lo deja «Finalizado» con «En investigación (auditor, vence)» en el motivo. La REC queda «Existencia cerrada» en cuanto todas sus diferencias tienen salida: nada frena la recepción (la llegada es F5).
- `cierre_semanal/banco_copia_wms.py` lee una recepción completa así escrita con las funciones del propio cierre y comprueba que R12 da el veredicto correcto gracias a `FechaCierre`.

**Bancos:** `banco_diferencias.py` (reglas, los tres caminos del ajuste, la investigación con vencimientos) y `cierre_semanal/banco_copia_wms.py`.

## 11. Corte 2, F5 (19/10/2026): la llegada

Cuando el conteo de existencia termina (cuadre o no: desde el 29/10 el recuento no frena la llegada, sección 18), el encargado que atendió el turno recibe «Llegada lista para contar» y abre `/app/llegada/<rec>` (también desde `/app/llegadas`). Antes de eso la pantalla dice «Falta terminar el conteo de existencia (lo tiene X)».

- **A ciegas:** por producto se teclea lo recibido y lo averiado; no se muestra ni la factura ni lo esperado. Cada avería lleva su foto. «Guardar avance» deja la REC «Llegada en curso».
- **Confirmar recibido** exige todo contado y compara con lo esperado; **el servicio clasifica sin discutir** (desde el 21/10 la pantalla no pide marcar nada): **completa**, **incompleta** (falta mercancía) o **con sobrante** (llegó de más). El conduce firmado es obligatorio si falta mercancía o si algo vuelve en el camión. La única confirmación muestra lo que falta (sin cantidades), lo que llegó de más y los ceros.
- La REC queda **Recibida**; lo recibido se reparte por OC de la más vieja a la más nueva y viaja al WMS: `Cantidad_Recibida_Logistica` (Q), `Cantidad_Averiada` (K), el conduce en los documentos y una fila en `WMS_Logistica_Historial` igual a la que hoy escribe Logística. En el WMS, Logística la ve en solo lectura.
- **Incompleta:** Compras recibe el aviso por correo. **Lo que llega de más** (21/10) lo decide el almacén en la puerta, por producto: «Es bonificación: entra» (se recibe todo; Compras recibe el aviso para registrarla como oferta) o «No es bonificación: no se recibe» (se recibe lo esperado, lo demás vuelve en el camión, conduce obligatorio). Queda en la línea (`sobrante_tipo`) y en la REC; Compras ya no decide sobrantes retenidos.
- **No esperados:** al crear la REC, Compras recibe «No esperado» con Autorizar / Rechazar (autorizar vale desde el bot; rechazar pide motivo). El comentario de la línea cambia en el Detalle del WMS.
- Las REC recibidas siguen reservando la OC por lo recibido durante 30 días; la entrada al ERP la registra Compras en el WMS (corte 3 la traerá al servicio).

**Bancos:** `banco_llegada.py` (reglas, no esperados, bloqueo, incompleta con avería y conduce, sobrante con decisión); en Node, las copias en `recoger.test.js`.

## 12. Corte 2, F6 (20/10/2026): el catálogo de avisos completo y el resumen diario

- **Recordatorios y escalamientos** de los 16 eventos del plan (sección 7) con los plazos de `turnos/parametros/avisos.json` (`recordar_min`, `escalar_min`, `escalar_a` por rol o función); al atender se cancela lo pendiente y se editan los mensajes ya enviados. Se cambian sin tocar código; el servicio relee el archivo solo.
- **Resumen diario** a la hora de `resumen_diario_hora` (18:30), una vez por día: por correo a las funciones `compras` y `contabilidad` (y al rol FINANZAS) con una tabla por almacén y la lista de lo que sigue abierto; por Telegram a la función `aprobador_ajustes` (y al rol GERENCIA) con el texto corto. Los días sin recepción (sábado y domingo en `almacenes.json`) solo sale si hubo actividad. En esta PC los correos quedan en `turnos/datos/salida/` y además `resumen_<fecha>.html`. Para que salga, alguien tiene que tener esas funciones (en «Vínculos») con correo en el WMS o Telegram vinculado.
- **n8n:** el flujo `turnos/n8n/avisos_recepcion.json` (cómo importarlo y qué variables necesita: `turnos/n8n/README.md`). Solo entrega y devuelve el ID del mensaje; los botones siguen llegando al bot del servicio. Se prueba aquí con `node turnos/n8n/probar_flujo.js`.

**Bancos:** `banco_avisos.py` (el catálogo con reloj acelerado, el resumen con sus datos y su hora, el flujo de n8n).

## 13. Corte 2, F7 (20/10/2026): el WMS en solo lectura, la cola retirada y las pantallas de trabajo

**En el WMS.** Con el almacén en `miniapp`, la cola de llegadas del WMS ya no lista los turnos del servicio (ni en «En patio»): dice cuántos hay y deja solo los turnos sin QR. «Camión salió» de esos turnos se marca en la mini app. En Mis tareas, Ejecución y Logística, las REC del servicio y sus recuentos llevan la insignia «mini app» y se abren en solo lectura (el servidor ya lo negaba desde F2).

**En la mini app.** La cola tiene «En patio» con «Camión salió» (la hora llega a la REC y al historial de Logística, como por el QR). Y las pantallas de trabajo cambiaron de forma, no de reglas:
- un **rótulo de modo** arriba (ESTANTE · existencia, ESTANTE · recuento, CAMIÓN · llegada, DIFERENCIA · contra el SIC) con el turno, el almacén y el proveedor;
- el conteo (existencia, recuento y llegada) es **una lista con un producto abierto a la vez**: contador fijo «N de M contados» con barra, buscador por nombre o código, campo vacío con teclado numérico, −1/+1 solo para corregir, «+ Agregar suelto en otras presentaciones» con su factor y el total convertido, en la llegada los averiados con su foto obligatoria, y **«Guardar y siguiente»**: cada línea se guarda sola; el verde y el check salen cuando el servidor confirmó (verde = guardado, nunca «correcto»), se abre el siguiente sin contar; si falla, la línea queda en rojo «sin guardar» y se reintenta;
- **ceros y olvidos:** vacío = no contado («faltan N por contar», y Finalizar lleva al primero vacío); un cero muestra «en cero · ¿seguro?» en la misma línea; al finalizar o confirmar, una sola confirmación con la lista de los productos en cero («Volver a revisarlos» o «Confirmar»). Nada de esto mira el esperado ni el stock: la página no los trae;
- **la diferencia:** «Diferencia contra el SIC» (nunca «faltante grave»), la marca si el stock del SIC era negativo al iniciar, la evidencia (SIC al iniciar, primer conteo y quién, recuento y quién, la diferencia en unidades y RD$), el nivel según las reglas («Hasta RD$ 5,000: decide el encargado» / «Más de RD$ 5,000: aprueba gerencia»), los motivos como botones con los más usados primero y «Otro» con texto obligatorio, y las salidas con nombre («Ajustar en el SIC», «Mandar a investigación · 3 días hábiles») habilitadas después del motivo; si el motivo exige investigación, «Ajustar» queda desactivado y la pantalla dice por qué;
- **Telegram:** dentro de Telegram la acción principal va en el MainButton nativo y hay BackButton; los colores salen de `themeParams`; vibración háptica («success»/«error») o `navigator.vibrate` fuera de Telegram; tema claro y oscuro (también con `?tema=oscuro`).

**La navegación (21/10).** El inicio es **«Para usted ahora»**: las tareas de la persona por urgencia (lo que tiene a medias primero, después el camión que espera, el estante, el papel), cada tarjeta con el verbo y el contexto («Contar la llegada · Turno 3 · PLASTIFAR SA · 2 productos») abre su tarea; debajo **«Hoy en el almacén»** (cola, recepciones de hoy, conteos, llegadas listas, diferencias abiertas, con cantidad) y, al final, la administración para el ADMIN. Con más de un almacén hay un selector arriba, recordado en la sesión; las rutas y los botones ya no repiten el almacén. La **ficha de la recepción** (`/app/recepcion/<rec_id>`) enseña los pasos en orden (desde el 29/10: atención, conteo del estante, llegada del camión, salida, recuento si hizo falta, diferencias, entrada en el ERP), el actual resaltado y un botón principal al paso («Continuar la llegada», «Camión salió»); los avisos del bot abren la ficha o su paso. Las pantallas de tarea llevan el contexto arriba, solo la tarea en medio, una acción principal y lo secundario en «Más acciones». **Atrás siempre:** flecha en la cabecera fuera de Telegram, BackButton nativo dentro, cada pantalla con su dirección (tarea → ficha → inicio). `rutas.json` dice qué pantalla abre cada botón del bot y cada evento; `ficha.py` tiene las reglas de presentación, puras.

**Probar en esta PC:** `node turnos/banco_render.js` (el `captura.js` real con un DOM de mentira y las comprobaciones de la navegación), `turnos\.venv\Scripts\python turnos\banco_navegacion.py` (el día de trabajo del escenario: el inicio, la ficha en cada paso, atrás, el selector, los botones del bot), `banco_miniapp.py`, `banco_conteos.py`, `banco_llegada.py`, `banco_diferencias.py`, `banco_atencion.py`; y en el navegador, `turnos\.venv\Scripts\python turnos\escenario_capturas.py` arma un día de trabajo de mentira en `http://127.0.0.1:8099` (sesión por `/app/dev`), al tamaño de un celular. Las capturas están en `etapa-03/capturas-f7/` y el diccionario de datos en `etapa-03/diccionario.md`.

## 14. Corte 3, C2 (28/10/2026): la OC con QR y el aviso «voy de camino»

Plan: [etapa-04/plan.md](../etapa-04/plan.md). La OC no anuncia la llegada (55% se registran el día que el camión llega), así que el aviso lo da el chofer:

1. **Compras imprime la OC con QR desde el WMS** (Recepción → cola de llegadas → «Imprimir OC con QR»: busca el proveedor, elige la OC, se abre la impresión que sirve el servicio con las líneas del SIC, el QR y las instrucciones) y se la hace llegar al proveedor. Los enlaces de cada OC los crea el servicio cuando el WMS publica las OC esperadas y los devuelve en cada sincronización (por HTTP en `sincronizar`, por el puente en `estado/avisos.json`); el WMS los guarda en caché 6 h.
2. **El chofer escanea la OC al salir** (`/oc/<código>`): ve la OC y su mercancía, marca las otras OC que trae y toca «Voy de camino». La página pide la ubicación del celular (solo con HTTPS; si no la da, elige 30 min / 1 h / 2 h / más tarde) y el servicio calcula la hora estimada de llegada contra la ubicación del almacén (`almacenes.json`: `ubicacion`, por almacén); se guardan la distancia y la hora, nunca las coordenadas. Dos avisos del mismo proveedor en 30 minutos son el mismo camión.
3. **El almacén lo ve:** la TV suena y lo muestra como «en camino» con la hora del aviso, la llegada estimada, las OC y la mercancía; los ALMACEN reciben `viaje.en_camino` (Ver → la mini app: «Preparar la llegada», con las OC y sus productos); la TV lista además las «OC emitidas» con su posible llegada.
4. **No asegura turno:** al llegar, el chofer escanea el QR de la puerta como siempre y ese turno cumple el viaje («llegó, turno N»). Si el día cierra (cierre + 2 h) sin turno, el viaje vence y se avisa. El chofer o el encargado pueden cancelar el aviso.

Lo que falta para que funcione con choferes reales: la dirección pública con HTTPS (P2) y que Compras emita la OC antes del despacho (P1). Las coordenadas de cada almacén van en `almacenes.json` (`"ubicacion": [lat, lon]`); sin ellas la hora solo sale a mano.

**Probar en esta PC:** `turnos\.venv\Scripts\python turnos\banco_viajes.py` (62: reglas puras, enlaces, la página, el viaje con una y con varias OC, la hora por ubicación y a mano, la TV, la mini app, el turno que lo cumple, cancelar, vencer, los enlaces por sincronizar, el QR y la OC impresa), `banco_citas.py`, `banco_corte11.py`; `node --test "pruebas_wms/*.test.js"` (la lista de OC para imprimir); y el escenario (`escenario_capturas.py`): `oc_chofer`, `oc_avisado` y `tv` con FUNDAS en camino.

## 15. Corte 3, C3 (28/10/2026): el conteo provisional

**Qué es:** cuando el chofer avisa «voy de camino» (C2), el servicio crea un conteo **provisional** (`PRV-yyyyMMdd-HHmm-NNN`, `rec.conteo` con `provisional = 1` y sin REC) con un renglón por master de las OC del viaje. El almacén lo toma desde el aviso del viaje (botón «Tomar el conteo») o desde la página del viaje («Contar ahora (provisional)») y lo cuenta con las pantallas de siempre, con el rótulo PROVISIONAL · hasta que llegue el camión. Terminarlo no evalúa nada: queda a la espera del camión. **Nunca viaja al WMS.**

**Cuando llega el camión:** el turno del QR cumple el viaje; en la pantalla del turno los productos de las OC del viaje vienen marcados; al crear la REC el servicio relee el stock del SIC de los masters de la REC:
- igual al de la foto del provisional → el conteo de la REC (mismo id que la REC) **hereda** la foto y lo contado, línea por línea; si el provisional estaba terminado y cubre todas las líneas, se finaliza solo con el perfil de quien contó (menores, mayores y recuento como siempre; copias `conteo.foto_sic` y `conteo.capturado` al WMS); si estaba a medias, queda Iniciado a nombre de quien lo tenía. El provisional queda **Confirmado** (`heredado_por`) y el conteo de la REC dice `heredado_de`;
- cambió → el provisional queda **Cancelado** (`descartado_motivo = "stock cambió: <master> <foto> → <ahora>"`) y la REC nace con un conteo nuevo avisado al equipo, como siempre;
- también se descarta si estaba tomado pero sin iniciar, si el encargado cancela el viaje o si el viaje vence (cierre + 2 h).

**Dónde:** `conteos.py` (`lineas_provisional`, `comparar_stock`, `motivo_descarte`, `texto_provisional`), `existencia.py` (`nacer_provisional`, `nacer(…, viaje_id)`, `descartar_provisional`, la herencia), `repositorio_rec.py` (`provisional_de_viaje`, `heredar_conteo`, `cerrar_provisional`), `viajes.py` (el provisional nace con el aviso y muere con el viaje), `miniapp.py` y las plantillas `conteo.html`, `viaje.html`, `turno.html`, `conteos.html`. SQL: `sql/010_conteo_provisional.sql` (correr `preparar_base.py` en la base real).

**Probar en esta PC:** `turnos\.venv\Scripts\python turnos\banco_conteos.py` (sección 10: nace, se toma desde el botón, se cuenta, se confirma, se descarta por stock, por no iniciado, por cancelación y por vencimiento; nada viaja al WMS; el resumen no lo cuenta).

## 16. Corte 3, C4 (28/10/2026): la entrada del ERP ligada a la REC

**Qué es:** Compras sigue registrando la recepción de compra en el SIC, pero ahora pone el **id de la REC en Referencia** (cabe: 25 caracteres). Cada 10 minutos el servicio lee del SIC (solo SELECT, en DPE y en Optimar) las recepciones «Completa» que citan una REC recibida o alguna de sus OC y **liga** la REC: por referencia, o por OC cuando hay una sola recepción del proveedor en la sucursal del almacén con fecha ≥ la de recibida y ninguna otra REC la reclama (con dos candidatas no se liga: nunca a ciegas). Al ligarse: la reserva de la OC termina (ajuste 8 de §13 del corte 2), la copia `rec.entrada_erp` deja en el WMS la columna P (`EntradaERP_Datos`, con el `entryID` como lo teclea Compras), la Q «Exportado ERP» y una fila del historial de Logística, y quien recibió lo sabe. Si pasan N días hábiles (`entradas.json`: `dias_habiles`, 2) sin ligarse, Compras recibe la tarea `entrada.pendiente` (recordatorio 24 h, escalamiento al `aprobador_ajustes` a las 72 h) con el id para copiarlo en Referencia; se cierra sola al ligarse.

**Dónde:** `entradas.py` (reglas puras `sql_entradas`, `ligar`, `vence_aviso`, `datos_entrada_erp` y el proceso `Entradas.revisar`), `repositorio_rec.py` (`recs_sin_entrada`, `entradas_ligadas`, `ligar_entrada`, `marcar_entrada_avisada`; `recs_abiertas_servicio` ya no reserva lo ligado; `crear_rec` guarda `viaje_id`), `correr.py` (cada 10 minutos), `ficha.py` (paso «Entrada en el ERP»), `resumen.py` (REC recibidas sin entrada), `avisos.json` y `rutas.json` (`entrada.pendiente`, `entrada.ligada`); en el WMS, `Controller_Turnos.js` (`_turnosAplicarEntradaERP_`) y `Turnos_Logica.js` (`turnosEntradaErpParaHeader`). SQL: `sql/011_entrada_erp.sql` (correr `preparar_base.py` en la base real).

**Probar en esta PC:** `turnos\.venv\Scripts\python turnos\banco_entradas.py` (reglas puras; ligar por referencia y por OC; la ambigüedad; la reserva que termina; la copia; la tarea a Compras a los 2 días hábiles y su cierre; el fin de semana; la REC con `viaje_id`; el resumen; `sincronizar`) y `node --test "pruebas_wms/*.test.js"`.

## 17. Corte 3, C5 (28/10/2026): las diferencias se deciden en el WMS

**Qué es:** el recuento sigue confirmando las diferencias como en F4, pero decidirlas (motivo y salida), aprobar o rechazar el ajuste, registrar la referencia del SIC y tomar o cerrar la investigación se hace en el WMS, en la PC: Recepción → pestaña **Diferencias**. La mini app y Telegram siguen avisando y mostrando (plazos, recordatorios y escalamientos iguales), pero no gestionan: sus botones solo abren la diferencia para verla.

**Cómo viaja:** el WMS manda la acción con el `UsuarioID` de su sesión. Por HTTP, `POST /api/v1/diferencias/<id>/decidir`, `/api/v1/ajustes/<id>/aprobar|rechazar|referencia`, `/api/v1/investigaciones/<id>/tomar|cerrar` (clave de la API), y el servicio contesta al momento con la fila. Por el puente DRIVE (clon), `decisiones/<clave>.json`; el puente la aplica y deja el resultado en `estado/avisos.json` (`decisiones`), que `turnosRecoger` guarda en caché y la pantalla sondea. En los dos casos el servicio aplica la misma función de siempre (`diferencias.aplicar_decision` → `resolucion.*`) y vuelve a comprobar el permiso: quien contó no decide, gerencia aprueba más de RD$ 5,000, la referencia tiene forma de documento, el auditor investiga.

**La pestaña `WMS_Diferencias`:** una fila por diferencia (columnas en `Turnos_Logica.js`, `TURNOS_DIFERENCIAS_COLUMNAS`), la escribe el servicio con la copia `diferencia.fila` en cada cambio de estado (idempotente por DifID). El módulo la lee; para la evidencia usa `WMS_Conteos_Detalle` (stock del SIC, conteo, recuento). No se edita a mano.

**Dónde:** servicio: `diferencias.py` (`fila_wms`, `aplicar_decision`), `resolucion.py` (`_copiar`, avisos sin botones), `servicio.py` (la API), `puente.py` (`procesar_decisiones`), `miniapp.py` y `diferencia.html` (solo lectura); WMS: `Controller_Diferencias.js`, `View_Diferencias.html`, `JS_Diferencias.html`, `Turnos_Logica.js`, `Controller_Turnos.js` (copia y transportes), `WMS_Setup.js` (la pestaña), `View_Recepcion.html` y `JS_Turnos.html` (la tercera pestaña).

**Probar en esta PC:** `turnos\.venv\Scripts\python turnos\banco_diferencias.py` (todo por la API, con permisos y avisos) y `node --test "pruebas_wms/*.test.js"`.

## 18. Corte 3, C6 (29/10/2026): el recuento no frena la recepción; sin montos para el piso

**Qué es.** En la vida real el recuento se hace después de recibir la mercancía del proveedor, o al día siguiente: no es un paso para terminar la recepción. Desde el 29/10 la llegada se habilita cuando termina el **conteo del estante** (el primero de la cadena), cuadre o no; el recuento nace igual (otra persona, a ciegas, solo las líneas con diferencia relevante), pero queda como tarea aparte con su trazabilidad: de qué conteo nació y por qué, quién lo tomó, cuándo lo inició y quién lo finalizó. Si el recuento (o la decisión de la diferencia) llega cuando la REC ya está «Recibida», la REC **no retrocede** a «Existencia …»: el cierre de existencia queda en el historial (`movimiento`, acción `existencia`).

**Dónde se ve.** La ficha de la recepción tiene ahora siete pasos, en este orden: atención, conteo del estante, llegada del camión, salida del camión, **recuento** (omitido «no hizo falta» si el conteo cuadró; actual si está por tomar, tomado o iniciado; hecho con «n con diferencia» o «cuadró»), diferencias, entrada en el ERP. El camión manda: con la llegada lista, el botón principal es «Contar la llegada» aunque el recuento siga por tomar; el recuento dice «no frena la llegada» mientras el camión no se haya recibido. La pantalla del recuento abre con **«Por qué existe»**: el conteo que lo originó y quién lo hizo, cuántos productos, cuándo nació, quién lo tomó, cuándo se inició y finalizó; y si la REC ya se recibió, si la entrada del ERP ya está ligada (si no, lo que llegó puede no estar aún en el stock del SIC). El aviso `conteo.recuento` se recuerda a las 4 horas y escala al ADMIN a las 24 (`avisos.json`), no a los 10 y 30 minutos.

**Sin montos para el piso.** Ningún operario ve el dinero de una diferencia: la mini app muestra solo cantidades (resultado del conteo, lista de diferencias, la diferencia con «por su monto, la decide el encargado / la aprueba gerencia» sin la cifra, «Ajuste en el SIC» sin RD$), los textos al finalizar y los motivos del Header del WMS («Diferencias menores (n renglones) cerradas sin ajuste», «Reenvío n/3: n renglones con diferencia relevante, a recuento (no frena la llegada)») van sin RD$, y los avisos de Telegram al piso (diferencia por decidir, referencia, investigación) dicen producto y cantidad. El RD$ sigue donde se decide: la pestaña `WMS_Diferencias` y el módulo Diferencias del WMS (`ImpactoRD`), el aviso a gerencia para aprobar («Ajuste RD$ …»), el acumulado de menores al auditor y el resumen gerencial.

**Dónde está.** `llegada.py` (`habilitada` mira el primer conteo; «Con diferencia» y «Recontado» cuentan como terminado), `existencia.py` (`avisar_lista` al terminar el conteo del estante; `ver` trae el conteo padre), `repositorio_rec.py` (`_mover_rec_existencia`), `conteos.py` y `diferencias.py` (textos), `ficha.py` (los siete pasos), `conteo.html`, `diferencia.html`, `diferencias.html`, `parametros/avisos.json`.

**Probar en esta PC:** `banco_conteos.py` (la REC se recibe con el recuento por tomar; el recuento tardío no la devuelve; la pantalla del recuento y la ficha), `banco_navegacion.py` (los siete pasos y el camión que manda), `banco_llegada.py` (la regla pura).

## 19. Corte 3, C7 (29/10/2026): la foto del SIC en cada conteo y el teórico del recuento

**La foto.** Cada conteo toma su propia foto de stock y costo del SIC al iniciarse: el de existencia, cada recuento (el día que se haga; nunca reutiliza la del padre) y el provisional. El provisional conserva la suya y sigue valiendo otro día si el SIC no cambió: al confirmarse el turno en planta se vuelve el conteo padre (sección 15); si el SIC cambió, se descarta como siempre.

**El teórico del recuento.** Como el recuento se hace después de recibir (sección 18), en el estante ya está la mercancía del camión y el SIC todavía no la tiene mientras Compras no registre la entrada. Por eso, al iniciar un recuento, el servicio toma la foto del SIC **y** suma lo recibido por REC del servicio («Recibida») cuya entrada todavía no está ligada en el SIC (recibido más la bonificación que entró), por producto y almacén: teórico = foto + recibido sin entrada; diferencia = físico − teórico. Queda guardado con la foto (`conteo_linea.recibido_sin_sic` y `sin_sic_detalle`: REC, cantidad y fecha), así que la evidencia no cambia aunque la entrada se ligue después. Banco: SIC 35, primer conteo 50, llegan 100 sin entrada, recuento 150 → +15; el mismo caso con la entrada ya ligada (el SIC dice 135) → +15 sin nada que sumar.

**El aviso.** Quien recuenta ve, en el producto, «De este producto llegó mercancía que todavía no está en el SIC. Cuéntela también: el sistema la toma en cuenta», sin cantidades ni la REC. El detalle con cantidades va a la evidencia: la ficha de la diferencia en la mini app (recibido sin entrada, teórico y el detalle por REC) y la pestaña `WMS_Diferencias` del WMS (columnas `RecibidoSinSIC` y `SinEntradaSIC`, al final; el módulo Diferencias las muestra en el detalle). La copia `conteo.foto_sic` lleva `recibido_sin_sic` por línea.

**Dónde:** `repositorio_rec.py` (`recibido_sin_sic`, `guardar_foto_sic`), `existencia.py` (`iniciar`), `conteos.py` (`evaluar`, `detalle_sin_sic`, `texto_sin_sic`), `diferencias.py` y `resolucion.py` (la evidencia), `conteo.html`, `diferencia.html`, `sql/012_recibido_sin_sic.sql`; WMS: `Turnos_Logica.js`, `Controller_Diferencias.js`, `JS_Diferencias.html`. **Probar:** `banco_conteos.py` (sección 11) y Node.

## 20. Corte 3, C8 (29/10/2026): el QR de la OC con código al azar, huella y revocación

**La dirección** es `/oc/<número de OC>-<código>`: el número solo sirve para leerlo; lo que vale es el código (`secrets.token_urlsafe(12)`, 16 caracteres). El servicio guarda **solo la huella SHA-256** del código (`turnos.oc_enlace.codigo_hash`) y compara con `hmac.compare_digest`. Otro número de OC con el mismo código, el número sin código o un código recortado dan la misma página «Esta dirección no existe», sin decir si la OC existe; el límite de intentos por IP es el mismo de la puerta (`lim_form_min` por minuto). Si la OC está cerrada o recibida completa en el SIC, la página dice «Esta orden ya fue recibida» y no deja avisar.

**Un código por OC.** El código viaja en claro **una sola vez**, al nacer, como copia `oc.enlace` (`{orden, almacen, url, creado_en, revocaciones, revocado}`), y el WMS lo conserva en la pestaña `WMS_OC_Enlaces` (una fila por OC y almacén); reimprimir usa esa dirección, así que da el mismo QR. `sincronizar` y `estado/avisos.json` ya no mandan la lista de enlaces. Si el código se filtra, se **revoca desde el WMS** (módulo «Imprimir OC con QR» → «Nuevo QR»): por HTTP `POST /api/v1/oc/revocar` y por el puente `decisiones/<clave>.json` con `accion: oc_revocar`; nace otro código, el viejo deja de abrir al instante y la dirección nueva llega al WMS (al momento por HTTP, con la próxima recogida por DRIVE). Los enlaces anteriores (`/oc/<código>`) dejaron de valer con el script `013_oc_enlace_huella.sql`: nacen de nuevo con el formato nuevo en la siguiente sincronización de proveedores, y los QR impresos antes del 29/10 hay que reimprimirlos.

**Lo que ya funcionaba así desde el 28/10:** el código era al azar (12 caracteres, no el número de OC), un código inventado o recortado daba 404 sin pistas y el límite por IP ya aplicaba. Lo nuevo es el número de OC en la dirección, la huella en vez del código, la revocación, la página de la orden recibida y las pruebas.

**Dónde:** `viajes.py` (`codigo_nuevo`, `partir_direccion`, `copia_enlace`, `revocar_enlace`, `Viajes.revocar`, `_oc_recibida`), `almacen.py` (`huella_codigo`, `oc_enlace_asegurar`, `oc_enlace_revocar`, `oc_enlace_por`), `servicio.py` (las rutas `/oc/…` y `/api/v1/oc/revocar`), `puente.py`, `no_existe.html`, `sql/013_oc_enlace_huella.sql`; WMS: `Turnos_Logica.js` (`TURNOS_OC_ENLACES_COLUMNAS`, `turnosFilaOcEnlace`), `Controller_Turnos.js` (`_turnosAplicarOcEnlace_`, `_turnosOcEnlaces_`, `turnosOcRevocar`, los transportes), `JS_Turnos.html`, `WMS_Setup.js`. **Probar:** `banco_viajes.py` (secciones 2, 3, 8 y 10) y Node.

## 21. Corte 3, C9 (29/10/2026): varios camiones del mismo proveedor el mismo día

**El problema.** El turno de la puerta se ligaba al viaje avisado por proveedor, almacén y día, el más viejo primero: con dos camiones de PLASTIFAR, el primero en llegar se llevaba el viaje (y el conteo provisional) del otro, y dos avisos del mismo proveedor en menos de 30 minutos se juntaban en un solo viaje aunque fueran camiones distintos. Además, el teórico con lo recibido sin entrada en el SIC (C7) solo cubría el recuento: el primer conteo del segundo camión habría mostrado como sobrante lo que el primero dejó en el estante.

**Identificar.** Si el proveedor elegido en la puerta tiene viajes en camino ese día, el formulario pregunta «¿Qué orden de compra trae?» con las OC avisadas (`GET /t/…/empresas` trae `en_camino` por proveedor: OC y hora del aviso, sin ids) y la opción «Ninguna de estas». El turno guarda `ocs_declaradas` y cumple el viaje que contiene alguna de esas OC (`viajes.elegir_viaje`); con «ninguna», ninguno; sin respuesta, el más viejo del proveedor, como antes. `viaje.ligado_por` dice cómo se ligó (`puerta:oc`, `puerta:proveedor` o el id de quien lo corrigió). El aviso `turno.nuevo` dice qué OC declaró.

**Confirmar.** En la pantalla del turno (mini app), antes de crear la REC, el encargado ve el viaje ligado y los otros en camino del proveedor, con lo que dijo el chofer en la puerta, y puede cambiarlo o dejarlo sin viaje (`POST /app/turno/<id>/viaje`, `Atencion.cambiar_viaje` → `Viajes.reasignar`): el viaje que tenía vuelve a «en camino» para que otro camión lo cumpla. Con la REC creada ya no se cambia.

**Separar.** Dos avisos del mismo proveedor en menos de 30 minutos se juntan solo si repiten alguna OC o vienen del mismo teléfono (la huella); con OC distintas desde teléfonos distintos son dos viajes, cada uno con su conteo provisional. La página de la OC muestra solo el viaje que trae esa OC.

**Conciliar.** Lo recibido por REC sin entrada ligada en el SIC se suma al teórico de **todo** conteo (existencia, provisional y recuento), no solo del recuento, con el mismo aviso a quien cuenta y la misma evidencia (`RecibidoSinSIC`, `SinEntradaSIC`, el detalle con la REC, la cantidad y la fecha). Para no sumarlo dos veces cuando Compras registra la entrada: si al iniciar hay mercancía pendiente, el servicio da primero una vuelta del ligado (`Entradas.revisar`) y vuelve a medir; lo que ya está en el SIC queda ligado y sale de lo pendiente (está en la foto). La foto y lo pendiente se fijan en el mismo instante y no cambian después, así que una entrada posterior no toca la evidencia. Queda en manos de Compras lo que el SIC tiene pero no se puede ligar (dos candidatas). El conteo de la REC que hereda un provisional conserva lo pendiente de cada línea y lo mide para las líneas nuevas.

**Dónde:** `viajes.py` (`fusionable`, `elegir_viaje`, `cumplir_con_turno`, `reasignar`, `alternativas`, `en_camino_de`), `almacen.py` (`viajes_abiertos`, `viaje_abierto_con_oc`, `viaje_desligar`, `ocs_declaradas` en el turno), `servicio.py` (`POST /t/<puerta>` y `/empresas`), `atencion.py` (`cambiar_viaje`), `miniapp.py` (`/turno/<id>/viaje`), `existencia.py` (`_recibido_sin_sic`), `repositorio_rec.py` (`heredar_conteo`), `recepcion.py` (`texto_turno_nuevo`), `plantillas/turno.html`, `plantillas/app/turno.html`, `sql/014_turno_ocs_viaje_ligado.sql`. **Probar:** `banco_viajes.py` (secciones 1 y 11) y `banco_conteos.py` (sección 12).

## 22. La TV dividida por tipo de orden (30/10/2026)

**Por qué.** La pantalla anterior mezclaba en una sola agenda por franjas todo lo que se esperaba; se leía apretado y no distinguía de un vistazo qué era un aviso del chofer, una cita, una costumbre o un camión sin cita. El rediseño sigue el estilo de la «Torre de Control» (tarjetas con los números del día y una sección por tipo), con la maqueta aprobada en `planificacion/etapa-04/maquetas/pantalla-tv.html`.

**Qué muestra** (`turnos/plantillas/pantalla.html`, 1920×1080): arriba, seis tarjetas (en atención, en espera con el tiempo del más antiguo, en camino con la próxima llegada, con cita hoy = pactadas + probables, atendidos hoy con los que siguen en el patio, sin cita hoy); el **llamado** sigue siendo la franja verde grande con sonido, ahora con la empresa; la columna izquierda es para los choferes (en atención y en espera con el número grande, la empresa, la hora y los minutos); la del medio, **En camino** (el chofer avisó: OC, hora del aviso, llegada estimada, distancia, estado) y **Con cita hoy** (origen `acordada`: hora pactada y nota; vacía hasta que exista la fuente de citas, decisión P1); la derecha, **Probables hoy** (origen `habitual` con su franja y frecuencia, o `por_oc` con el plazo), **Llegaron sin cita** y **OC emitidas · posible llegada**; abajo, la línea del día (franjas con su carga, la actual resaltada, «llena» en rojo), lo de mañana y los avisos del almacén. Sin pestañas: la TV no se toca; una lista que no cabe rota cada vuelta (10 s) con «+n más · i de k». Tema claro por omisión y `?tema=oscuro` para el oscuro.

**Datos.** El JSON de `/pantalla/<…>/datos` es el mismo más `proveedor` en cada turno de `en_espera`, `en_atencion` y en `llamado` (nombre del proveedor o lo que escribió el chofer; nunca chofer, placa ni factura) y `en_patio` (atendidos sin salida). Las secciones se arman en el navegador a partir de `agenda.franjas[].esperados[]` por `origen`. **Probar:** `banco_corte11.py` sección 9.

**02/11: los proveedores como botones y la ventana del detalle.** Las tablas cargaban la pantalla y en resoluciones menores se cortaban. Ahora cada sección (en atención, en espera, en camino, con cita, probables, sin cita, OC emitidas) muestra un botón por proveedor con el nombre y una pista corta (turno y minutos, «llega ~HH:MM», «habitual · 12:26–16:25», «OC … · en 2–4 días»); al tocarlo se abre una ventana con el detalle: estado, horas, por qué se espera, y cada OC con sus productos y cantidades (`ocs_detalle`: todas las OC del viaje avisado, o todas las abiertas del proveedor que mandó el WMS; los turnos llevan `ocs`, las OC que el chofer declaró en la puerta). La ventana se cierra con ✕, Escape o tocando fuera, y sola a los 45 s (en la TV nadie la cierra). La página se diseña a 1920×1080 y se escala sola a la pantalla que la muestre (`.escenario` con `transform: scale`), así en una PC o celular se ve completa. Para capturas y pruebas, `?abrir=n` abre el detalle del botón n-ésimo. Las listas que no caben siguen rotando con «+n más».

**02/11, el detalle del turno y «En camino».** La ventana de un turno (en espera o en atención) muestra la empresa, el **chofer y la placa** (decisión del 02/11: antes la TV no los daba; la factura sigue sin salir), la llegada y la espera, el viaje avisado si lo hubo (hora del aviso, llegada que se esperaba, OC) y las OC que el chofer dijo traer con sus productos y cantidades; si no marcó ninguna, todas las OC abiertas del proveedor según el WMS. Un proveedor que ya registró su turno sale de **En camino** (está en espera o en atención): la sección y su contador muestran solo a los que faltan por llegar.

**02/11, la puerta ofrece las OC aunque no haya aviso.** Hasta hoy la pregunta «¿Qué orden de compra trae?» salía solo si la empresa había avisado «voy de camino». Ahora `GET /t/…/empresas` trae por empresa `ocs`: sus últimas 5 OC abiertas (de la lista que manda el WMS, la más nueva primero, número y fecha), y la puerta las ofrece siempre, con las avisadas primero si las hay y «Ninguna de estas». Lo marcado queda en `ocs_declaradas` del turno aunque no cumpla ningún viaje, la TV lo muestra en el detalle con sus productos, y la pantalla del turno de la mini app lo dice («En la puerta el chofer marcó la OC …») y premarca sus productos al crear la REC, igual que con las OC de un viaje avisado.

**02/11, la mercancía de la OC cuando el WMS no la mandó.** El WMS manda en `esperadas` solo las OC dentro de la ventana de días del proveedor (su P90 de `llegadas.json`, o 30 días); una OC fuera de esa ventana llega sin productos (el caso de MEGAPLAX, proveedor 26, OC 10102394 del 27/10: el detalle de la TV decía «sin detalle de productos»). Ahora la página del chofer, el viaje al avisar y el detalle del turno en la TV completan esas OC con las líneas del SIC (`Viajes.productos_sic`: artículo, descripción, lo que falta por entregar, unidad; solo SELECT, como la OC impresa). Sin SIC, se quedan como antes.

## 23. El cambio de IP de la PC y los QR de las OC (30/10/2026)

**El problema.** El QR de la OC lleva la dirección completa del servicio (`http://<IP>:8080/oc/<orden>-<código>`) y el servicio guarda solo la huella del código, así que cuando el router le cambia la IP a la PC no puede reemitir las direcciones guardadas en `WMS_OC_Enlaces`: el botón «Imprimir» del WMS abría la IP vieja y había que revocar cada OC («Nuevo QR») y reimprimirla.

**La solución.** El WMS, al leer `WMS_OC_Enlaces` para el módulo «Imprimir OC con QR» (`_turnosOcEnlaces_`), cambia el origen de cada dirección por el `TURNOS_URL` actual y conserva la ruta `/oc/<orden>-<código>` (`turnosEnlaceConBase` en `Turnos_Logica.js`, con prueba en Node). Como el servicio dibuja el QR con su `TURNOS_BASE_URL` del momento (`viajes.para_imprimir`), reimprimir después de un cambio de IP da un QR que abre, sin revocar nada. Lo que sigue haciendo falta tras un cambio de IP es lo de la guía §1.5: `preparar.py --actualizar-ip`, `qr.py`, `qr.py --tv`, reiniciar servicio y puente, reimprimir los QR de las puertas, apuntar la Mini PC a la dirección nueva, y reimprimir las OC que estén en uso. **La IP viaja sola** (30/10, clon @98): el servicio manda su dirección en cada vuelta (`base_url` en la respuesta de `sincronizar` por HTTP y en `estado/avisos.json` por el puente); el WMS la valida (`turnosBaseServicio`: `http(s)://host[:puerto]`, sin barra final), la guarda en la propiedad `TURNOS_URL_SERVICIO` cuando cambia y la usa para los enlaces de las OC antes que `TURNOS_URL` (que queda de respaldo y es la que usa el transporte HTTP). Así, tras un cambio de IP, basta reiniciar servicio y puente: en la vuelta siguiente del WMS los enlaces ya salen con la IP nueva. Probado con la OC 10102396 el 30/10 (con la propiedad a mano) y en Node (la propiedad se fija al recoger por Drive).
