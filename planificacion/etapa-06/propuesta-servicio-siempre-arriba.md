# Propuesta: el servicio de recepción arriba sin depender de la sesión · 10/11/2026

Estado: **visto bueno del 10/11/2026, completa. Hecha en el código; falta registrarla y la prueba de la sección 4.6.**
- `turnos/vigia.py` (con `banco_vigia.py`), `turnos/programar_servicio.ps1`, `turnos/servicio.ps1`, `turnos/copia_respaldo.py` y `TURNOS_RESPALDO_COPIA_EN_SESION`.
- Los scripts de administrador los corre el usuario, en este orden:
  1. `cierre_semanal\energia_pc.ps1`;
  2. `cierre_semanal\programar_tareas.ps1`;
  3. `turnos\programar_servicio.ps1`.
- En esta laptop la prueba demuestra el mecanismo, no la disponibilidad: el piloto va a correr en el servidor (`planificacion/etapa-07/migracion-servidor.md`).

## 1. Cómo corre hoy

- `turnos\correr.py` (el servicio, el bot y los avisos) y `turnos\puente.py` (las copias al WMS) corren en dos pestañas de terminal de la app de Claude, dentro de la sesión de Windows del usuario (sesión 49).
- Hoy arrancaron a las 10:36. Cada uno es un `python.exe` hijo del PowerShell de su pestaña.
- **Si se cierra la sesión o se apaga la PC, mueren los dos, y nadie los vuelve a levantar.** El servicio vuelve solo cuando alguien abre las pestañas y los arranca a mano.

## 2. Lo que pasó en los huecos

El registro del sistema muestra que cada hueco es un **apagado**, no una suspensión ni un bloqueo:
- Winlogon 7002 (la sesión se cierra).
- Dos segundos después, Kernel-Power 42 con estado pedido 6 (*apagar*), efectivo 5 (*hibernar*) y motivo «Application API». Es el «Apagar» del menú Inicio con el **inicio rápido** de Windows: cierra la sesión e hiberna el núcleo.
- Al encender: Kernel-Boot 27, tipo 0x1 (arranque desde el inicio rápido).

Esto pasa varias veces al día. Desde el 29/10 se repite en todos los días del registro.

**¿Estuvo caído el servicio?** Sí, y más tiempo que el hueco.
- **La prueba:** el servicio hace un respaldo al arrancar si el último tiene más de 23 horas (`respaldo.correr_si_toca`, en la primera vuelta del hilo de tareas). Mientras corre, lo vuelve a comprobar cada hora.
- **Los respaldos:** 02/11 10:42 · 03/11 09:44 · 03/11 15:30 · 04/11 14:52 · 05/11 14:12 · 06/11 20:03 · 10/11 09:03. Ninguno falló: `respaldo_error` está vacío y `bit.error` no tiene nada desde el 01/11.

| Día | La PC encendida | El servicio |
|---|---|---|
| vie 06/11 | 15:59–17:00 y 17:50–23:16 | arrancó a las **20:03** (4 horas después de encender) |
| sáb 07/11 | 09:45–17:37 y 22:05–22:59 | arriba a las 10:32 (una confirmación delegada) |
| dom 08/11 | ratos de 08:39 a 15:21 | no hay rastro |
| **lun 09/11** | 11:28–12:11 · 17:38–17:52 · **apagada 17:52–19:38** · 19:38–21:38 | **no corrió en todo el día**: si hubiera arrancado en cualquier momento después del 07/11 a las 19:03, habría dejado un respaldo, y no hay ninguno hasta el 10/11 09:03 |
| mar 10/11 | desde 08:15 | arrancó a las **09:03** (48 min después); se reinició a las 10:36 |

Entre 17:52 y 19:38 del 09/11, entonces, el servicio no estaba (la PC estaba apagada). Tampoco estuvo antes ni después: ese lunes no corrió nunca.

**Lo que no se puede medir hacia atrás:**
- `telegram_ultimo_en` guarda solo el último valor (hoy, 11:50).
- La salud del servicio en `ctl.salud` (la R00 llama a `/salud`) existe desde el 10/11 a las 10:23, cuando entró F1. Desde entonces está toda en «ok».
- Del 07/11 10:32 al 10/11 09:00 no hay turnos, avisos ni copias. El piloto está quieto, así que no se puede saber si algún chofer escaneó el QR con el servicio caído: un intento fallido no deja rastro.

**Por qué el cierre no corrió a las 18:10 del 09/11:** a esa hora la PC estaba apagada.

## 3. Lo que ninguna configuración resuelve: la PC viaja

Esta PC es una laptop (Win32_SystemEnclosure: chasis 10, *notebook*). El registro de Wi-Fi (WLAN-AutoConfig 8001) muestra una red de día y otra de noche:
- **De día, los días de trabajo:** la red 3 (hoy, 192.168.7.151).
- **De noche y los fines de semana:** la red 2.
- **En el medio:** otras tres.

Se apaga para llevarla. Con la propuesta de abajo, el servicio arranca solo cada vez que la PC se enciende, en cualquier red, y no depende de la sesión. Pero los choferes solo lo alcanzan si la PC está en la red del almacén. Los QR, además, apuntan a 192.168.100.153, no a la IP de hoy (pendiente conocido).

**Decisión que no es técnica:** para que el servicio esté de verdad siempre disponible, la PC que lo corre tiene que quedarse en el almacén, encendida y enchufada. Puede ser esta laptop (con la tapa cerrada sin suspender, que lo deja listo `energia_pc.ps1`) u otra PC fija.

## 4. La propuesta

### 4.1 Dos tareas del Programador, sin sesión

| | Recepción - servicio | Recepción - puente |
|---|---|---|
| Cuenta | la del usuario, **S4U** (sin sesión; Windows no guarda la clave) | igual |
| Privilegios | normales (`Limited`): no los necesita para correr | igual |
| Disparadores | al iniciar el sistema, y cada 5 minutos desde entonces, sin fin | igual |
| Acción | `turnos\.venv\Scripts\python.exe turnos\vigia.py servicio` | `... vigia.py puente` |
| Si ya corre | `MultipleInstances = IgnoreNew` | igual |
| Tiempo máximo | sin límite | igual |
| Prioridad | 5, normal (el Programador da 7, «por debajo de lo normal», si no se dice) | igual |
| Batería | arranca y sigue con batería | igual |

Las registra un `turnos\programar_servicio.ps1` como administrador, igual que `programar_tareas.ps1`, con `-Quitar` para deshacer.

### 4.2 `turnos\vigia.py`: el vigía (nuevo, sin librerías)

1. Mira el candado de `instancia.py` (el mutex `Global\Recepcion.<programa>.<base>`). Si ya lo tiene otro proceso, sale con 0 y escribe «ya corre (PID …)». Así convive con un arranque a mano en una pestaña: el que llegó segundo no arranca.
2. Si está libre, corre `correr.py` o `puente.py` como hijo, con la salida y los errores en `turnos\datos\logs\<programa>_AAAAMMDD_HHMMSS.log`, y espera. Guarda 30 días.
3. Si el hijo muere, sale con su código. La repetición de 5 minutos lo vuelve a levantar: **a lo sumo 5 minutos caído** por una caída del proceso.
4. Cada arranque y cada salida quedan en `turnos\datos\logs\vigia.log` (hora, programa, PID, código). Sirve para medir lo que hoy no se puede medir.

### 4.3 Parar y arrancar a mano: `turnos\servicio.ps1`

Hace falta para `preparar_base.py`, que exige el servicio detenido. Con el vigía, matar el proceso no basta: vuelve en 5 minutos.
- `servicio.ps1 parar`: deshabilita las dos tareas y las detiene.
- `servicio.ps1 arrancar`: las habilita y las arranca.
- `servicio.ps1 estado`: dice si corren, el PID, la hora de arranque y las últimas líneas del log.

Lo puede correr el usuario sin consola de administrador.

### 4.4 Lo que cambia al correr sin sesión (para mirar en la prueba)

- **La copia del respaldo a G: (Google Drive).** Drive vive en la sesión: sin sesión no hay unidad G:, y la copia falla (`respaldo_copia_error` y un aviso en la cola del WMS). El respaldo local sigue. Propuesta: la copia pasa a una tarea chica **en la sesión** (al iniciar sesión y cada hora) que copia a G: los `.bak` que falten. El servicio deja de intentarla.
- **El firewall.** La regla de `python.exe` es por programa, no por usuario: vale igual.
- **El SIC.** Entra con usuario SQL. La base local, con la cuenta. Telegram, n8n y Apps Script van por HTTPS. Nada de eso necesita credenciales de red de Windows.
- **Las actualizaciones de Windows.** Si reinician la PC, el disparador «al iniciar el sistema» devuelve el servicio sin que nadie entre.

### 4.5 Lo que tiene que estar antes

- `energia_pc.ps1`:
  - Enchufada, la PC no se suspende ni hiberna, y cerrar la tapa no hace nada.
  - **Apaga el inicio rápido**, para que encender sea un arranque nuevo y el disparador «al iniciar el sistema» corra. Con el inicio rápido prendido, ese disparador no se dispara.
- `programar_tareas.ps1`: el cierre, también con S4U.

### 4.6 La prueba antes de darlo por bueno

1. Registrar las tareas, cerrar las dos pestañas y ver que el vigía levanta el servicio en 5 minutos o menos. Comprobar con `/salud` y la R00.
2. Matar el proceso del servicio y ver que vuelve en 5 minutos o menos (en `vigia.log`).
3. **Cerrar la sesión sin apagar** y escribirle al bot desde el celular: tiene que contestar.
4. **Reiniciar sin iniciar sesión**, escribirle al bot y después mirar `vigia.log`: el arranque tiene que ser de antes de entrar.
5. Con la pestaña abierta a mano, ver que el vigía dice «ya corre» y no duplica (cada aviso, una sola vez).
6. Ver qué pasó con la copia a G: y decidir 4.4.

## 5. Lo que preparo si hay visto bueno

`turnos\vigia.py` con su banco (candado ocupado, candado libre, el hijo que muere, el log), `turnos\programar_servicio.ps1`, `turnos\servicio.ps1`, la copia a G: en la sesión si hace falta, y la nota en el `README` de turnos. Quitar las pestañas del flujo de trabajo: los bancos y `preparar_base.py` usarán `servicio.ps1 parar` y `servicio.ps1 arrancar`.
