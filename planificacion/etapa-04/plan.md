# Etapa 4 · Corte 3 · Plan técnico: la OC con QR, el aviso «voy de camino», el conteo provisional y la entrada del ERP ligada

**Estado:** visto bueno del 28/10/2026 para C2 (con las franjas de la TV de C1). **C2, C3 y C4 construidas el 28/10**: el corte 3 queda completo en el clon, a falta del recorrido contigo y de las condiciones P1, P2 y P3. **Decisiones del 28/10 (ya incorporadas):** el conteo provisional nace solo cuando el chofer avisa; la página del chofer captura su ubicación al escanear y el servicio calcula la hora estimada de llegada contra la ubicación del almacén; y, desde ya, **la app de turnos deja de decirle al chofer a qué hora lo atienden** (condiciona al chofer y crea problemas si no se cumple): la hora de llegada estimada del proveedor es para el almacén, que con ella sabe qué tan prioritario es cada camión. Parte de la estructura de ocho pasos que diste el 28/10 y de lo medido en [tiempos-oc-erp-por-proveedor.xlsx](../etapa-03/tiempos_oc_erp.py) y en la [propuesta de la TV](../etapa-03/propuesta-tv-citas.md) (C1 construida). Rama `corte-3`, creada desde `corte-2` cuando se apruebe; sin push al remoto.

Lo leí antes de escribir: el plan del corte 2 (`etapa-03/plan.md`, en especial 4 «Contrato de la copia al WMS», 7 «Catálogo de eventos», 8 «Lectura del SIC» y 13 «Ajustes de control»), `contrato-api.md`, `resultados-pruebas.md`, el código de `turnos/` (`servicio.py`, `citas.py`, `atencion.py`, `existencia.py`, `recibo.py`, `sic_lectura.py`, `puente.py`) y las memorias de la auditoría de entradas del ERP (`recepciones-wms-vs-erp`).

---

## 0. Lo que este corte da por sentado

Tres condiciones que no son código y sin las cuales el corte no rinde. Las pongo primero porque deciden el orden.

| # | Condición | Por qué | Quién |
|---|---|---|---|
| P1 | **Compras emite la OC antes de que el proveedor despache** (propongo: al menos un día antes; se mide cada mes con el Excel: el % de OC entradas el mismo día tiene que bajar del 55%) | Si la OC no existe cuando el camión sale, no hay QR que escanear. Hoy el 55% de las OC se registran el día que el camión ya llegó y la factura del proveedor es anterior a la OC en más de la mitad de esas | Compras, con Victor |
| P2 | **El servicio con nombre fijo y HTTPS** (por ejemplo `recepcion.optimarrd.com`), dentro de la red donde está el SIC y publicado por el firewall | El chofer escanea la OC en el almacén del proveedor, con datos móviles: la IP de esta PC no abre desde fuera. También lo necesita la mini app dentro de Telegram (corte 2, 0.2) y cualquier sucursal nueva | TI, con Victor |
| P3 | **Los 8 ajustes de control** de `etapa-03/plan.md` §13 antes de producción | Siguen pendientes; el ajuste 8 (la reserva de la OC termina con la entrada del SIC) es justamente C4 de este corte | yo, con el visto bueno |

Mientras P2 no exista, C2 se construye y se prueba en esta PC (la página de la OC abre en la red local y con el navegador integrado); lo que no se puede probar es que un chofer la abra desde la calle.

**Lo que no cambia:** las reglas del conteo, del recuento, de las diferencias y de la llegada (corte 2); la TV sin chofer, placa ni factura; el SIC solo se lee; el WMS recibe copias por `sincronizar` y nunca escribe el servicio en el ERP. **La recepción del ERP la sigue registrando Compras en el ERP**: lo automático de C4 es lo de nuestro lado.

---

## 1. El flujo, en los ocho pasos

| Paso | Qué pasa | Dónde | Fase |
|---|---|---|---|
| 1 | Compras emite la OC en el SIC antes del despacho | ERP (P1) | — |
| 2 | Compras imprime la OC **desde el WMS**, con su QR, y se la hace llegar al proveedor (correo a mano por ahora) | WMS: módulo «Imprimir OC» | C2 |
| 3 | La TV muestra «OC emitida · posible llegada en X días» (o «sin plazo conocido») | TV: lista «OC emitidas» | C2 |
| 4 | Al salir, el chofer escanea el QR de la OC: «Voy de camino», marca qué otras OC trae y una hora aproximada. No asegura turno | página pública `/oc/<código>` → **viaje** | C2 |
| 5 | La TV suena y muestra el viaje: proveedor, OC y productos; el almacén recibe el aviso | TV + aviso `viaje.en_camino` | C2 |
| 6 | Nace un **conteo provisional** con los productos del viaje; vale solo cuando el camión registra su turno y el stock del SIC no cambió | mini app, `rec.conteo` provisional | C3 |
| 7 | El chofer escanea el QR de la puerta: el turno nace ligado al viaje; la atención, la REC (con las OC ya marcadas), el conteo, las diferencias y la llegada siguen como hoy | corte 2 | C3 |
| 8 | Compras registra la entrada en el ERP con el id de la REC en **Referencia**; el servicio la ve, liga la entrada a la REC, cierra el paso de logística en el WMS, termina la reserva de la OC y deja la llave de la auditoría. Si la entrada no aparece a los N días, Compras recibe la tarea | servicio (lectura del SIC) + copia al WMS | C4 |

**Varias OC en un camión (tu pregunta):** el QR es por OC, pero la unidad es el **viaje**. Al escanear una OC, la página muestra las otras OC abiertas del mismo proveedor para ese almacén y pregunta «¿trae también estas?»; lo que marque va en el mismo viaje. Si escanea dos QR del mismo proveedor en menos de 30 minutos, el servicio las junta. Una OC que no estaba en la lista se agrega en la puerta, como hoy. Las entregas parciales caben: el viaje dice qué OC vienen; cuánto de cada una lo dice el conteo de llegada.

---

## 2. Datos nuevos (SQL Server, `sql/009_viajes.sql` y `sql/010_entrada_erp.sql`)

| Tabla / columna | Para qué |
|---|---|
| `turnos.oc_enlace` (orden_id, almacen, proveedor_id, codigo, creado_en, impreso_en, impreso_por) | el código aleatorio del QR de cada OC (como el de las puertas: sin él, 404 sin pistas); lo crea el servicio cuando el WMS lo pide; se puede anular |
| `turnos.viaje` (viaje_id, almacen, proveedor_id, proveedor_nombre, avisado_en, distancia_km, llegada_estimada, estimacion_fuente (`ubicacion` \| `manual` \| `ninguna`), estado, turno_id, huella, vencido_en) | el aviso del chofer con su hora estimada de llegada (sin coordenadas); `estado`: `en_camino` → `llego` (al registrar el turno) \| `vencido` (cerró el día sin turno) \| `cancelado` |
| `turnos.parametros/almacenes.json`: `ubicacion` por almacén; `citas.json`: `velocidad_kmh`, `factor_calle` | la ubicación del almacén y los parámetros de la hora estimada, recalibrados los lunes con los viajes que llegaron |
| `turnos.viaje_oc` (viaje_id, orden_id, marcada_por_chofer, productos) | las OC del viaje, con la mercancía esperada en ese momento (lo que manda el WMS en `esperadas`) |
| `turnos.turnos.viaje_id` | el turno que cumplió el viaje |
| `rec.conteo.viaje_id`, `rec.conteo.provisional` (bit), `rec.conteo.confirmado_en`, `rec.conteo.descartado_motivo` | el conteo provisional (C3) y su destino |
| `rec.recepcion.viaje_id`, `rec.recepcion.entrada_erp_id`, `entrada_erp_fecha`, `entrada_erp_en`, `entrada_erp_fuente` (`referencia` \| `oc`), `entrada_avisada_en` | la entrada del ERP ligada (C4) y el recordatorio a Compras |
| `turnos.meta`: `entrada_erp_cursor` | hasta qué `RecepcionID` del SIC se revisó |

---

## 3. Estados

### 3.1 El viaje

`en_camino` (el chofer avisó) → `llego` (un turno del mismo proveedor y almacén se registró ese día: el servicio liga el más cercano en el tiempo) → sigue el turno. `en_camino` → `vencido` cuando el día cierra (cierre del almacén + 2 h, parámetro) sin turno. `cancelado` si el chofer vuelve a escanear y dice «no voy» (o el encargado lo cancela en la mini app).

### 3.2 El conteo provisional (C3)

Nace **solo, en el momento en que el chofer avisa** (decisión del 28/10), `Por tomar` con `provisional = 1` y la foto del SIC del momento, y el aviso `viaje.en_camino` lleva el botón «Tomar el conteo». Lo toma e inicia un encargado como cualquier conteo (mismas pantallas, con el rótulo «PROVISIONAL · hasta que llegue el camión»). Cuando el turno del viaje se atiende y nace la REC, el servicio vuelve a leer el stock del SIC de esos masters:
- **igual:** el conteo pasa a ser el conteo 1 de la REC (`confirmado_en`), con lo contado tal cual; la REC sigue a «Existencia en curso / cerrada» por las reglas de siempre;
- **cambió** (una venta o un traslado entre la foto y la llegada): el provisional queda `Cancelado` con `descartado_motivo = "stock cambió"` y la REC nace con un conteo nuevo, como hoy;
- **el camión no llegó ese día:** el provisional queda `Cancelado` («viaje vencido»).
Un conteo provisional **nunca viaja al WMS**: solo el confirmado, como conteo de la REC, con las copias de siempre.

### 3.3 La entrada del ERP (C4)

Una REC «Recibida» tiene además `entrada_erp`: `pendiente` → `ligada` (el servicio encontró la recepción del SIC) y, si pasan N días hábiles (parámetro `entrada_erp_dias_habiles`, propongo 2) sin ligarse, `avisada` (Compras recibió la tarea) hasta que se ligue. La reserva de la OC por lo recibido (plan corte 2, 4.5) termina al ligarse, no a los 30 días (ajuste 8 de §13).

---

## 4. Contrato con el WMS

### 4.1 El módulo «Imprimir OC» (WMS, Apps Script)

- Entrada en el menú de Recepción (Compras). Lista las OC abiertas de un proveedor con lo que el WMS ya lee del SIC (la misma consulta que arma `esperadas`).
- Pide al servicio el enlace de cada OC: `POST /api/v1/oc/enlaces {"almacen": "101", "ordenes": ["10102400", …]}` → `{"enlaces": {"10102400": "https://…/oc/<código>"}}` (clave de la API, como todo lo privado). El servicio crea el código si no existe.
- Pinta la OC para imprimir: cabecera (proveedor, OC, almacén, fecha), las líneas (producto, cantidad, UMB), el QR (`qrcode.js` incluido en el HTML; no sale a internet) y el texto: «Chofer: al salir hacia el almacén, escanee este código y marque que va de camino. No asegura turno: en la puerta escanee el QR del almacén.» La impresión usa el diálogo del navegador (papel o PDF). El envío automático por correo queda para después, como dijiste.
- La lógica de armar la impresión es pura (`Turnos_Logica.js`) y se prueba en Node; el renderizador con `banco_render`-style de DOM de mentira.

### 4.2 Lo que viaja al WMS (copias, por `sincronizar`)

| Copia | Cuándo | Qué escribe el WMS |
|---|---|---|
| `rec.crear` (ya existe) | la REC nace del viaje | igual que hoy; además `Metadata_Ordenes` lleva las OC del viaje |
| `rec.entrada_erp` (nueva) | el servicio liga la entrada del SIC | el número de la entrada en la columna P (JSON) y el cierre del paso de logística que hoy teclea Compras; una fila en el historial de Logística «Entrada ERP <id> ligada por <referencia \| OC>» |

La REC manual del WMS no cambia.

---

## 5. Páginas y pantallas

| Dónde | Qué |
|---|---|
| **`GET /oc/<código>`** (pública, como `/t/`) | «PLASTIFAR SA · OC 10102400 · almacén 101 · 4 productos». Botón grande **«Voy de camino»**; debajo, las otras OC abiertas del proveedor con casillas («¿Trae también estas?»). Al tocar el botón la página pide la **ubicación del celular** (el navegador pregunta una vez; solo funciona con HTTPS: otra razón para P2) y la manda con el aviso; si el chofer la niega o el celular no la da, la página pide una hora aproximada a mano (30 min / 1 h / 2 h / más tarde). Sin nombre ni placa (eso es del QR de la puerta). Límite por IP como el del QR. Después: «Avisado a las 13:05. En la puerta escanee el QR del almacén». El mismo código escaneado otra vez el mismo día: «Ya avisó a las 13:05 · ¿otro viaje? · ¿no va?» |
| **La hora estimada de llegada** (servicio, `citas.py`) | con la ubicación del chofer y la del almacén (`almacenes.json`: `ubicacion` lat/lon por almacén, que me das tú) el servicio calcula la distancia en línea recta × 1.3 (factor de calle) ÷ velocidad urbana (30 km/h, parámetro) y guarda en el viaje **solo la distancia y la hora estimada, no las coordenadas**. No se llama a ningún servicio de mapas (regla 3: nada sale a internet). Cada lunes la recalibración compara la hora estimada con la real (aviso → turno) por proveedor y corrige el factor y la velocidad, como hoy corrige las duraciones. Esa hora es **para el almacén** (TV y mini app: «en camino · ~14:00 · 12 km»); al chofer no se le promete nada |
| **TV** | la agenda de C1 gana el origen **`en_camino`** (el de mayor confianza: manda sobre «habitual» y «por OC»): «PLASTIFAR SA · en camino desde 13:05 · ~14:00 · OC 10102400, 10102401 · VASO 7 ×500 …». **Suena** (el mismo tono del llamado) cuando entra un viaje. Lista **«OC emitidas»**: las OC abiertas con «posible llegada en 2–5 días» para los proveedores con plazo y «sin plazo conocido» para el resto (tope 8) |
| **Mini app · inicio** | tarea «Preparar la llegada · PLASTIFAR · 3 OC · en camino desde 13:05» → `/app/viaje/<id>`: las OC y sus productos, el botón «Contar ahora (provisional)» (C3) y «Cancelar el viaje» en «Más acciones». Para Compras (C4): «Registrar la entrada en el ERP · REC-… · recibida hace 2 días» → la ficha de la REC, que muestra el id para copiarlo en Referencia |
| **Mini app · turno** | si hay un viaje del proveedor, la página lo dice («Avisó a las 13:05 con las OC …») y al crear la REC esas OC vienen marcadas |
| **Mini app · ficha de la REC** | paso nuevo al final: «Entrada en el ERP» (pendiente / ligada el dd/mm por referencia / avisada a Compras) |

---

## 6. Eventos nuevos (`avisos.json`, mismas reglas de despacho del corte 2)

| Evento | A quién | Botones | Plazos |
|---|---|---|---|
| `viaje.en_camino` | ALMACEN del almacén | Ver → `/app/viaje/<id>` | informativo |
| `viaje.vencido` | ALMACEN del almacén | Ver | informativo |
| `entrada.pendiente` | función `compras` (y rol COMPRAS) | Ver REC | recordar 24 h; escalar a `aprobador_ajustes` a las 72 h |
| `entrada.ligada` | quien recibió | — | informativo |

`rutas.json` gana la pantalla `viaje` y los eventos de arriba; `banco_render` lo comprueba como hoy.

---

## 7. Lectura del SIC desde el servicio (solo SELECT, mismas reglas)

| Consulta | Cuándo | Para |
|---|---|---|
| OC abiertas del proveedor y almacén (ya existe) | al abrir `/oc/<código>` | la lista «¿trae también estas?» |
| stock de los masters del viaje (`stock_costo`, ya existe) | al nacer el provisional y al crear la REC | la foto y la comprobación de C3 |
| recepciones nuevas: `TsupRecepcionMercancias` con `RecepcionID > cursor`, estado `Completa`, con `ReferenciaID`, `OrdenID`, `ProveedorID`, `SucursalID`, `Fecha`, `FacturaID` | cada 10 min (hilo de tareas) | C4: ligar la entrada a la REC |

**Cómo se liga (C4):** primero por `ReferenciaID` = id de la REC (cabe: 25 caracteres, el id tiene 21; hoy el campo lleva la factura repetida, que ya está en `FacturaID`); si no, por `OrdenID` + proveedor + fecha ≥ `recibida_en` cuando la coincidencia es única (`fuente = oc`); si hay dos candidatas, no se liga y queda para Compras. Las 20 recepciones de 2026 sin OC no se tocan.

---

## 8. Plan de pruebas

- `banco_viajes.py`: el código del QR (404 sin él), la página, el viaje con una y con varias OC, la fusión de dos escaneos en 30 min, la hora aproximada, el segundo escaneo del día, el límite por IP, el vencimiento al cerrar el día, el turno que cumple el viaje (y el que no es del proveedor), los avisos.
- `banco_citas.py`: el origen `en_camino` en la agenda y en «mañana», por encima de habitual y por OC.
- `banco_conteos.py`: el provisional (nace, se cuenta, se confirma con el stock igual, se descarta si cambió o si el viaje venció, nunca viaja al WMS, la REC lo hereda como conteo 1).
- `banco_entradas.py`: el cursor del SIC, ligar por referencia y por OC, la ambigüedad, la copia `rec.entrada_erp`, la reserva que termina al ligarse (contra `recs_abiertas_servicio`), la tarea a Compras a los N días hábiles y su escalamiento.
- Node: el armado de la impresión de la OC (pura) y la aplicación de `rec.entrada_erp` en `recoger.test.js`.
- `banco_render.js`: `rutas.json` con `viaje`; la TV con el sonido del viaje.
- Recorrido en el clon: imprimir una OC, escanearla con el celular (en la red local mientras no haya P2), ver la TV, contar el provisional, registrar el turno y ver la REC con las OC marcadas, registrar la entrada en el ERP de pruebas con la referencia y ver cómo se liga.

---

## 9. Fases, en orden

| Fase | Entrega | Se prueba con | Tiempo |
|---|---|---|---|
| **C2 · La OC con QR y «voy de camino»** — **construida el 28/10** (clon V40 @93; `resultados-pruebas.md`) | `sql/009`, `turnos.oc_enlace` y `viaje`; `POST /api/v1/oc/enlaces`; la página `/oc/<código>` con varias OC y hora aproximada; el viaje que vence; el turno que lo cumple; la TV con `en_camino`, el sonido y «OC emitidas»; `viaje.en_camino` / `viaje.vencido`; la tarea «Preparar la llegada» y `/app/viaje/<id>`; el módulo «Imprimir OC» del WMS con QR | `banco_viajes`, `banco_citas`, `banco_corte11`, Node, recorrido | 2 días |
| **C3 · El conteo provisional** — **construida el 28/10** (`sql/010`; `resultados-pruebas.md`) | `rec.conteo.provisional`; nace del viaje, se cuenta con las pantallas de siempre, se confirma o se descarta al crear la REC (stock del SIC releído), vence con el viaje; la REC nace con las OC del viaje marcadas; nada provisional viaja al WMS | `banco_conteos`, `banco_atencion`, recorrido | 1.5 días |
| **C4 · La entrada del ERP ligada** — **construida el 28/10** (`sql/011`; `resultados-pruebas.md`) | `sql/011`; el cursor y la lectura de recepciones; ligar por referencia o por OC; copia `rec.entrada_erp` (columna P y el cierre de logística en el WMS); la reserva termina al ligarse (ajuste 8); `entrada.pendiente` a Compras con la tarea en el inicio y el paso en la ficha; la llave para la auditoría de entradas | `banco_entradas`, Node (`recoger`), `cierre_semanal/banco_copia_wms` (R12 y la auditoría leen la llave), recorrido | 1.5 días |

Cada fase termina con un push al clon (regla 2: evidencia antes del primero), una nota en `resultados-pruebas.md` y el recorrido contigo.

---

## 10. Lo que se mide (resumen diario y gerencial)

| Métrica | Fuente | Para qué |
|---|---|---|
| % de OC emitidas al menos 1 día antes de la entrada | SIC (el Excel, mensual) | P1 |
| % de camiones que avisaron (viajes con turno / turnos con proveedor) | viajes y turnos | cuánto se usa el QR, por proveedor: con eso se le pide al que no avisa |
| anticipación mediana (aviso → turno) | viajes | cuánto tiempo le da al almacén |
| avisos sin camión (viajes vencidos) | viajes | fiabilidad por proveedor |
| % de conteos provisionales confirmados | conteos | si vale la pena contar antes |
| % de REC con entrada del ERP ligada en ≤ 2 días hábiles, y días de REC recibida → entrada | REC | lo que Compras olvidaba |

---

## 11. Riesgos y lo que necesito de ti

**Riesgos**
- **Sin P1, C2 no rinde:** el QR solo sirve si la OC sale antes. Propongo empezar C2 igual (el código está listo cuando Compras cambie) y medir P1 desde el primer mes.
- **Sin P2, C2 no se puede probar con un chofer real.** En esta PC se prueba en la red local y con el escenario; la primera prueba de verdad es con el nombre público.
- **Adopción:** habrá camiones que avisen y no lleguen y camiones que lleguen sin avisar. No rompe nada (no asegura turno); se mide por proveedor.
- **El stock se mueve entre el provisional y la llegada:** por eso la comprobación de C3 descarta el conteo si cambió; con una o dos horas de carretera será raro.
- **Referencia la teclea Compras:** si la olvidan, el servicio liga por OC cuando es único; si no, la REC queda «pendiente» y la tarea lo dice. Nunca se liga a ciegas.
- **El WMS no escribe en el ERP ni el servicio tampoco:** la entrada del ERP sigue siendo de Compras; si alguien esperaba que «se haga sola», no: lo que se hace solo es lo del WMS.

**Decididas el 28/10:** (3) la hora de llegada sale de la ubicación del celular al escanear, con la opción manual solo si el chofer no la da; (7) el conteo provisional nace solo cuando el chofer avisa; y la app de turnos ya no le dice al chofer la hora aproximada de atención (hecho el 28/10 en el corte 2).

**Decisiones que necesito**
1. P1: el plazo que se le pide a Compras (propongo 1 día antes del despacho) y quién lo mide.
2. P2: con quién de TI se habla y cuándo; mientras, ¿seguimos en la IP de esta PC con las pestañas y la IP fija pedida? (La ubicación del celular solo funciona con HTTPS: sin P2 la hora estimada se prueba con la opción manual.)
3. La ubicación de cada almacén (lat/lon) para `almacenes.json`, y si te parece bien guardar solo la distancia y la hora estimada del chofer, nunca sus coordenadas.
4. ¿El chofer puede marcar «no voy» (cancelar el viaje) o solo el encargado?
5. El viaje vence al cierre del almacén + 2 h, ¿o al final del día?
6. ¿«Voy de camino» avisa por Telegram a los ALMACEN además de sonar en la TV, o solo la TV?
7. C4: N = 2 días hábiles para la tarea a Compras; escalar a `aprobador_ajustes` a las 72 h. ¿Referencia obligatoria (la tarea no se cierra sin ella) o basta la liga por OC?
8. ¿Las OC «sin plazo conocido» salen en la TV o solo las que tienen plazo?

---

## 12. Lo que queda fuera de este corte

El envío automático de la OC por correo al proveedor (lo pediste para después); la cita acordada por el proveedor; la capacidad por franja negociada; renombrar la carpeta `turnos/`; cualquier escritura en el ERP.
