# Etapa 7 · El piloto en el servidor de la empresa (plan de migración)

Estado: **plan, sin mover nada** (decisión del usuario del 10/11/2026). El piloto corre en el servidor de la empresa, no en la laptop. Lo que sigue dice:
- qué hace falta saber del servidor;
- qué se instala;
- cómo pasan las bases;
- con qué cuentas y por qué red corre todo;
- los pasos del cambio y cómo volver atrás.

Las preguntas para TI están al final (sección 11).

**Hecho ya en la laptop (10/11/2026, a pedido del usuario).** Lo demás espera el inventario y las respuestas de TI.
- **El respaldo diario de `AuditoriaCierre`** (sección 8):
  - `cierre_semanal/respaldo_cierre.py`, con `COPY_ONLY`, `CHECKSUM` y `RESTORE VERIFYONLY`;
  - 7 copias aquí y 30 en la copia afuera, la misma carpeta de Recepción;
  - `ctl.respaldo` y la tarea «Cierre semanal - respaldo» (18:45);
  - probado restaurándolo en `AuditoriaCierre_pruebas`.
- **Los requisitos completos** (sección 2): `turnos/requirements.txt` corregido (pyodbc, pillow, fonttools) y `cierre_semanal/requirements.txt`. Los dos entornos se armaron solo desde esos archivos y pasaron la regresión.
- **El cierre en su propio entorno** (sección 2): `cierre_semanal/.venv`, que usan `programar_tareas.ps1` y `regresion.sh`.

## Lo que corre hoy en la laptop (el punto de partida)

| Pieza | Qué es | Qué necesita |
|---|---|---|
| **Servicio de turnos** (`turnos/correr.py`) | Flask + Waitress en el puerto 8080, sin TLS. La puerta del chofer (QR), la mini app, la API del WMS, el bot de Telegram (`getUpdates`), los avisos, la jornada y los respaldos | Python 3.14 con `turnos/.venv`; SQL Server Express (`Recepcion`, compatibilidad 120); salida a `api.telegram.org`; lectura del SIC con usuario SQL |
| **Puente** (`turnos/puente.py`) | Transporte por Drive, **solo para el clon**: el WMS de pruebas no puede llamar a la laptop | Drive para escritorio y su carpeta sincronizada |
| **Cierre semanal** (`cierre_semanal/ciclo.py`) | Cada 30 minutos y a las 18:10: carga (SIC, WMS, recepción), salud, reglas, el paquete del bot y los PDF a n8n | Python 3.14 **global** (pandas, numpy, openpyxl, pyodbc, pypdf); SQL Server (`AuditoriaCierre`); Microsoft Edge para los PDF (`--headless`); la carpeta de Drive con la instantánea del WMS (`WMS_INSTANTANEAS`, hoy `G:\Mi unidad\WMS instantaneas`); el webhook de n8n |
| **n8n** | Un servidor publicado en la web (su dirección está en el `.env`) | El cierre le empuja el paquete y los PDF; el servicio, los avisos que van por n8n |
| **WMS** (Apps Script) | En producción recoge los turnos por HTTP (`TURNOS_URL` + `TURNOS_API_CLAVE`, `UrlFetchApp`); el clon, por el puente | Que Google llegue al servicio por HTTPS |

## 1. Lo que necesito saber del servidor

**No tengo el inventario de la etapa 1c:** en `planificacion/etapa-01c/` está el script, pero nunca volvió un archivo. Lo que hay que hacer:

1. Copiar al servidor `planificacion\etapa-01c\inventario_servidor.ps1`. Las tres formas están en el [README de la etapa 1c](../etapa-01c/README.md).
2. Correrlo en una PowerShell normal, no de administrador. Solo lee:
   ```
   powershell -NoProfile -ExecutionPolicy Bypass -File .\inventario_servidor.ps1
   ```
   Si tienes una cuenta con administrador, una segunda corrida «como administrador» trae lo que la primera marque `[sin permiso]`.
3. Traer el `inventario_<fecha>.txt` a `planificacion\etapa-01c\`. El `.gitignore` lo deja fuera del repositorio.

**De ese archivo saco:**
- versión de Windows Server, memoria y disco libre;
- si está en la oficina, en otro sitio o en la nube, y su IP en la red interna;
- si tiene salida a internet y a qué;
- SQL Server: edición, versión, instancias, autenticación, y **si es la instancia del SIC**;
- n8n: si corre ahí y cómo publica su HTTPS (IIS, un proxy, un túnel);
- los certificados instalados;
- Python, Node, Edge y Chrome;
- los puertos a la escucha y el firewall.

**Lo que el script no dice y hay que preguntar a TI** está en la sección 11.

## 2. Qué hay que instalar y cómo

Todo con instaladores oficiales, sin nada fuera de entornos virtuales, y la lista se aprueba antes.

| Qué | Para qué | Cómo, si el servidor **no** tiene acceso a pip |
|---|---|---|
| **Python 3.14.7** (64 bits, el mismo de la laptop) | El servicio y el cierre | El instalador de python.org copiado al servidor. Para todos los usuarios, en `C:\Program Files\Python314`, sin «agregar al PATH» (los scripts llaman al Python del entorno) |
| **ODBC Driver 17 for SQL Server** | pyodbc | El `msodbcsql.msi` de Microsoft. Si el servidor ya tiene el 18, se puede usar cambiando `SQL_DRIVER` |
| **Microsoft Edge** | Los PDF del cierre (`reporte.imprimir`, `--headless`) | Viene con Windows Server 2022. En 2019 se instala el MSI empresarial |
| Dos **entornos virtuales**: `turnos\.venv` y `cierre_semanal\.venv` | Hoy el cierre usa el Python global de la laptop; en el servidor va en su entorno | `python -m venv` |

**Las librerías van en «ruedas», sin pip en línea.** En la laptop:
1. Congelar la lista exacta de cada entorno (`pip freeze`). `turnos/requirements.txt` está incompleto: le faltan `pyodbc`, `pillow` y `fonttools`.
2. Bajar las ruedas para Windows y Python 3.14:
   ```
   python -m pip download -r requisitos.txt -d ruedas --only-binary=:all: --platform win_amd64 --python-version 3.14
   ```
3. En el servidor, instalar desde esa carpeta:
   ```
   python -m pip install --no-index --find-links ruedas -r requisitos.txt
   ```

Las del servicio: Flask, Waitress, segno, fpdf2 (con pillow y fonttools) y pyodbc. Las del cierre: pandas, numpy, openpyxl, pyodbc y pypdf.

**El código** va a una carpeta fija, por ejemplo `D:\Recepcion\app`, como copia de una versión etiquetada del repositorio (un `git archive` del commit). Git no hace falta en el servidor. Los `.env` se copian aparte, a mano, y no viajan por correo ni por chat.

## 3. Las bases: Recepcion y AuditoriaCierre en la instancia del servidor

- **Dónde:** en una instancia del servidor que **no sea la del SIC**. Si el SIC vive en ese servidor, una instancia aparte (Express alcanza: `Recepcion` pesa unos 20 MB y `AuditoriaCierre`, algunos GB, a confirmar con el inventario). El SIC se sigue leyendo como hoy: usuario SQL, solo lectura y sus restricciones.
- **Cómo pasan los datos de `Recepcion`** (cambiado el 19/11/2026). La laptop tiene SQL Server 2025 y el servidor, SQL Server 2019 Express: **un respaldo `.bak` no baja de versión** (`RESTORE` falla con el error 3169). Por eso el esquema se crea en el servidor y los datos viajan tabla por tabla, con `bcp` en formato nativo:
  1. En el servidor: `preparar_base.py` crea la base vacía con los scripts de `turnos\sql` (compatibilidad 120), el login `aud_lector` y su permiso. **`aud_lector` necesita la instancia en modo mixto** (`modo_mixto.ps1`).
  2. En la laptop, con el servicio detenido: `turnos\.venv\Scripts\python turnos\exportar_datos.py --ensayo --zip`. Deja en `turnos\datos\traslado\` el paquete y su `.zip`: un archivo por tabla, `CONTEO.txt`, `SHA256SUMS.txt`, `MANIFIESTO.json`, el `LEEME-TI.txt` y los tres programas. Con `--ensayo` carga el paquete en una base de paso con la ordenación del servidor (`Modern_Spanish_CI_AS`), la compara con la de origen y la borra; si no queda igual, el paquete no se entrega.
  3. El `.zip` va al servidor **en una memoria USB** (lleva la «sal», los códigos de puertas y pantallas, datos de personas y fotos).
  4. En el servidor, con el servicio detenido: `turnos\.venv\Scripts\python turnos\cargar_datos.py <carpeta>` revisa sin escribir, y con `--cargar` carga. Exige los mismos scripts en `bit.version` y las tablas vacías; no toca `bit.version`; reemplaza las filas de `rec.motivo_diferencia`; valida las llaves foráneas y compara filas y huella de cada tabla contra el origen. Si algo falla, deshace lo cargado.
  5. Si el servidor usa otro bot de Telegram: vaciar `telegram_offset` en `turnos.meta` antes de arrancar el servicio.
  6. Comprobar con `banco_salud` y el `/salud` del servicio.
- **Tres cosas que `bcp` hace mal si se le llama a mano** (medidas el 19/11; el cargador ya las cuida):
  - sin `-q` rechaza las tablas con índices filtrados (`id.vinculo`, `rec.recepcion`, `rec.conteo`, `rec.documento`), con el error 1934;
  - sin `-k` cambia **en silencio** los vacíos por el valor por omisión de la columna, y termina sin error;
  - no comprueba las llaves foráneas al cargar: quedan «sin confianza» hasta validarlas con `WITH CHECK`.
- **`AuditoriaCierre` tendrá el mismo problema** cuando migre el cierre: su `.bak` también sale de SQL Server 2025. `traslado.py` trabaja hoy solo sobre los esquemas del servicio; habrá que ampliarlo o crear esa base de cero y recargarla desde el SIC.
- **El `.bak` de la laptop se sigue tomando** (`respaldo.py`): es la copia de seguridad de la laptop, no el medio de transporte.
- **Las bases de pruebas** (`Recepcion_pruebas`, `AuditoriaCierre_pruebas`) quedan en la laptop. Los bancos corren ahí, no en el servidor.
- **Lo que se lleva y lo que no:** hoy todo lo del servicio es prueba (`es_prueba`). Se pasa igual, porque la marca lo deja fuera del cierre y sirve de historia. `piloto.inicio` se fija el día que empieza el piloto en el servidor.

## 4. Con qué cuenta corren el servicio, el puente y el cierre

- **Una cuenta de servicio del dominio** (por ejemplo `svc-recepcion`), sin sesión interactiva, con el permiso «Iniciar sesión como proceso por lotes». La crea TI.
  - En SQL Server: login de Windows con `db_owner` en `Recepcion` y `AuditoriaCierre`, y nada en las demás bases.
  - Escritura en la carpeta de la app, la de respaldos y la de logs.
- **Las tareas del Programador** (las mismas de `programar_servicio.ps1` y `programar_tareas.ps1`) con esa cuenta, **con contraseña guardada y no S4U.** S4U no lleva credenciales de red: no podría escribir el respaldo en otra máquina (sección 8) ni leer una carpeta compartida.
  - **Recepción · servicio:** al iniciar el sistema y cada 5 minutos, por el vigía.
  - **Cierre semanal:** el pulso y el reporte del día.
- **El puente no va al servidor.** Es solo para el clon (sección 6). Si el clon sigue en pruebas, se queda en la laptop contra la base de pruebas.
- **Un servicio de Windows de verdad** (con NSSM o WinSW) sería más limpio, pero eso es instalar un programa de internet: queda como pregunta (sección 11).

## 5. La red: cómo llega el celular del chofer al servicio

Hoy el chofer escanea un QR que apunta a `http://<IP de la laptop>:8080/t/<puerta>-<código>`, y el celular tiene que estar en la red del almacén. Hay dos caminos:

| | **A. La red del almacén** | **B. Internet con HTTPS** |
|---|---|---|
| Cómo llega | Wi-Fi del almacén → red interna → servidor (si el servidor está en otro sitio, por la VPN entre sitios) | Datos del celular → nombre público → proxy HTTPS → servicio |
| Nombre fijo | DNS interno (por ejemplo `recepcion.dpe.local`) | DNS público (por ejemplo `recepcion.dplasticosedison.com`) |
| Certificado | De la CA interna, o HTTP en la red interna | Público (como el de n8n), renovado solo |
| Puertos | 8080, o 443 con un proxy, abierto solo a la red del almacén | 443 hacia afuera; 8080 solo en `localhost` |
| El chofer | Tiene que conectarse al Wi-Fi del almacén | Entra con sus datos, sin Wi-Fi |
| La mini app del personal | Igual que hoy (Wi-Fi) | Desde cualquier lugar |
| El WMS de producción | **No llega**: Google no entra a la red interna | Llega a `/api/v1` por HTTPS con la clave |

**Recomendación: B para el WMS y para el chofer, con lo mínimo publicado.**
- **El proxy publica solo** `/t/` (la puerta), `/oc/` (el QR de la OC), `/pantalla/` (las TV, o solo en la red interna), `/app/` (la mini app) y `/api/v1/` (el WMS, con `X-Turnos-Clave`).
- **Waitress escucha solo en `127.0.0.1:8080`.**
- **El proxy**, en este orden: el que ya publica n8n (si es IIS con ARR, se agrega un sitio; si es nginx o Caddy, un bloque más), o IIS con URL Rewrite + ARR (componentes de Microsoft).
- **El certificado:** el mismo emisor del de n8n.
- **Si TI no acepta publicar el servicio**, queda A para el chofer, y el WMS de producción no puede recoger por HTTP: habría que mantener el puente por Drive en producción (sección 6), que hoy está bloqueado a propósito.

**Lo que contestó TI (19/11/2026):** el proxy es **Nginx Proxy Manager** y el servicio escucha en el **8181** (el 8080 está ocupado). Pendientes de su lado, en este orden: el nombre con HTTPS, después el webhook del bot y después los QR. Lo que cambia en `turnos\.env` del servidor:
- `TURNOS_BASE_URL=https://<el nombre>` (sin barra al final) y `TURNOS_PROXY=1` (la IP del chofer sale de `X-Forwarded-For`, que NPM manda; el servicio confía en un solo salto).
- `TURNOS_HOST=127.0.0.1` si NPM corre en el mismo servidor; si corre en otra máquina, se deja `0.0.0.0` y el firewall abre el 8181 solo a la IP de NPM.
- `TURNOS_TELEGRAM_MODO=webhook` y `TURNOS_TELEGRAM_WEBHOOK_SECRETO` = un valor al azar generado allá (`python -c "import secrets; print(secrets.token_urlsafe(32))"`: Telegram acepta letras, números, `_` y `-`). Al arrancar, `correr.py` registra el webhook en `https://<nombre>/api/v1/telegram/<secreto>` y lo dice en la consola («webhook registrado» o «AVISO: no se pudo registrar»). Telegram exige HTTPS con un certificado válido en el 443, 80, 88 u 8443; el de Let's Encrypt de NPM sirve. La ruta cae dentro de `/api/v1/`, que el proxy ya publica.
- Los QR, con el nombre nuevo y **códigos nuevos** (los viejos viajaron en el paquete de datos): `qr.py --rotar 101 202 203` y `qr.py --tv --rotar-tv 101 202 203`.

**Firewall del servidor:**
- **Entrada:** 443 en el proxy (o 8080 solo desde la red del almacén en A).
- **Salida:** `api.telegram.org:443`, `script.google.com` y `*.googleusercontent.com:443` (el WMS), el n8n, el SQL del SIC (puerto a confirmar) y el destino de los respaldos.

## 6. La recogida del WMS: HTTP o el puente por Drive

- **Producción ya está hecha para HTTP:** `Controller_Turnos` llama con `UrlFetchApp` a `TURNOS_URL` + `/api/v1/…` con `TURNOS_API_CLAVE`. Con el camino B solo cambia la propiedad `TURNOS_URL` del script de producción, al nombre fijo con HTTPS.
  - Google sale de IP que cambian: no se puede filtrar por IP. La defensa es la clave, el HTTPS y que el proxy no publique nada más.
- **El puente por Drive** existe porque la laptop no es alcanzable. Necesita Drive para escritorio con una sesión abierta, lo mismo que hoy rompe la copia a G:. En el servidor no conviene: queda solo para el clon, en la laptop.
- **La instantánea del WMS para el cierre** viaja hoy por Drive (`WMS_INSTANTANEAS`). En el servidor:
  1. Mejor: que el WMS la empuje por HTTPS al servidor (un `POST /api/v1/instantanea` con su clave, guardada en la carpeta que lee `cargar.py`). Se agrega al servicio, que ya está publicado.
  2. O Drive para escritorio en el servidor, con la sesión de la cuenta de servicio siempre abierta. Es frágil.
  3. O la API de Drive con una cuenta de servicio de Google. Necesita librerías nuevas y permisos del dominio.

## 7. n8n: si está en el mismo servidor

- **Si n8n corre en ese servidor** (lo dirá el inventario: servicio, tarea, node, docker o pm2), la salud pasa a la **consulta directa**: un flujo de n8n llama cada minuto a `http://127.0.0.1:8080/api/v1/salud` con `X-Turnos-Clave` y avisa si no responde o si trae alertas.
  - Se cae el «latido empujado» de F5 (decisión 1 de la etapa 6), que existía porque n8n no podía entrar a la laptop.
  - El webhook del cierre (`N8N_CIERRE_WEBHOOK`) puede ir por `localhost`.
- **Si n8n está en otro lado**, el latido empujado sigue como está planeado. Con el camino B, n8n también puede consultar `/salud` por HTTPS.
- **El horario del silencio vuelve a 07:00–19:00** (decisión del 11/11/2026). Mientras el servicio esté en la laptop es de lunes a viernes de 09:00 a 17:00, porque la laptop llega después de las 07:00 y se va antes de las 19:00. El día del cambio hay que poner `desde: '07:00'` y `hasta: '19:00'` en `horario`, en dos sitios que tienen que decir lo mismo: el nodo «Parámetros» del flujo `salud_recepcion.json` (`cierre_semanal/n8n/salud_parametros.js`, y volver a armar el JSON) y `POR_OMISION` de `cierre_semanal/juez_salud.py`. `banco_vigilante_salud` comprueba que coincidan.

## 8. Los respaldos, fuera del servidor

- **El servicio** respalda `Recepcion` cada 23 horas en `C:\ProgramData\Recepcion\respaldos` (7 copias).
- **La copia afuera** (hoy a G: desde la sesión) va a **una carpeta compartida en otra máquina o un NAS** de la empresa (`\\otro-servidor\respaldos\recepcion`), con la cuenta de servicio. Por eso la tarea lleva contraseña guardada y no S4U.
- **`AuditoriaCierre` no tiene respaldo propio hoy.** En el servidor, una tarea diaria (`BACKUP DATABASE … COPY_ONLY`) con la misma copia afuera. SQL Express no tiene Agente: va por el Programador de tareas.
- **La copia afuera va comprimida** (11/11): un zip por respaldo, con el `.bak` adentro; se abre con el Explorador de Windows. `Recepcion` pesa unos 6 MB por copia y `AuditoriaCierre` unos 90 MB: 30 copias de cada una son unos 2.9 GB (sin comprimir eran 23.4 GB). `AuditoriaCierre` ya tiene su respaldo (`cierre_semanal/respaldo_cierre.py`); en el servidor falta registrar su tarea.
- **La prueba de restaurar:** una vez al mes, restaurar la última copia de afuera en una base de pruebas y correr `banco_salud`. Si no se prueba, no hay respaldo. Ya hay una orden para cada base: `turnos\respaldo.py --probar-copia` (descomprime, restaura en `Recepcion_restauracion`, compara y la borra) y `cierre_semanal\respaldo_cierre.py --restaurar-copia` (en `AuditoriaCierre_pruebas`).
- **Lo que dice TI:** dónde va (el NAS, otro servidor, la nube de la empresa), cuánto se guarda y quién lo revisa.

## 9. Los pasos del cambio y cómo se vuelve atrás

**Antes, sin tocar nada de lo que corre:**
1. El inventario y las respuestas de TI. Este documento pasa a «decidido».
2. Instalar en el servidor (sección 2), crear la cuenta (4), el nombre, el certificado y el proxy (5), y el destino de los respaldos (8).
3. **Ensayo general con una copia de las bases:** el servicio arriba en el servidor con `TURNOS_BASE_URL` = el nombre fijo, el bot apagado (sin `TURNOS_BOT_TOKEN`: si dos servicios leen el mismo bot, se pisan, igual que el 03/11) y el cierre con el envío a n8n apagado. Bancos `salud`, `aud`, `e1` y `cargar_recepcion` contra esa instancia, y la puerta desde un celular por datos.

**El día del cambio** (fuera de horario, un viernes después de las 18:30):
1. En la laptop: `servicio.ps1 parar`, deshabilitar las tareas del cierre, respaldar las dos bases y exportar `Recepcion` (`exportar_datos.py --ensayo --zip`, sección 3).
2. En el servidor: `preparar_base.py` sobre una base nueva y `cargar_datos.py <carpeta> --cargar` (sección 3; un `.bak` de la laptop no se puede restaurar allá), poner los `.env` (con el token del bot y `TURNOS_BASE_URL` nuevo, y **todos los secretos nuevos**, sección 9b) y registrar las tareas con la cuenta de servicio. Desde el 11/11, si a un `.env` le falta una variable obligatoria (o al entorno, python-dotenv), el programa no arranca: dice qué falta y termina con el código 78. Las obligatorias están marcadas en `.env.ejemplo` y `turnos/.env.ejemplo`.
3. En el WMS de producción: `TURNOS_URL` = el nombre fijo. Comprobar la recogida con un turno de prueba.
4. **Reimprimir los QR** con el nombre fijo:
   - las puertas: `preparar.py` y `qr.py`;
   - las TV: `qr.py --tv`, y el acceso directo de cada Mini PC;
   - los QR de las OC: los nuevos salen con la dirección nueva al imprimirse; los ya impresos apuntan a la IP vieja y hay que reimprimirlos desde el WMS.
5. Fijar `piloto.inicio` (`turnos/parametros/piloto.json`) al día en que empieza el piloto.
6. Comprobar el `/salud` (y n8n si consulta directo), un turno completo de prueba marcado como prueba, y la vuelta del cierre de las 18:10.
7. Volver el horario del silencio a 07:00–19:00 (sección 7).

**Volver atrás** (si algo falla en las primeras horas):
1. Parar las tareas en el servidor.
2. Respaldar lo que se haya registrado allí.
3. Restaurarlo en la laptop.
4. Volver `TURNOS_URL` del WMS a lo anterior y arrancar el servicio en la laptop.

Los QR con el nombre fijo dejan de funcionar mientras tanto. Si el nombre se crea con un TTL corto, se puede apuntar a la laptop por unas horas.

## 9b. En producción, todos los secretos son nuevos (decisión del 13/11/2026)

Ningún secreto se copia de la laptop: los `.env` de la laptop pasaron por pruebas, respaldos y entregas. En el servidor se crean de cero:

| Secreto | Quién lo crea | Dónde más va |
|---|---|---|
| `TURNOS_BOT_TOKEN` (y `TURNOS_BOT_USERNAME`) | TI, con el bot nuevo en el Telegram de la empresa | La variable `TURNOS_BOT_TOKEN` de n8n. Antes de arrancar, vaciar `turnos.meta.telegram_offset` |
| `TURNOS_API_CLAVE` | `preparar.py` en el servidor, o TI | La Script Property `TURNOS_API_CLAVE` del WMS de producción y `RECEPCION_API_CLAVE` del cierre |
| `TURNOS_SECRETO` | `preparar.py` en el servidor | Solo el servicio. Las cookies de los choferes firmadas con el viejo dejan de valer: vuelven a escanear el QR |
| El token de n8n (`TURNOS_N8N_TOKEN`) | TI | El `.env` del servicio y las variables de n8n, el mismo valor en los dos |

- **También conviene renovar** la clave de `aud_lector` (`TURNOS_AUD_CLAVE`, que `preparar_base.py` vuelve a poner) y los códigos de las puertas y las pantallas. El respaldo que se le dio a TI el 13/11 los lleva en texto, y los QR se reimprimen de todos modos con el nombre fijo.
- **Cuando migre el cierre,** lo mismo con `N8N_CIERRE_TOKEN`, `N8N_AUDITORIA_TOKEN`, `AUDITORIA_BOT_TOKEN`, `N8N_SALUD_TOKEN` y el usuario de lectura del SIC.
- **Los secretos de la laptop** se borran el día que se apague su servicio.

## 10. Lo que cambia en el código

- **El vigía y `servicio.ps1`** sirven igual en el servidor. Solo cambia la cuenta de la tarea (contraseña en vez de S4U).
- **La copia del respaldo** pasa de G: (en la sesión) a la carpeta compartida (el servicio la hace solo, sin la tarea de la sesión).
- **`POST /api/v1/instantanea`** (si se elige así la instantánea del WMS): una ruta nueva con su banco.
- **`cierre_semanal\.venv`** y que `programar_tareas.ps1` use ese Python.
- **Los avisos de IP del servicio** («los QR apuntan a …») dejan de tener sentido con un nombre fijo.

## 11. Preguntas para TI

1. ¿El servidor es físico o virtual, y dónde está: en la oficina, en el almacén, en otro sitio o en la nube? ¿Hay VPN entre el almacén y el servidor?
2. ¿El SQL Server del servidor es la instancia del SIC? ¿Podemos tener una instancia aparte (Express) para `Recepcion` y `AuditoriaCierre`? ¿Se acepta el modo mixto en esa instancia (para el login de solo lectura `aud_lector`)?
3. ¿n8n corre en ese servidor? ¿Cómo está publicado su HTTPS (IIS, nginx, Caddy, otro) y quién emite y renueva su certificado?
4. ¿Se puede publicar `recepcion.dplasticosedison.com` (o el nombre que elijan) con HTTPS hacia el servicio, limitado a `/t/`, `/oc/`, `/pantalla/`, `/app/` y `/api/v1/`? Si no, ¿el Wi-Fi del almacén llega al servidor?
5. ¿Pueden crear una cuenta de servicio del dominio, sin sesión interactiva, con «Iniciar sesión como proceso por lotes», y darle permiso en la instancia de SQL y en una carpeta de respaldos fuera del servidor?
6. ¿Dónde van los respaldos fuera del servidor (NAS, otro servidor, nube de la empresa)? ¿Cuántos días se guardan y quién los revisa?
7. ¿El servidor tiene salida a internet hacia `api.telegram.org`, `script.google.com` y `*.googleusercontent.com` por el 443? ¿Hay proxy de salida?
8. ¿Se puede instalar Python 3.14 (instalador oficial), el ODBC Driver 17 y, si falta, Edge? ¿Hay acceso a PyPI, o las librerías van en ruedas copiadas?
9. ¿Hay antivirus o control de aplicaciones que bloquee un Python que corre como tarea, o los ejecutables en `D:\Recepcion`?
10. ¿Cuándo se reinicia el servidor por actualizaciones, y hay horas activas o ventana de mantenimiento?
11. ¿Aceptan un programa para correr el servicio como servicio de Windows (NSSM o WinSW, de internet), o seguimos con el Programador de tareas?
12. ¿Quién tiene el acceso por escritorio remoto para el día del cambio, y quién atiende si el servidor se cae en horario de recepción?
