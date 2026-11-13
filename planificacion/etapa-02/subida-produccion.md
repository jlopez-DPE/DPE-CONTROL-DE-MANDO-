# Etapa 2 · Corte 1 · Paso a producción (no ejecutado)

Estos pasos **no se ejecutaron**: son el guion para cuando el corte esté probado en el clon y aprobado.

**Orden obligatorio:** cierre → servicio en el servidor → WMS → QR. Cada paso dice cómo verificarlo y cómo volver atrás.

**Por qué el orden:**
- El exportador del WMS copia toda pestaña `WMS_*` a la instantánea, y el cierre detiene la carga si llega una pestaña sin declarar (E1b, sección 5). Por eso el cierre va **antes** que la pestaña.
- El WMS no puede recoger turnos hasta que el servicio exista con su dirección pública.
- Los QR se pegan en las puertas cuando todo lo anterior funciona.

---

## Paso 0 · Antes de empezar

- [ ] **Pruebas en verde** en la rama `corte-1-turnos`: los bancos de Python y `node --test "pruebas_wms/*.test.js"` (ver `resultados-pruebas.md`).
- [ ] **Recorrido manual en el clon aprobado,** con los casos del plan (sección 8).
- [ ] **Cuotas medidas.** En el editor del WMS de producción, «Ejecuciones»: medir cuánto dura cada `exportarInstantaneaADrive` (corre cada ~10 min).
  - Sumarle unos 24 min por día hábil de la recogida de turnos (plan, sección 10).
  - Confirmar que el total queda bajo el límite diario de tiempo de disparadores de la cuenta que implementa.
- [ ] **Servidor de la empresa disponible,** con HTTPS y una dirección que Google (para `UrlFetchApp`) y los celulares de los choferes puedan alcanzar.
- [ ] **Correos:** decidir quiénes son los usuarios `COMPRAS` de cada almacén en `WMS_Usuarios` de producción. El rechazo sin OC les escribe.

### Paso 0b · Ajustes de control del corte 2, antes de producción (revisión del informe del 20/10/2026)

Decididos el 20/10/2026 al revisar el informe de evidencia. **No se implementan en modo prueba:** se construyen y se prueban en el clon antes de la subida, con sus bancos, y mientras tanto el servicio sigue como está. Detalle técnico en `etapa-03/plan.md`, sección 13.

- [ ] **1. Función `encargado` por almacén.** Atiende turnos, decide diferencias y cuenta la llegada. El rol `ALMACEN` del WMS deja de bastar para eso: hace falta la función, asignada en «Vínculos» con sus almacenes. Y **nunca decide una línea que él mismo contó o recontó**: el servicio lo rechaza.
- [ ] **2. El auditor no investiga lo suyo.** No puede tomar una investigación de una diferencia en la que contó, recontó o decidió.
- [ ] **3. Quien aprueba un ajuste de más de RD$ 5,000 no puede ser quien lo propuso.**
- [ ] **4. Función `admin_recepcion`.** Los `ADMIN` del WMS no tienen poderes especiales en el servicio (cancelar, dar códigos, asignar funciones, actuar en cualquier almacén) si no tienen esta función.
- [ ] **5. Escalamientos a `supervisor_recepcion` del almacén**, nunca a todos los ADMIN: `escalar_a` de `avisos.json` pasa a esa función, resuelta por almacén; si un almacén no tiene supervisor, el escalamiento queda anotado como sin destinatario y sale en el resumen diario.
- [ ] **6. `recuento_misma_persona` apagado en producción,** con una comprobación al arrancar: si el servicio arranca en producción (dirección `https://`, o `TURNOS_ENTORNO=produccion`) con ese parámetro encendido, no arranca y lo dice.
- [ ] **7. Stock negativo en la foto del SIC:** la línea queda marcada (en el servicio, en la pantalla y en la copia al WMS) y esa diferencia **no puede atribuirse a `ERROR_CONTEO`**.
- [ ] **8. Corte 3: la reserva de la OC termina con la entrada del SIC.** Una REC recibida deja de reservar la OC cuando su entrada del ERP queda vinculada a la referencia, no a los 30 días; los 30 días quedan solo como tope de seguridad.

---

## Paso 1 · Cierre (esta PC)

**Qué cambia:**
- `cierre_semanal/extraer_wms.py` declara `WMS_Recepcion_Llegada` en `OPCIONALES` y su llave `TurnoID` en `LLAVES`;
- `cierre_semanal/DICCIONARIO_DATOS.md` documenta la pestaña nueva;
- `cierre_semanal/banco_llegadas.py` es el banco de esta regla.

**Hacer:**
1. Llevar a `master` el commit «Cierre: WMS_Recepcion_Llegada declarada como pestana opcional» (puede ir solo, antes que el resto).
2. Correr los bancos:

   ```powershell
   python cierre_semanal\banco_llegadas.py
   python cierre_semanal\banco_extraccion.py
   ```

3. Dejar correr una vuelta normal del cierre y confirmar que la extracción del WMS sigue en `ok`.

**Volver atrás:** revertir ese commit. No tiene efecto mientras la pestaña no exista en producción.

---

## Paso 2 · Servicio de turnos en el servidor

**Hacer:**
1. **Instalar:** copiar la carpeta `turnos/` al servidor sin `.venv`, `datos`, `qr` ni `.env`. Instalar Python 3.14 y crear el entorno:

   ```bash
   python -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

   En Windows, `.venv\Scripts\python`.
2. **Configurar `.env` en el servidor** (corriendo `preparar.py`, o a mano):
   - `TURNOS_API_CLAVE`: **una clave nueva para producción**, distinta de la de pruebas;
   - `TURNOS_BASE_URL`: la dirección pública con `https://`;
   - `TURNOS_HOST=127.0.0.1` y `TURNOS_PROXY=1` si va detrás de un proxy con HTTPS (nginx, IIS, Caddy). Con `TURNOS_PROXY=1`, la IP para los límites sale de `X-Forwarded-For`;
   - `TURNOS_SECRETO` (corte 1.1): lo crea `preparar.py`; firma la cookie del turno del chofer. Distinto del de pruebas;
   - `TURNOS_PUENTE_DIR`: **no se define**. El puente DRIVE es solo de pruebas.
3. **Servicio del sistema:** dejar `correr.py` como servicio que arranca solo (systemd en Linux; NSSM o el Programador de tareas en Windows).
4. **Proxy con HTTPS:** que pase todo a `127.0.0.1:8080`, con un límite de cuerpo de al menos 26 MB (25 MB de fotos por envío desde el 15/10).
4b. **Parámetros (corte 1.1):** copiar `turnos/parametros/` (`almacenes.json` con los horarios ya cargados, `duraciones.json`, `llegadas.json`). Validar con `python turnos/parametros.py`. La recalibración semanal corre dentro del servicio, sin tarea aparte.
5. **Respaldo:** respaldar todos los días `datos/turnos.sqlite`. Lleva fotos de facturas, así que va a un lugar privado.
6. **Verificar:**
   - `https://<dirección>/api/v1/salud` sin la clave → 401;
   - con la clave → 200;
   - el formulario de una puerta abre desde un celular con datos móviles (fuera de la red de la empresa).

**Volver atrás:** detener el servicio. El WMS solo deja de recibir turnos nuevos: la cola muestra «servicio sin respuesta».

---

## Paso 3 · WMS de producción

**Archivos que se suben** (desde una carpeta «producción + cambios», como en las subidas 125, 126 y 127):

| Archivo | Cambio |
|---|---|
| `Turnos_Logica.js`, `Controller_Turnos.js`, `View_Turnos.html`, `JS_Turnos.html` | Nuevos |
| `View_Recepcion.html` | Pestañas «Cola de llegadas» y «Recepción sin turno» |
| `Controller_Logistica.js`, `JS_Logistica.html` | REC de turno: transporte en solo lectura; desde el corte 1.1 también la hora de salida |
| `WMS_Setup.js` | Producción tiene **su propia** versión: se le agrega la entrada `'WMS_Recepcion_Llegada': TURNOS_COLUMNAS.slice()` al esquema. No se sube el `WMS_Setup.js` del clon |
| `appsscript.json` | Agregar el alcance `https://www.googleapis.com/auth/script.scriptapp` a `oauthScopes`, para que `turnosSincronizarDisparador` pueda crear el disparador. Los demás alcances que usa el corte (`script.external_request`, `drive`, `spreadsheets`, `script.send_mail`) ya están |

**Hacer:**
1. **Revisar la cuenta.** Comprobar con `clasp show-authorized-user` que es la cuenta que implementa producción (memoria: subida al WMS original).
2. **Subir y publicar.** `clasp push` desde la carpeta de subida, luego `clasp deploy -i <implementación de producción>`, con la confirmación de Victor antes.
3. **Crear la pestaña.** En el libro de producción: WMS Admin → Actualizar Estructura BD. **Solo después del paso 1.**
4. **Cargar las propiedades del script:**
   - `TURNOS_TRANSPORTE` = `HTTP`;
   - `TURNOS_URL` = la dirección del servidor;
   - `TURNOS_API_CLAVE` = la de producción;
   - `TURNOS_HORARIO` = `L-V 07:00-19:00`;
   - `TURNOS_ACTIVO` = `NO` por ahora;
   - `TURNOS_PROVEEDORES_MIN` (corte 1.1): opcional, `15` por omisión. `TURNOS_CURSOR` la escribe el WMS solo.
5. **Verificar a mano.** En el editor, ejecutar `turnosRecoger` con `TURNOS_ACTIVO = SI` temporalmente. Tiene que devolver `vistos: 0` y ningún error.
6. **Encender la recogida.** Con `TURNOS_ACTIVO = SI`, ejecutar `turnosSincronizarDisparador`.
7. **Verificar de punta a punta** con un turno de prueba de un encargado:
   - aparece en la cola;
   - al día siguiente, la instantánea trae `WMS_Recepcion_Llegada` y el cierre sigue en `ok`.

**Volver atrás:**
1. `TURNOS_ACTIVO = NO` y `turnosSincronizarDisparador`: se apaga la recogida.
2. Si hace falta quitar el código: `clasp deploy -i <implementación> -V <versión anterior>`. Hoy la versión anterior es la 127 (16/10/2026: «V10.3- Rotación y Cobertura sin el 524», solo `Controller_Reportes.js`).
3. La pestaña puede quedarse: el cierre la acepta y nadie más la lee.
4. Las REC creadas desde turnos son REC normales y siguen su curso.

---

## Paso 4 · QR en las puertas

1. **Generar los QR en el servidor:** `qr.py`, con `TURNOS_BASE_URL` de producción. Deja `qr/imprimir.html`.
2. **Imprimir y pegar** una hoja por almacén (101, 202, 203) en la puerta.
3. **Probar** cada uno con un celular con datos móviles.
4. **Para cambiar un código** (por ejemplo, si el QR se publicó donde no debía): `qr.py --rotar <puerta>`, y reimprimir.

**Volver atrás:** retirar los QR. Los encargados siguen con «Recepción sin turno», o con «Registrar llegada sin QR» en la cola.

---

## Paso 5 · Pantalla de TV (corte 1.1)

Cuando el servicio ya esté en el servidor: `qr.py --tv` en el servidor deja las direcciones de las pantallas; la Mini PC se prepara con [etapa-02b/mini-pc.md](../etapa-02b/mini-pc.md). No toca el WMS.

## Paso 6 · El corte 2: el servicio de recepción completo (20/10/2026)

Lo que cambia respecto a los pasos 2 y 3 cuando se suba el corte 2 (después del paso 0b, los ajustes de control).

**El servidor (paso 2, además):**
- **SQL Server** en el servidor (Express basta por tamaño: 10 GB por base), base `Recepcion` en nivel 120: `preparar_base.py` crea la base y aplica `turnos/sql/*.sql`; `TURNOS_SQL_SERVER`, `TURNOS_SQL_BASE`, `TURNOS_SQL_DRIVER` (y usuario/clave de SQL si no es autenticación de Windows) en `.env`. El respaldo diario lo hace el servicio en `TURNOS_RESPALDO_DIR` (una carpeta que la cuenta de SQL Server pueda escribir).
- **HTTPS obligatorio:** Telegram no abre una mini app por `http://`. `TURNOS_BASE_URL` con `https://`.
- **El bot de producción** (BotFather, distinto del de prueba): `TURNOS_BOT_TOKEN`, `TURNOS_BOT_USERNAME`, `TURNOS_TELEGRAM_MODO=webhook`, `TURNOS_TELEGRAM_WEBHOOK_SECRETO`; el servicio registra el webhook al arrancar. Sin `TURNOS_DEV_USUARIO`.
- **n8n:** importar `turnos/n8n/avisos_recepcion.json` (su README), `TURNOS_SALIDA=n8n`, `TURNOS_N8N_WEBHOOK`, `TURNOS_N8N_TOKEN`; las variables de n8n `TURNOS_N8N_TOKEN`, `TURNOS_BOT_TOKEN`, `TURNOS_CORREO_DESDE` y la credencial SMTP.
- **Las credenciales de solo lectura del SIC** en `turnos/.env` (`SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`, `SQL_DRIVER`, `SQL_DATABASE`, `OPT_DATABASE`).
- **Parámetros:** `almacenes.json` con `atencion_en` por almacén (empezar con los tres en `wms` y pasar uno a `miniapp` cuando su gente esté vinculada), `conteos.json` con `recuento_misma_persona: false`, `avisos.json` con los plazos acordados.
- **Las personas:** vincular los Telegram (códigos desde «Vínculos») y asignar las funciones `compras`, `aprobador_ajustes`, `auditor`, `contabilidad`; el resumen diario sale solo si alguien las tiene.
- Verificar: `/api/v1/salud`, un `/start` al bot, `/app` desde Telegram, un turno de prueba con el almacén en `miniapp`.

**El WMS (paso 3, además de los archivos del corte 1):** `Turnos_Logica.js`, `Controller_Turnos.js`, `JS_Turnos.html` (versiones del corte 2), `Controller_Inventario.js` y `Controller_Logistica.js` (los guardias de solo lectura), `Controller_Dashboard.js`, `JS_Tareas.html`, `JS_Ejecucion.html`, `JS_Logistica.html` (la insignia «mini app» y la solo lectura), `WMS_Usuarios` se publica sin contraseña por el disparador de proveedores (`/api/v1/usuarios`). Propiedades nuevas que escribe el WMS solo: `TURNOS_ATENCION`, `TURNOS_COPIAS_APLICADAS`. La recogida aplica las copias del servicio: medir en «Ejecuciones» la duración de `turnosRecoger` el primer día.

**Volver atrás:** `atencion_en = wms` en `almacenes.json` devuelve la atención al WMS sin tocar código; las REC que ya nacieron en el servicio siguen siendo de solo lectura en el WMS hasta cerrarse.

## Lo que queda fuera de este corte

- **Optimar (102) y el 204:** no reciben turnos.
- **Autorización de Compras para los no esperados:** otro corte.
- **R04:** no lee los turnos todavía.
- **Lectura de 30 días de la pantalla «Recepción sin turno»:** se mantiene (D5). Pasarla a la lectura nueva es un paso aparte.
