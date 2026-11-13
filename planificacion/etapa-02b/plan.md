# Etapa 2 · Corte 1.1 · Plan: salida por QR, hora estimada de atención y pantalla de turnos

Rama `corte-1-1`, creada desde `corte-1-turnos` (clon en @79). Fecha: 14/10/2026. Este plan espera visto bueno antes de programar. La pantalla de TV (sección 7) va al final del corte, como pediste.

Los datos de la sección 1 ya están medidos: eran solo lectura y el modelo de estimación depende de ellos.

**Visto bueno del 15/10/2026**, con las decisiones y ajustes de la sección 0.5, que mandan sobre lo que digan las secciones de abajo.

---

## 0.5 Visto bueno del 15/10: decisiones y ajustes

| # | Decisión | Qué cambia en el plan |
|---|---|---|
| D11 | Ceros a la izquierda sobre el número completo | Como se propuso (0.1) |
| D12 | El documento exige al menos un dígito | Como se propuso (0.1) |
| **D13** | **Mientras el estimador use los datos de arranque, no se niega ningún turno.** Si la hora estimada pasa del cierre, el turno se da igual y la página dice «Puede que hoy no alcancemos a atenderle; el encargado le confirmará». La cola del WMS **marca** ese turno («Fuera de horario») para que el encargado lo atienda o lo cancele con el motivo «Fuera de horario». El intento se registra igual en `intentos_turno`, para medir. La negativa automática («vuelva mañana») queda detrás de un **interruptor por almacén** (`negar_fuera_de_horario`, apagado); lo enciende el usuario, no antes de que ese almacén haya recalibrado con turnos reales | Reemplaza la regla optimista de la sección 2. El `409 sin_turno` solo existe con el interruptor encendido; con el interruptor apagado la respuesta es 201 con `estimacion.fuera_de_horario = true` |
| **D14** | En la TV, las **llegadas probables** sí muestran proveedor, número de OC y un resumen de la mercancía: hasta 3 productos principales con su cantidad y «+N productos» si hay más. Rótulo: «Llegadas probables hoy». Los turnos siguen con número y hora solamente | Sección 7. La lista de esperadas viaja con los productos: la consulta de proveedores trae también las líneas pendientes de cada OC abierta reciente |
| D15 | Parámetros en `turnos/parametros/almacenes.json`; la pestaña del WMS, con la subida a producción | Como se propuso (3) |
| **D16** | Recalibración los lunes 06:00 desde el servicio, con un ajuste: la **base general** se recalibra cuando los tres almacenes **sumen** 20 turnos completos; **cada almacén**, cuando llegue a 20 por sí solo. En cada recalibración se mide y reporta el **error**: hora real contra hora estimada | Sección 2, recalibración. `recalibrar.py` escribe también `recalibracion.md` con el error (mediana y P90 del desvío en minutos, por almacén) |

**Parámetros entregados:** capacidad 1 en los tres almacenes; redondeo 10 min; sin recepción sábados y domingos; feriados oficiales 2026 (Ley 139-97): 01/01, 05/01, 21/01, 26/01, 27/02, 03/04, 04/05, 04/06, 16/08, 24/09, 09/11 y 25/12. Los de 2027 se cargan cuando el Ministerio publique su calendario. **Horarios (llegaron el 16/10, iguales en 101, 202 y 203):** apertura 10:00, cierre 17:00 (hasta esa hora se empieza a atender un camión), sin almuerzo. Hasta entonces el estimador calculó la hora sin almuerzo ni cierre, y lo avisó.

**Aviso de feriados:** el servicio avisa al arrancar, y la cola del WMS lo muestra, cuando la lista de feriados no cubre los próximos 60 días.

**Criterio del llamado:** los «segundos» se miden con HTTP, en el servidor; por el puente DRIVE, de 1 a 2 minutos es aceptable.

---

## 0. Los dos ajustes del 14/10

### 0.1 Llave de factura repetida

**Cómo quedó en el clon (@79):** `turnosClaveDuplicado(rnc, proveedorId, factura)` en `Turnos_Logica.js:165` arma `<RNC solo dígitos>|<factura>`; si el proveedor no tiene RNC, `DPE:<ProveedorID>|<factura>`. La factura pasa por `turnosClaveFactura`: mayúsculas y **solo letras y números** (se van espacios, guiones, puntos y barras). **Falta la regla de los ceros a la izquierda.**

**Lo que propongo:**

| Regla | Ejemplo real de la instantánea | Llave de la factura |
|---|---|---|
| Mayúsculas | `fac 000105025` | `FAC000105025` |
| Sin espacios, guiones, puntos ni barras | `A 2026001222`, `ST-00211109`, `DEV.105` | `A2026001222`, `ST00211109`, `DEV105` |
| Sin ceros a la izquierda del número completo | `0009744`, `000105503` | `9744`, `105503` |
| Los ceros internos se quedan | `A31-006168`, `FA-0458429`, `B0100006275` | `A31006168`, `FA0458429`, `B0100006275` |
| Solo ceros → inválida | `0000` | (se rechaza) |

- **D11 (decidir):** «sin ceros a la izquierda» lo leo literal, sobre el número completo. La alternativa es quitar los ceros al frente de **cada tramo numérico** (`A31-006168` → `A316168`, `FA-0458429` → `FA458429`). Recomiendo la literal: las series de los proveedores tienen ancho fijo y el chofer copia el número del papel; la otra regla junta más, pero puede juntar facturas distintas de una misma serie. Dime cuál.
- **D12 (recomiendo):** exigir **al menos un dígito** en el documento. En las REC de la instantánea hay documentos como `NO TIENE`, `CONDUCE`, `PRUEBA` y `ERROR`; con el documento obligatorio, esos textos lo vacían de sentido.
- **Casos de prueba** (Node y `casos_validacion.json`): los de la tabla más `E310000059274`, `CONDUCE - 30/03/26`, `6231-2333` = `6231 2333`, y dos facturas iguales de proveedores con RNC distinto → llaves distintas.
- **Filas que ya existen:** la llave es derivada; se recalcula al comparar, así que las filas viejas no hay que tocarlas.

### 0.2 Fotos: topes y recogida por partes

**Topes propuestos**

| Tope | Hoy | Propuesta | Por qué |
|---|---|---|---|
| Por foto | 3 MB | **5 MB** | El celular las achica a 1600 px (150–400 KB); el tope solo actúa cuando no puede achicar y manda el original, y hay originales de 3–4 MB |
| Por envío | 40 MB | **25 MB** | Unas 60–80 fotos achicadas, o 5 originales. Más que eso es un abuso, no una factura |
| Cantidad | sin tope | sin tope | Como pediste |
| Por vuelta de recogida (nuevo) | — | **12 fotos o 12 MB**, dentro de los 4 min que ya tiene la vuelta | Una vuelta normal (2–3 turnos con 2 fotos) no cambia |

**Recogida por partes.** Hoy un turno se escribe solo cuando bajaron todas sus fotos. Con el tope por vuelta:

1. La vuelta baja fotos hasta llenar el cupo. Si a un turno le quedan fotos, **igual se escribe** en la pestaña y se confirma al servicio: el turno entra a la cola enseguida.
2. Las fotos que faltan quedan anotadas en el mismo JSON `Fotos` como `{id, pendiente: true, tipo, bytes, sha256}`. No hace falta columna nueva. La cola muestra «fotos: 3 de 9 (bajando…)».
3. La vuelta siguiente **primero completa las pendientes** (por `GET /turnos/<id>/fotos/<foto_id>`, que sirve también para turnos ya confirmados) y después recoge turnos nuevos.
4. El servicio ya retiene las fotos 30 días después de confirmado; la retención pasa a contar desde que el WMS las tiene todas. El puente DRIVE borra las fotos de un turno solo cuando la confirmación trae `fotos_pendientes: []`.

---

## 1. Datos para estimar (hechos, solo lectura)

### 1a. Parte B de la etapa 1: tiempos por proveedor

Entregado en [tiempos-proveedor.md](../etapa-01/tiempos-proveedor.md), `tiempos_proveedor.csv` (local, fuera del repositorio: datos del SIC) (por proveedor × almacén), `foto_oc_abiertas.csv` (local, fuera del repositorio: datos del SIC) (Q5) y el script repetible [tiempos_proveedor.py](../etapa-01/tiempos_proveedor.py). Q2, Q3 y Q5 corrieron el 14/10 contra DPE: 560, 552 y 1,004 filas, menos de 2 s cada una.

| Hallazgo | Dato |
|---|---|
| **El re-guardado no cambia la fecha de la cabecera.** Mueve `FechaInicio` de las líneas, que es justo lo que filtra el WMS | 38 OC de 531 (7%), casi todas de PLASTIFAR en el 101; las líneas quedan una mediana de 7 días después de la cabecera. `MODIFICADO` de la cabecera no sirve de señal (cambia en 391 por cualquier guardado). La observación está vacía en 558 de 559: la pista de los espacios no aparece |
| Fuera de secuencia (fecha de cabecera que no corresponde al número) | 1 OC (20300272, fechada 72 días por delante de sus vecinas). Se aparta |
| Llegadas | 459 OC con llegada (204 por REC del WMS, 255 por entrada del SIC); 72 sin llegada |
| **Días desde la OC hasta la llegada (sin intercompañía)** | **mediana 1, P25 0, P75 5, P90 11**. Igual en los tres almacenes |
| B3: desfase entrada del SIC − REC | mediana 0 días, P90 2; el 61% el mismo día |
| B6: más de 30 días | 4 OC de 458 |
| B8: contaminación | Medir con la fecha de línea (como el WMS) acorta el P90 de 11 a 9 días; las 37 OC de líneas movidas tienen mediana 5 y P90 21. Sin ellas las métricas no cambian |
| `FechaEntrega` de la cabecera | Siempre igual a `Fecha`: no sirve |
| Intercompañía excluidas | OPTIMAR IMPORTACIONES SRL (26) y D PLASTICOS EDISON (2) |

**Lo que esto significa para el corte:** la OC **no anuncia** la llegada; Compras la crea cuando el camión está por llegar. Las «llegadas esperadas del día» de la TV son, en la práctica, **las OC abiertas recientes sin llegada**: «puede llegar hoy» mientras su edad no pase del P75 del proveedor (5 días en general), «pendiente» hasta el P90 (11) y después «atrasada». Los parámetros quedaron en `turnos/parametros/llegadas.json`.

### 1b. Cuánto dura una recepción

Entregado en [duraciones.md](duraciones.md) y `turnos/parametros/duraciones.json`, con el script [duraciones.py](duraciones.py).

| Paso | n |
|---|---|
| Guardados de Logística en el historial | 434 |
| REC distintas | 328 |
| Sin horas o ilegibles | −121 |
| Salida antes o igual que la llegada | −24 |
| Más de 8 horas | −2 |
| **Quedan** | **181** |

- **General:** mediana **111 min**, P25 44, P75 200, P90 313. Por almacén: 101 → 111 (n 139), 203 → 85 (n 28), 202 → 194 (n 14).
- **Por proveedor con muestra (≥5):** PLASTIFAR 133 (n 109), COMERCIAL MIDA 90 (18), GRUPO PPF 42 (12), INDUSTRIAS NIGUA 96 (7), MEGAPLAX 76 (6).
- **Por tamaño:** 1 línea 85 · 2–3 96 · 4–6 120 · 7–10 157 · 11+ 140. Por unidades sí hay escalera: ≤50 → 30 min, 51–150 → 62, 151–400 → 106, 401–1000 → 200. Recta `minutos = 105 + 9 × líneas`, R² 0.07.
- **¿Proveedor o tamaño?** Dentro de la muestra el proveedor explica más (η² 0.19 contra 0.07), pero es porque muchos proveedores tienen pocos casos. **Fuera de muestra** (dejando cada caso afuera) los cuatro modelos se equivocan igual: 83–86 min de error medio. Ninguno gana por 5 minutos.
- **Dato de arranque, y pesimista:** son horas tecleadas a mano por Logística, de la llegada del camión a su salida; incluyen la espera en patio. La atención real del turno va a ser más corta.

---

## 2. Modelo de estimación

**Duración de un camión** (`turnos/estimador.py`, funciones puras):

1. **Base:** la mediana general del almacén (`duraciones.json`): 111 min hoy.
2. **Proveedor:** si tiene 5 o más casos y su mediana se aparta más de 15 min de la base, se usa la del proveedor. Hoy: PLASTIFAR 133, MIDA 90, PPF 42, NIGUA 96, MEGAPLAX 76.
3. **Tamaño:** si el proveedor llegó por la lista del WMS, se conocen sus líneas y unidades pendientes; con la escalera de unidades (≤50 → 30 … 401–1000 → 200) se toma la **menor** entre la del proveedor y la del tamaño. Sin proveedor ni tamaño, la base.
4. **Recalibración** reemplaza 1–3 con las horas reales.

**Hora estimada de un turno nuevo:**

- Un «muelle» por unidad de capacidad (1, configurable a 2).
- El que está en atención ocupa su muelle desde `atencion_inicio` hasta su **salida**; si no hay salida, hasta `atencion_inicio + duración`, con un mínimo de 5 min por delante.
- Los que esperan se asignan en orden al muelle que se libere antes, cada uno con su duración.
- El nuevo toma el primer muelle libre después de todos.
- **Almuerzo:** si la hora de inicio cae dentro, se corre al final del almuerzo (y el muelle también).
- **Cierre:** si la hora estimada pasa del cierre de recepción, **no se da turno**.
- **Días sin recepción:** sábados, domingos y la lista de feriados → no se da turno y la página dice el siguiente día hábil.
- **Redondeo** hacia arriba a 5 min (o 10, configurable).

**D13 (decidir):** con el dato de arranque pesimista, al tercer camión en espera la hora ya se va más de 5 horas y se negarían turnos de más. Propongo que **la negativa se decida con la estimación optimista (P25: 44 min por camión)** y la hora que se muestra con la mediana: solo se niega el turno cuando ni en el mejor caso se alcanza antes del cierre. Cuando la recalibración ya tenga datos reales, se vuelve a la mediana para las dos cosas.

**Lo que ve el chofer:** «Turno 7 · 3 camiones antes · Le podemos atender a las 10:45 aprox.». La página se actualiza sola cada 45 s. Si no hay parámetros cargados para el almacén, muestra el turno y cuántos hay antes, sin hora.

**Intento sin turno:** queda en la tabla `intentos_turno` (puerta, hora, empresa si la puso, hora estimada, motivo `cierre` o `dia_sin_recepcion`), fuera de la cola. El encargado puede registrarlo a mano con «Registrar llegada» como hoy.

**Recalibración:** `turnos/recalibrar.py` toma los turnos **completos** del servicio (llegada, `atencion_inicio`, `atencion_fin`, salida) y recalcula por almacén la base, los proveedores con ≥5 casos y la escalera; escribe `duraciones.json` (y guarda el anterior en `duraciones.anterior.json`) cuando el almacén junta **20 turnos completos**. Propuesta: **cada lunes a las 06:00**, corrido por el propio servicio (el hilo que hoy limpia fotos), sin tarea programada aparte. Mide dos cosas: la atención (Atender → REC) y la ocupación del muelle (Atender → salida); el estimador usa la segunda.

---

## 3. Parámetros por almacén: dónde viven

**Propuesta: `turnos/parametros/almacenes.json`**, junto a `duraciones.json` y `llegadas.json`, con esta forma y **sin valores** (te los pido en la sección 12):

```json
{
  "feriados": [],
  "dias_sin_recepcion": ["S", "D"],
  "redondeo_min": 5,
  "almacenes": {
    "101": {"apertura": "", "cierre": "", "almuerzo": ["", ""], "capacidad": null},
    "202": {"apertura": "", "cierre": "", "almuerzo": ["", ""], "capacidad": null},
    "203": {"apertura": "", "cierre": "", "almuerzo": ["", ""], "capacidad": null}
  }
}
```

- Se edita con el Bloc de notas; el servicio lo **relee solo** cuando cambia (por fecha de modificación), sin reiniciar.
- `python turnos/parametros.py` lo valida y lo muestra; con un valor mal escrito el servicio avisa al arrancar y el estimador queda apagado para ese almacén (la página sigue dando turnos, sin hora).
- Va en git (no tiene secretos).

**Alternativa**, para cuando el servicio viva en el servidor de la empresa: una pestaña `WMS_Turnos_Parametros` en el libro, que el WMS empuje al servicio junto con la lista de proveedores. Más cómoda para quien no entra al servidor; la dejo para la subida a producción, salvo que la prefieras ya.

---

## 4. Lo que se construye, pieza por pieza

### 4.1 Empresa opcional al registrarse

- **Página del chofer:** campo «¿De qué empresa viene? (opcional)». Desde 3 letras consulta `GET /t/<puerta>-<código>/empresas?q=pla` y muestra hasta **8** coincidencias; con menos de 3 letras no consulta y el servicio responde vacío. Nunca hay una lista completa. Si elige una, va `proveedor_id`; si escribe y no elige, se guarda el texto (`empresa_texto`, hasta 60 caracteres) para que el encargado lo vea.
- **Lista de proveedores:** el WMS la manda al servicio **cada 15 minutos dentro del horario**, desde la misma vuelta de la recogida (sin disparador nuevo): `POST /api/v1/proveedores` con `{almacen, generado, proveedores: [{id, nombre, ocs, lineas, unidades}]}`, una llamada por almacén. Sale de una consulta nueva al SIC por sucursal (`turnosSqlProveedoresAbiertos`: OC abiertas con pendiente, agrupadas por proveedor, misma regla de pendiente de D9, sin CTE ni `--`). El servicio guarda la última lista por almacén y **no lee el SIC**.
- **Al atender:** el modal muestra «El chofer dijo: PLASTIFAR SA» (o el texto libre) y deja el proveedor preseleccionado; el encargado confirma o corrige. La confirmación viaja al servicio en el evento `llamado` (`proveedor_id`), y así el estimador mejora la duración de ese turno.

### 4.2 Hora estimada

Sección 2. Además:

- La respuesta del `POST /t/…` trae `estimacion: {delante, hora, sin_hora_motivo}` y deja una **cookie firmada** con el turno (sección 4.4).
- `GET /t/<puerta>-<código>/mi-turno` devuelve `{numero, estado, delante, hora_estimada, llamado, salida}`; la página lo consulta cada 45 s.
- `POST /t/<puerta>-<código>/me-voy`: solo en espera; el turno pasa a `cancelado` con motivo «Se fue sin ser atendido». El WMS lo aplica en la siguiente sincronización.
- Sin parámetros del almacén: sin hora, con posición.

### 4.3 Llamado y estados en vivo

**Del WMS al servicio** (`Controller_Turnos.js`), en el momento de cada acción:

| Acción en el WMS | Evento | Qué hace el servicio |
|---|---|---|
| Atender | `llamado` (+ `proveedor_id` confirmado) | Marca `atencion_inicio`; la página del chofer y la TV muestran «Turno N, pase a recepción» |
| Soltar | `espera` | Vuelve a la cola |
| Crear REC | `atendido` | Marca `atencion_fin`; el muelle sigue ocupado hasta la salida |
| Rechazar sin OC / Cancelar | `rechazado` / `cancelado` | Sale de la cola |
| Camión salió | `salida` (origen `WMS`) | Libera el muelle |

- **HTTP:** `POST /api/v1/turnos/<id>/eventos` `{tipo, hora, usuario, wms_id, proveedor_id?}`; idempotente por `(turno, tipo, hora)`. Si falla, la acción del WMS **no se deshace**: la sincronización siguiente lo repara.
- **Sincronización:** la vuelta de cada minuto pasa a usar `POST /api/v1/sincronizar`, que en **una sola llamada** manda el estado de toda la cola del día (`{cola: {almacen: [{servicio_id, wms_id, estado, atencion_inicio, atencion_fin, salida, proveedor_id}]}}`) y recibe `{nuevos, cambios, cursor}`: los turnos nuevos (como hoy) y los cambios que nacieron en el servicio (`salida` por QR, `me_voy`). `GET /api/v1/turnos` se mantiene para compatibilidad.
- **DRIVE:** carpetas nuevas en el puente: `eventos/<uuid>.json` y `estado/cola.json` (las escribe el WMS), `cambios/<id>.json` y `proveedores/<almacen>.json` (una las escribe el puente, la otra el WMS). Mismo código del WMS, distinto transporte. Entre el toque de «Atender» y el celular pasan **1 a 2 minutos** por Drive; los «segundos» del criterio de terminado solo se cumplen con HTTP, es decir, con el servidor.
- **En el celular:** al pasar a `llamado`, banner grande, `navigator.vibrate` (Android) y un tono por WebAudio. El tono solo suena si hubo un toque previo en la página: después de escanear otra vez, aparece un botón «Activar aviso». iPhone no vibra desde el navegador; queda el tono y el banner. Lo documento como límite.

### 4.4 Salida por QR

- **La cookie:** al registrarse, el servicio deja `turno_<puerta>` con un token firmado (HMAC con un secreto nuevo `TURNOS_SECRETO`, que `preparar.py` genera y nunca muestra), `HttpOnly`, `SameSite=Lax`, válida hasta las 06:00 del día siguiente. Copia en `localStorage` por si el navegador la pierde. No sirve para ver otros turnos.
- **Al volver a escanear**, la página reconoce el turno y, según el estado, ofrece: «Me voy sin ser atendido» (en espera), **«Registrar salida»** (atendido), o nada (ya salió / cancelado) y el botón «Nuevo registro».
- `POST /t/<puerta>-<código>/salida`: solo con estado `atendido`; si no, 409 con el motivo. Guarda `salida` y `salida_origen = QR`.
- **Si el chofer no la registra:** en la cola, lista «En patio» (atendidos de hoy sin salida) con **«Camión salió»** → `turnoSalida(token, turnoId)`; el WMS escribe y manda el evento.
- **Adónde llega la hora** (en la recogida, para la de QR; en el acto, para la del WMS):
  1. la pestaña del turno (columnas nuevas `HoraSalida` y `SalidaOrigen`);
  2. la **columna M** de la REC (`HoraSalida`); la L no se toca, sigue siendo el contador de recuentos;
  3. el historial de Logística: la hora de salida de la **última fila** de esa REC; si la REC no tiene fila, se agrega una con los datos del turno.
- **Logística:** en las REC de turno, la hora de salida pasa a solo lectura (ya lo están placa, chofer, llegada y documentos).

### 4.5 Columnas nuevas en `WMS_Recepcion_Llegada`

`ProveedorChofer` (id), `EmpresaTexto`, `HoraEstimada`, `HoraSalida`, `SalidaOrigen`, `CanceladoPor`. Van al final de `TURNOS_COLUMNAS` (29 → 35). `_turnosHoja_()` pasa a **agregar los encabezados que falten** al final de la pestaña existente, así la del clon no hay que rehacerla. El cierre no cambia: la pestaña sigue en `OPCIONALES` y se lee por nombre de encabezado; actualizo la fila de `DICCIONARIO_DATOS.md`.

---

## 5. Cambios al contrato de la API

Todos **aditivos**; lo de hoy sigue funcionando. Se documentan en `contrato-api.md` (versión del 14/10 → corte 1.1).

**Página pública**

| Ruta | Nueva | Qué hace |
|---|---|---|
| `GET /t/<puerta>-<código>` | cambia | Si hay cookie de turno, muestra el estado del turno en vez del formulario |
| `POST /t/<puerta>-<código>` | cambia | Campos nuevos `proveedor_id` y `empresa_texto` (opcionales). Respuesta con `estimacion`. Deja la cookie. **409 `sin_turno`** `{motivo: 'cierre' \| 'dia_sin_recepcion', vuelva: 'YYYY-MM-DD'}` cuando no se da turno |
| `GET /t/<puerta>-<código>/empresas?q=` | sí | Hasta 8 `{id, nombre}`; vacío con menos de 3 letras. 20 consultas por minuto e IP |
| `GET /t/<puerta>-<código>/mi-turno` | sí | Estado del turno de la cookie. 404 sin cookie |
| `POST /t/<puerta>-<código>/me-voy` | sí | Cancela el propio turno en espera. 409 si no está en espera |
| `POST /t/<puerta>-<código>/salida` | sí | Registra la salida del propio turno atendido. 409 si no está atendido |
| `GET /pantalla/<almacen>-<código_tv>` y `/datos` | sí (al final) | La TV: HTML y su JSON. Código propio por almacén, distinto del QR |

**API privada** (misma clave en `X-Turnos-Clave`)

| Ruta | Qué hace |
|---|---|
| `POST /api/v1/sincronizar` | Estado de la cola del WMS → turnos nuevos + cambios del servicio + cursor. Reemplaza la lista en la recogida |
| `POST /api/v1/turnos/<id>/eventos` | `llamado`, `espera`, `atendido`, `rechazado`, `cancelado`, `salida`. Idempotente |
| `POST /api/v1/proveedores` | Lista de proveedores con OC abierta de un almacén, con líneas y unidades pendientes |
| `GET /api/v1/turnos`, `/<id>`, `/fotos/<foto_id>`, `/confirmar` | Sin cambios |

**El turno** suma: `proveedor_id`, `empresa_texto`, `estimacion`, `atencion_inicio`, `atencion_fin`, `salida`, `salida_origen`, `cancelado_por`.

**Códigos nuevos:** 409 `sin_turno`, 409 `estado_no_permite`.

---

## 6. Archivos

### Servicio (`turnos/`)

| Archivo | Cambio |
|---|---|
| `estimador.py` | **Nuevo.** Funciones puras: duración de un camión, simulación de muelles, almuerzo, cierre, días sin recepción, redondeo |
| `parametros.py` | **Nuevo.** Carga y valida `parametros/almacenes.json`, `duraciones.json` y `llegadas.json`; relectura por fecha de modificación |
| `recalibrar.py` | **Nuevo.** Recalcula `duraciones.json` con turnos completos |
| `almacen.py` | Columnas nuevas en `turnos`; tablas `eventos`, `intentos_turno`, `proveedores_almacen`; migración como la del NCF |
| `servicio.py` | Rutas nuevas (sección 5); cookie firmada; cupo del `empresas` |
| `validar.py` | `empresa_texto`, `proveedor_id`, un dígito en la factura (D12), ceros a la izquierda en la llave |
| `config.py`, `preparar.py`, `.env.example` | `TURNOS_SECRETO`, `TURNOS_FOTO_MAX_MB=5`, `TURNOS_ENVIO_MAX_MB=25`, `TURNOS_PROVEEDORES_MIN=15` |
| `puente.py` | Carpetas `eventos/`, `estado/`, `cambios/`, `proveedores/`; fotos pendientes |
| `qr.py` | `--tv`: código y página de cada pantalla (al final) |
| `plantillas/turno.html` | Empresa con búsqueda; vista «mi turno» con hora, llamado, «Me voy» y «Registrar salida» |
| `plantillas/pantalla.html` | **Nuevo**, al final. La TV |
| `banco_turnos.py`, `simular_wms.py` | Casos nuevos |
| `banco_estimador.py` | **Nuevo** |

Sin librerías nuevas: la firma de la cookie es `hmac` de la biblioteca estándar.

### WMS de pruebas (`WMS - CLON/`)

| Archivo | Cambio |
|---|---|
| `Turnos_Logica.js` | Llave con ceros; columnas nuevas; `turnosSqlProveedoresAbiertos`; armado de `sincronizar` y de eventos; fotos pendientes; listas «En patio» |
| `Controller_Turnos.js` | Recogida por partes; `sincronizar` en vez de listar; publicación de proveedores cada 15 min; eventos en `turnoAtender`, `turnoSoltar`, `turnoCrearREC`, `turnoRechazarSinOC`, `turnoCancelar`; `turnoSalida`; la salida a la REC (col. M) y al historial; encabezados que faltan |
| `Controller_Logistica.js`, `JS_Logistica.html` | Hora de salida en solo lectura para REC de turno |
| `JS_Turnos.html`, `View_Turnos.html` | «El chofer dijo», lista «En patio» con «Camión salió», fotos «3 de 9», hora estimada en la cola |
| `WMS_Setup.js` | Las columnas nuevas |

### Pruebas (`pruebas_wms/`)

`turnos_logica.test.js`, `recoger.test.js`, `atencion.test.js`, `render_cola.test.js`, `gas_falso.js` y `servicio_de_prueba.py`.

### Cierre y documentos

`cierre_semanal/DICCIONARIO_DATOS.md` (columnas de `stg.wms_llegada`); `planificacion/etapa-02/contrato-api.md`, `README.md`, `subida-produccion.md`; `planificacion/estado-del-proyecto.md`; este plan.

### No se tocan

Producción, `Controller_Recepcion.js`, `Controller_Inventario.js`, el exportador, `extraer_wms.py` (la pestaña ya es opcional y se lee por encabezado).

---

## 7. Pantalla de TV (al final del corte)

- Una página por almacén, `GET /pantalla/<almacen>-<código_tv>`, servida por el servicio; el código lo crea `qr.py --tv` y no es el del QR.
- Muestra: en espera (número, hora de llegada, minutos esperando), en atención (número y desde cuándo), el **llamado** del siguiente en grande con tono, y las **llegadas esperadas** de hoy con los datos de 1a. Nada de chofer, placa ni proveedor en los turnos.
- **D14 (decidir):** las «llegadas esperadas» ¿con nombre de proveedor o solo la cuenta («3 llegadas probables hoy»)? La regla de privacidad de la TV dice sin proveedor; el dato de 1a es por proveedor. Recomiendo la cuenta, y el detalle en la cola del WMS.
- Se actualiza cada 10 s (`/datos`); si dos lecturas seguidas fallan, muestra una franja «Sin conexión desde HH:MM».
- La lista de esperadas la calcula el WMS con la consulta de proveedores (OC abiertas sin llegada, edad contra P75/P90 del proveedor) y viaja en el mismo `POST /api/v1/proveedores`.
- **Mini PC:** instrucciones en `planificacion/etapa-02b/mini-pc.md`: Chrome en modo quiosco (`--kiosk --autoplay-policy=no-user-gesture-required`), arranque automático con el usuario local, sin cuenta de Google, pantalla sin apagado, sonido por HDMI, y un acceso directo para reabrir. Cualquier Mini PC sencilla alcanza (Intel N100 o parecido, 8 GB); mejor por cable que por Wi-Fi.

---

## 8. Plan de pruebas

**Estimador (`banco_estimador.py`, sin servidor):**
- cola vacía → ahora + redondeo;
- uno en atención con 30 min andados y duración 111 → 81 min; con salida registrada → libre;
- capacidad 1 contra 2 con cuatro en espera;
- la hora cae en el almuerzo → al final del almuerzo; el muelle también;
- pasa el cierre → `sin_turno` con `cierre`; con la regla optimista (D13), caso que se niega y caso que no;
- sábado, domingo y feriado → `sin_turno` con el siguiente día hábil (que salta feriados);
- redondeo a 5 y a 10;
- proveedor con muestra, sin muestra y tamaño conocido; parámetros vacíos → sin hora;
- recalibración con 25 turnos sintéticos: reemplaza; con 15: no.

**Servicio (`banco_turnos.py`):** empresas (2 letras → vacío; 3 → hasta 8; nunca todas), cookie firmada y manipulada, `mi-turno`, `me-voy` solo en espera, `salida` solo en atendido, `sin_turno` registra el intento y no numera, `sincronizar` (nuevos + cambios + cursor, idempotente), eventos repetidos, proveedores reemplaza la lista, topes 5/25 MB, llave con ceros (`casos_validacion.json`).

**WMS (Node):** llave con los formatos reales; recogida por partes (30 fotos → tres vueltas, la fila existe desde la primera); `sincronizar` arma la cola del día; cada acción manda su evento y la falla del evento no deshace la acción; `turnoSalida` escribe pestaña, col. M y el historial; Logística en solo lectura; encabezados que faltan se agregan; render: «El chofer dijo», «En patio», «3 de 9».

**Puente:** ida y vuelta por las carpetas nuevas con el servicio real.

**Clon:** el recorrido completo con DRIVE: registro con empresa y hora estimada, Atender → llamado en el celular, REC, salida por QR y por el WMS, hora en Logística, `me-voy`, un intento después del cierre (con un cierre de prueba a las 15:00 en el JSON), y las pruebas que quedaron del corte 1.

---

## 9. Riesgos

1. **Arranque pesimista.** 111 min por camión incluye la espera: las horas saldrán largas las primeras semanas. Mitigación: D13 y la recalibración a los 20 turnos.
2. **El celular no siempre avisa.** iPhone no vibra; el tono necesita un toque previo; en modo privado se pierde la cookie. El encargado siempre puede marcar la salida y la TV siempre llama.
3. **Por Drive todo tarda 1–2 min.** «En segundos» solo con HTTP, en el servidor.
4. **La lista de proveedores envejece 15 min.** Un proveedor con OC nueva no aparece hasta la próxima publicación; el chofer puede escribir el nombre.
5. **Tres consultas más al SIC cada 15 min** (una por sucursal, ~1 s cada una). Si pesan, se baja a 30 min.
6. **Columnas nuevas en una pestaña que ya existe.** Lo resuelve el agregado automático de encabezados; igual se prueba en el clon antes.
7. **Dos relojes.** La hora estimada sale del reloj del servicio; los eventos llevan la hora del WMS. Se guardan las dos y manda la del servicio en la pantalla.
8. **La OC no predice.** Las «esperadas» son OC recientes, no un pronóstico; conviene decirlo en la pantalla («probables»).
9. **La cookie en un celular compartido** (dos choferes, un teléfono): «Nuevo registro» reemplaza la cookie; el turno anterior sigue vivo para el encargado.
10. **Fotos pendientes y retención:** si el WMS tarda días en completarlas, el servicio no debe borrarlas; la retención cuenta desde que están completas.

---

## 10. Cuotas de Apps Script (día hábil, `L-V 07:00-19:00`, 40 turnos)

| Concepto | Corte 1 | Corte 1.1 | Límite diario (Workspace / gratuita) |
|---|---|---|---|
| `UrlFetch`: sincronizar (antes, listar) | 720 | 720 | 100,000 / 20,000 |
| `UrlFetch`: fotos + confirmar | ~120 | ~120 (las partes no agregan llamadas: una por foto) | |
| `UrlFetch`: eventos | 0 | ~240 (6 por turno) | |
| `UrlFetch`: proveedores (disparador propio cada 15 min, en horario) | 0 | 48 × 3 = 144 | |
| **Total `UrlFetch`** | **~840** | **~1,220** | |
| Consultas al SIC desde el WMS | las de atención | + 288 de proveedores (2 por almacén y corrida: resumen 0.4–1.6 s y detalle reciente < 0.5 s) | — |
| Tiempo de disparadores | ~24 min | **~34 min**: recogida 720 × 1.6 s ≈ 19 min + eventos 240 × 1 s ≈ 4 min + proveedores 48 corridas × ~12 s ≈ 10 min + fotos ≈ 1 min | 6 h / 90 min |

**Medido el 15/10:** la primera publicación de proveedores dentro de la recogida tardó 53 s (una consulta por almacén con 862 + 493 + 249 líneas pasando por JDBC). Desde entonces va en su propio disparador (`turnosPublicarProveedores`, cada `TURNOS_PROVEEDORES_MIN`), con dos consultas por almacén (resumen por proveedor + detalle de los últimos 30 días) y con la mercancía limitada a la ventana P90 de cada proveedor. `turnosProbarProveedores` deja los tiempos por almacén en el registro; la estimación de 12 s por corrida se confirma con esa medida.

Con DRIVE no hay `UrlFetch`; el costo es de `DriveApp`, parecido en tiempo. Sigue pendiente medir el exportador en producción.

---

## 11. Decisiones abiertas

| # | Decisión | Mi recomendación |
|---|---|---|
| D11 | Ceros a la izquierda: número completo o cada tramo numérico | Número completo |
| D12 | Exigir al menos un dígito en el documento | Sí |
| D13 | Negar el turno con la estimación optimista (P25) mientras dure el dato de arranque | Sí |
| D14 | Llegadas esperadas en la TV: con proveedor o solo la cuenta | Solo la cuenta |
| D15 | Parámetros en `almacenes.json` ahora; pestaña del WMS con la subida a producción | Sí |
| D16 | Recalibración los lunes 06:00, desde el propio servicio, al juntar 20 turnos completos por almacén | Sí |

---

## 12. Lo que necesito de ti

**Para el plan (ahora):**
1. Las decisiones D11 a D16.
2. **Los parámetros, por almacén (101, 202, 203):** hora de apertura y de **cierre de recepción**, inicio y fin del **almuerzo**, **capacidad** (1 o 2) y el **redondeo** (5 o 10 min). Y la **lista de feriados** que vale para los tres (los del año que viene también, si ya los tienes). Los dejo vacíos hasta que me los des.

**Durante el corte (te aviso en el momento, con el paso exacto):**
3. `clasp login` con la cuenta del clon sigue vigente; antes del push te muestro la evidencia de la regla 2.
4. En el clon: nada que cargar en propiedades para este corte (la clave y el transporte ya están). Si prefieres otra frecuencia de la lista de proveedores, una propiedad `TURNOS_PROVEEDORES_MIN`.
5. Para la prueba del cierre de recepción en el clon, un cierre de mentira (por ejemplo 15:00) en el JSON durante la prueba.
6. **Al final:** la Mini PC y el televisor para la pantalla.

---

## 13. Orden de trabajo

1. Punto 0: llave con ceros y casos reales; topes y recogida por partes, con sus pruebas. Commit.
2. Servicio: `parametros.py` y `estimador.py` con `banco_estimador.py`. Commit.
3. Servicio: migración de SQLite, empresa, `mi-turno`, `me-voy`, `salida`, intentos, `sincronizar`, eventos, proveedores; puente; bancos. Commit.
4. WMS: lógica pura y pruebas Node (llave, columnas, SQL de proveedores, `sincronizar`, eventos, salida). Commit.
5. WMS: recogida por partes, sincronización, eventos, publicación de proveedores, `turnoSalida`, salida a la REC y al historial; Logística. Commit.
6. Pantallas del WMS y página del chofer (empresa, estado en vivo, llamado, salida). Commit.
7. Push al clon con la evidencia de la regla 2 y tu visto bueno; recorrido completo con el puente DRIVE.
8. Recalibración. Commit.
9. Pantalla de TV y `mini-pc.md`. Commit.
10. Documentos: contrato, README, subida a producción, estado del proyecto. Resumen de 10 líneas, `git status` y evidencia del clon.

---

## 14. Avance (15/10/2026)

| Paso | Estado |
|---|---|
| 1. Punto 0: llave y fotos por partes | Hecho y probado |
| 2. Parámetros y estimador | Hecho (`parametros.py`, `estimador.py`, 49 comprobaciones) |
| 3. Servicio: empresa, hora, cookie, me voy, salida, eventos, sincronizar, proveedores, puente | Hecho (75 + 30 comprobaciones) |
| 4. Lógica del WMS | Hecho (25 pruebas) |
| 5. Controlador del WMS, Logística, pantallas | Hecho (65 pruebas Node en total) |
| 6. Página del chofer | Hecha y vista en el navegador |
| 7. Push al clon y recorrido con el puente | **Pendiente de tu visto bueno** (evidencia de la regla 2 en el mensaje) |
| 8. Recalibración | Hecha (`recalibrar.py`, los lunes 06:00 desde el servicio; 16 comprobaciones) |
| 9. Pantalla de TV y Mini PC | Hecha (`pantalla.html`, `qr.py --tv`, `mini-pc.md`) |
| 10. Documentos | Hechos: contrato, README, subida a producción, resultados, diccionario, estado |

Lo que cambió respecto del plan al construir:
- La duración por **tamaño** usa la escalera por **unidades** (`por_tramo_unidades` en `duraciones.json`); la recalibración la retira porque el servicio no mide unidades por turno.
- El evento `llamado` no lleva proveedor (el encargado lo elige después); el proveedor confirmado viaja en `atendido`. Si el `llamado` se pierde, la sincronización pone `llamado_en` desde `atencion_inicio` para que la TV lo muestre.
- Por DRIVE, el estado de la cola va en `estado/cola.json` y los cambios del servicio en `cambios/<seq>.json`, que el WMS tira al aplicarlos; no hay cursor.
- `TURNOS_CURSOR` (HTTP) la escribe el WMS en las propiedades del script.
- **15/10, durante el recorrido:** la publicación de proveedores salió de la recogida a su propio disparador; el servicio manda las ventanas P90 (`ventanas`) y el WMS las usa para la mercancía de las llegadas probables; la página del chofer consulta cada 15 s cuando es el siguiente o faltan menos de 10 min; un «Me voy» antes de que el WMS tome el turno nace cancelado.
- **16/10, horarios y apertura:** llegaron los horarios (10:00–17:00, sin almuerzo, iguales en los tres) y `almuerzo: null` es «no hay» sin aviso. La estimación empieza en el máximo entre la apertura y la hora actual, salvo que ya haya un camión en atención antes de abrir: entonces la cola sale de esa atención. Antes de abrir, la página dice que la recepción empieza después de la carga de los camiones propios. El servicio guarda el primer «Atender» de cada día y almacén (`aperturas_reales`); la recalibración, con 4 o más días de un día de la semana, escribe la mediana en `aperturas.json` y la anota en `recalibracion.md`; `almacenes.json` queda como valor por omisión.
