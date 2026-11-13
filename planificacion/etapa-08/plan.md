# Etapa 8 · Que lo que se detecta se cierre — plan

Escrito el 13/11/2026 a partir del pedido «Optimización del cierre» y del informe «Cómo vamos» del mismo día. Antes de escribirlo se volvió a mirar el código del cierre:
- `bot_auditoria.py`: el buzón de [Revisado], la marcha blanca y la transición;
- `destinatarios.ejemplo.json`;
- `entrega.py`: los retenidos y la semana cerrada;
- `direccion.py`: las decisiones;
- `dinero.py`: pérdida, a vigilar y faltantes;
- `reglas.py`: el ABC, la línea base y las 20 listas de «abiertos».

Las cifras son de la base real, leídas ese día.

## Estado

**P0 hecho el 13/11, antes de las 18:00:**
- La semana 45 sale de `entrega.retenidos` sin mandarse. Ya estaba archivada en `data/cierre/atrasados_2026-11-10/`, junto con la 42, la 43 y la 44.
- El usuario recibió la vista previa de los dos PDF de la 46 (de 2 y 7 hojas, como las semanas anteriores).
- La 46 sale sola en la vuelta de las 18:10: a esa hora `dinero.semana_cerrada()` ya devuelve la del 09/11. No hizo falta tocar código.

**Visto bueno del usuario el 13/11/2026**, con decisiones y ajustes (sección 15). El orden:
1. Terminar la revisión de secretos del 10/11 y llevársela antes de subir.
2. El primer push, ya, no al cerrar P1.
3. P1 como está, más los ajustes 2, 3 y 4.

**El 13/11, antes de las 18:10:** dos correcciones del semanal de la 46, pedidas al verlo.
- Compras en el WMS: solo las líneas cuyo plazo de 3 días hábiles ya venció.
- Muestra chica: con menos de 10 líneas o 10 productos contados en total, y con menos de 5 contados por almacén, no se da porcentaje.
- Están en `dinero.compras_wms(corte=…)` y `direccion.py`, con el banco `banco_muestras`.

**Las reglas de siempre:**
- El cierre nunca escribe en el SIC ni en el WMS; solo en `AuditoriaCierre`.
- Primero el plan.
- Cada fase: bancos en verde, commit, etiqueta y push (ver la decisión D9).
- La recepción del servicio (R16–R26) sigue en pausa: esta etapa trabaja con las 16 reglas del ERP y el WMS.

---

## 0. Lo que ya existe y cómo encaja

| Pieza | Hoy | En esta etapa |
|---|---|---|
| El bot «Cierre Diario DPE» y su flujo de n8n | Manda el paquete del pulso cada 30 min y lo pagina con botones. El flujo no está en el repositorio | Lleva las listas por dueño y las acciones. **Hace falta el flujo exportado** (pendiente desde el 11/11) |
| `bot_auditoria.py` | Construido y probado, apagado (`auditoria.bot_activo = 0`). Marcha blanca, mensajes que se editan al cerrar, recordatorio diario | Se le suman las listas por dueño, las acciones y las aprobaciones |
| El buzón | n8n guarda los toques de [Revisado]; la PC los recoge en cada vuelta y n8n vacía lo entregado | El mismo mecanismo, con más tipos: acción, texto contestado, aprobación y decisión |
| `destinatarios.json` | Personas con `rol` (admin_auditor, gerencial, compras) y `almacenes` | Se agregan `areas` por persona |
| `aud.regla.area_responsable` | Un área por regla | Sigue igual; el reparto fino por tipo va en una tabla nueva (punto 1) |
| Escalamiento | `escalamiento.horas = 24,48,72`; `nivel` por hallazgo | Se usa para «el más viejo» de cada lista y para la meta de 72 h |
| `direccion.py` | Arma las 4 decisiones de cada semana, pero no las guarda | Se guardan en `aud.decision` (punto 3) |
| `mod.der_abc` | ABC por familia, por la venta de 12 meses: 93 códigos A, 117 B y 1,458 C | Es la base del plan de conteo (punto 7) |

---

## 1. Un dueño por área

### El reparto, contra el catálogo real

Tu propuesta casi coincide con `aud.regla`. Hay **cinco diferencias** y **una regla que no estaba en tu lista**:

| Regla | En tu propuesta | En `aud.regla` | Lo que propongo |
|---|---|---|---|
| **R01** Documentos del ERP abiertos | — (no estaba) | Inventario | **Inventario**. No tiene casos nuevos, pero sí 37 heredados por **RD$ 13.38 M**: es la regla heredada con más dinero |
| R02 Traslado entre almacenes | Traslados | Almacén | Traslados |
| R03 Traslado entre empresas | Traslados | Inventario | Traslados |
| R11 Provisional o préstamo | Traslados | Inventario | **Por tipo:** el préstamo sin saldar a Traslados; la entrada provisional sin reversar a **Compras**, porque es una compra provisional |
| **R13** Saldo guardado descuadrado | Inventario | **Sistemas** | **Por tipo:** «existencia descuadrada» a **Sistemas**, porque es el campo de existencia del ERP contra su kardex y nadie del almacén lo arregla; «descuadre de un envío» a Despacho |
| **R15** Registro retrodatado | Sistemas | Inventario | **Inventario.** El documento con fecha de atrás lo graba una persona, no el sistema |
| R06 Despacho sin factura | Facturación, y la parte de despacho a Despacho | Facturación | Sus tipos reales son «sin factura», «sobreventa» y «factura anulada»: los tres a **Facturación**. «Pedido cargado dos veces» todavía no nace como tipo propio; cuando nazca, a Despacho |

**R04, por tipo** (punto 5): «sin registro WMS», «sin confirmar en WMS», «recibido en cero» y «brecha» a **Logística** del almacén; «pendiente de Compras», «registrada antes de llegar», «cancelada con entrada ERP» y «en WMS sin ERP» a **Compras**; lo que espera política, a **decisión de gerencia**.

Así quedan siete áreas:
- **Inventario**: R01, R08, R09, R10, R12, R14 y R15;
- **Logística** y **Compras**: R04 por tipo, y la entrada provisional de R11;
- **Despacho**: R05 y el descuadre de un envío de R13;
- **Facturación**: R06 y R07;
- **Traslados**: R02, R03 y el préstamo de R11;
- **Sistemas**: R00 y la existencia descuadrada de R13.

### Dónde vive

- **Tabla nueva `ctl.area_tipo`** `(regla_id, tipo, area)`, con versión como `ctl.parametro`: el reparto por tipo. Si un tipo no está en la tabla, se usa `aud.regla.area_responsable`.
- **`destinatarios.json`**: cada persona lleva `areas` (lista) y `almacenes` (como hoy). El 101 y el 102 son un edificio: quien tiene el 101 tiene el 102.
- **Un caso sin dueño va al Admin**, con «sin dueño: Inventario 203».
- **El Admin recibe cada lunes las áreas sin dueño**, y también lo dice el semanal.

---

## 2. El bot del cierre, encendido, con acciones por caso

### Qué recibe cada uno

| Mensaje | Cuándo | Suena | Qué trae |
|---|---|---|---|
| **Su lista** | Cada día hábil a las `dueno.lista_hora` (08:00). Una por dueño y área | Sí | «Inventario 101: 12 casos, 4 críticos, el más viejo de hace 9 días» y [Ver mi lista]. La lista se pagina en n8n desde el paquete, igual que el pulso, sin esperar a la PC |
| **Lo crítico en el momento** | Al nacer un crítico de `aviso.inmediato_rd` (RD$ 100,000) o más | Sí | El caso con sus tres acciones |
| **La respuesta a su acción** | Cuando la PC la verifica | No | «Cerrado con el ajuste 10103003» o «No cuadra: el ajuste es de 12 y la diferencia de 20». Edita el mensaje del caso |
| **Por aprobar** (al Admin) | Cuando alguien justifica un crítico de `accion.aprobar_rd` o más | Sí | Motivo, nota, quién, monto, con [Aprobar] [Rechazar] |
| **Su decisión** (a gerencia) | Al nacer y cada `decision.recordar_dias` mientras espera | Sí | La pregunta con sus opciones (punto 3) |

- **El tope:** a lo más `aviso.tope_dia` (4) mensajes que suenan por persona por día. Lo que pase del tope va en la lista de mañana y no se pierde.
- **Con RD$ 100,000:** de lo nacido entre el 19/10 y el 13/11 habría salido 1.2 por día en total, casi todo R04 del 101. Con RD$ 25,000 habrían sido 3.7 por día.
- **Marcha blanca** (`auditoria.marcha_blanca_hasta`, la primera semana): todo va al Admin, en **un solo mensaje por mañana** con una línea y un botón por dueño («para Inventario 101 · 12 casos»), en vez de diez listas. Lo inmediato y las aprobaciones llegan marcados «para …».

### Las acciones, en la ficha de cada caso

En la lista se toca el caso, que abre su ficha (lista corta y ventana al tocar). La ficha trae tres botones.

| Acción | Qué pide | Qué hace la PC | Cómo se cierra |
|---|---|---|---|
| **[Ajustado en el SIC]** | El número del documento (respuesta en el chat) | Lee del SIC ese documento: clases de ajuste 17/18 o toma física; producto, cantidad y almacén (edificio, con 101+102 juntos). Si es posterior al conteo y la cantidad explica la diferencia con la tolerancia de R12, cuadra | **Resuelto con evidencia**, con el documento. Si no cuadra, se rechaza y dice por qué; el caso sigue abierto |
| **[Recontar]** | Nada | El caso queda «en recuento» con plazo `accion.recuento_dias` (2 días hábiles). En cada vuelta busca en el WMS un recuento del mismo producto y almacén, posterior a la acción, dentro de la tolerancia | **Resuelto con evidencia**, con el conteo. Si vence sin recuento, vuelve a la lista y lo dice |
| **[Justificar]** | Un motivo (botones) y una nota (respuesta) | Si es crítico y vale `accion.aprobar_rd` (RD$ 10,000) o más, va al Admin. Si no, se cierra | **Justificada**, con motivo, nota y quién. Si el Admin rechaza, vuelve abierto con el porqué |

- **Los motivos de [Justificar]:**
  - error de digitación ya corregido;
  - mercancía en otro código (cruce);
  - diferencia de unidad o empaque;
  - documento en trámite (con número);
  - avería o merma registrada;
  - otro (la nota es obligatoria).
- **Cada acción queda en `aud.accion`:** caso, acción, quién, cuándo, lo que escribió, el resultado de la verificación y el documento o conteo que la cerró. Nada se borra. Los mensajes se editan al cerrar (decisión 3 de la etapa 6).
- **El bot nunca cambia el SIC ni el WMS:** lee para verificar y escribe en su base.
- **Lectura del SIC para [Ajustado en el SIC]:** una consulta de un documento, solo lectura y con las restricciones de siempre (sin `--` ni CTE, fechas `YYYYMMDD`, `COLLATE DATABASE_DEFAULT`). Así no hay que esperar la carga de la media hora.

### Cuánto tarda la respuesta

n8n contesta en el acto («Recibido, lo compruebo»). La verificación la hace la PC cuando recoge el buzón:
- en la vuelta de cada 30 minutos, la respuesta tarda hasta 30 minutos;
- con una **vuelta del buzón cada 5 minutos**, tarda hasta 5. Esa vuelta no carga nada: solo verifica las acciones, edita los mensajes y lee el SIC por documento.

Recomiendo la de 5 minutos (decisión D3).

### Los estados, sin romper lo que cuenta

El código tiene **20 lugares** con la lista fija de estados abiertos (`'Abierta', 'Reabierta', 'En investigacion'`). Para no tocarlos:
- **«En recuento» y «Por aprobar»** son el estado `En investigacion` más la acción pendiente en `aud.accion`. Siguen contando como abiertos en todo, sin cambiar esos 20 lugares.
- **«Resuelto con evidencia»** y **«Desapareció sin causa»** (punto 4) se guardan como `causa_tipo` y `causa_documento` en `aud.hallazgo`, sobre los estados que ya existen (`Justificada` y `Desaparecida`). Los reportes muestran los dos nombres nuevos.

Que vuelva a aparecer algo cerrado ya está resuelto hoy: nace «Reabierta».

---

## 3. Que la semana llegue a gerencia

### El semanal

Sale desde la 46 (P0). De la 47 en adelante sale solo cada viernes a las 18:10. Lleva el tablero de metas (punto 8).

### Las decisiones de gerencia: `aud.decision`

**Qué guarda cada decisión:**
- qué se decide, la pregunta y sus opciones;
- el área y el almacén que la ejecutan, y el monto;
- desde cuándo espera, qué se decidió, quién y cuándo;
- la tarea que salió de ella.

**De dónde salen:**
- Las arma `direccion.py` cada semana, como hoy, pero ahora se guardan con una huella estable. Así la misma decisión no nace dos veces. Las huellas:
  - faltante: almacén + conteo;
  - espera de política: el nombre del grupo;
  - ajuste sin justificar: el documento.
- También nacen a mano, como la depuración del heredado (punto 6).

**Las opciones, por tipo:**

| Tipo | Opciones en el bot | Si se elige… |
|---|---|---|
| Faltante grande | [Investigar] [Ajustar] | Investigar: tarea a Inventario del almacén (recuento con testigo, entradas y traslados), plazo 5 días hábiles. Ajustar: tarea a Inventario para hacer el ajuste en el SIC, que se cierra con [Ajustado en el SIC] |
| Espera de política (las compras del 202) | [Todo por el WMS] [Otro control] | Todo por el WMS: las 16 pasan a Logística 202 como casos normales. Otro control: se pide cuál (nota) y el grupo queda aceptado, fuera de la cuenta, con la decisión citada |
| Ajuste sin justificar grande | [Pedir justificación] [Es pérdida] | Pedir: tarea al dueño del almacén. Pérdida: queda como pérdida reconocida, con la decisión citada |

- **Hasta que se toma, aparece en el semanal y en el bot**, con un recordatorio cada `decision.recordar_dias` (2 días hábiles).
- **La meta se mide:** decisiones tomadas en `decision.plazo_dias` (5 días hábiles) o menos.

### Una sola «pérdida abierta»

Hoy hay dos cifras porque salen de **dos motores distintos**:
- **El diario (RD$ 802k)** suma los casos del cierre que son pérdida (R12 y R10 de salida), sin lo heredado.
- **El semanal (RD$ 1.11 M)** suma los faltantes de conteo de `dinero.faltantes()`. Mide cada asunto una vez, desde el primer conteo y sin importar cuándo se encendió la regla, pero no suma los ajustes sin justificar.

**Propuesta:**
- **La pérdida abierta es una sola:** faltantes de conteo sin resolver (`dinero.faltantes`, uno por asunto) más los ajustes de salida sin justificar sin resolver, de cualquier fecha.
- **Cada página lo dice:** «total, de cualquier fecha». Debajo, «de eso, nació esta semana: RD$ …».
- **El diario y el semanal usan la misma función.** Nada muestra otra cifra.
- **La primera tarea de P1 es conciliar las dos cifras de hoy, renglón por renglón:** qué casos están en una y no en la otra, y por qué. Va con un banco que las mantenga iguales.

---

## 4. Saber por qué se cerró cada caso

### La búsqueda de la causa, por regla

Cuando un caso deja de verse, antes de marcarlo se busca qué lo explica. Las búsquedas leen las tablas `mod` ya cargadas: kardex, conteos del WMS, compras, envíos y foto.

| Regla | Lo que se busca | Si aparece |
|---|---|---|
| R12 | Un ajuste del kardex del mismo producto y edificio, posterior al conteo, que explique la diferencia; o un recuento que cuadra; o, si era «conteo abierto», el conteo cerrado | Resuelto con el ajuste o el conteo |
| R04 | La recepción registrada en el WMS, la entrada del ERP o la confirmación de Logística | Resuelto con la recepción o la entrada |
| R05 | El reverso del envío o su factura | Resuelto con el documento |
| R13 | La existencia guardada que vuelve a cuadrar con su kardex, y el documento que la movió si lo hay | Resuelto: saldo corregido |
| R06 | La factura del despacho o su anulación | Resuelto con la factura |
| R02, R03 | La entrada del traslado | Resuelto con la entrada |
| R08 | El movimiento que repuso el saldo | Resuelto con el documento |
| R10, R11 | La aprobación, el reverso del provisional o el pago del préstamo | Resuelto con el documento |

**Lo que no se explica queda como «Desapareció sin causa».** Va aparte, en la lista del Admin y en el semanal, porque es sospechoso: el dato cambió y nada lo explica.

### El diagnóstico de lo que ya desapareció: lo primero de P2

Hoy hay **461 casos nuevos «desaparecidos»** (los 457 del informe más los de esta tarde):

| Regla | Desaparecidos |
|---|---|
| R05 envío abierto o sin reverso | 186 |
| R13 existencia descuadrada | 110 |
| R12 conteo sin reflejo o abierto | 78 |
| R04 compra contra el WMS | 69 |
| R06 despacho sin factura | 13 |
| R08 saldo negativo | 4 |
| R03 traslado entre empresas | 1 |

Se corre la búsqueda hacia atrás y se entrega cuántos se explican, por regla y por causa, y cuántos no, con una muestra de los que no. Es el primer entregable de P2. Lo demás del punto 4 se construye después de verlo.

**Una expectativa, sin medir todavía:** los 186 de R05 son casi todos envíos que se reversaron, así que deberían explicarse solos. Lo que más va a costar explicar es R13.

---

## 5. R12 y R04, de frente

- **R12: «conteos cerrados sin su ajuste en el ERP».**
  - Lista diaria por almacén para Inventario: número del conteo, producto, cantidad a ajustar y monto, de mayor a menor. Primero el 203, que tiene 56 de los 115.
  - Es la misma lista del dueño, con un encabezado propio. Cada caso se cierra con [Ajustado en el SIC].
- **R04, en grupos con su dueño:**

| Grupo | Tipos | Abiertos hoy | Dueño |
|---|---|---|---|
| Compras sin recibir en el WMS | sin registro WMS (sin lo de política) | 31 casos, RD$ 5.77 M | Logística del almacén |
| Sin confirmar por Logística | sin confirmar en WMS, recibido en cero, brecha | 23 casos, RD$ 3k | Logística del almacén |
| Las compras del 202 por política | sin registro WMS del grupo en espera | 16 casos, RD$ 3.31 M | Decisión de gerencia (punto 3) |
| Esperan la entrada de Compras | pendiente de Compras, en WMS sin ERP, registrada antes de llegar, cancelada con entrada ERP | 17 casos, RD$ 1.49 M | Compras |

En la tabla los casos van agrupados como en el pulso. En renglones: 128 «sin registro WMS» y 94 «sin confirmar».

---

## 6. Depurar el heredado (una sola vez)

**La segmentación preliminar** (hoy, sobre los 2,149 abiertos):

| Grupo | Casos | Monto | Qué se hace |
|---|---|---|---|
| **De RD$ 10,000 o más** | **118** | **RD$ 28.18 M** (98 % del dinero) | Revisión uno por uno: pasan a la lista de su dueño como casos normales, con su plazo |
| Menos de RD$ 10,000 | 2,031 | RD$ 0.61 M | Cierre en bloque con aprobación de gerencia |

**Por regla:**

| Regla | Heredados | Monto | De RD$ 10,000 o más |
|---|---|---|---|
| R04 | 854 | RD$ 1.19 M | 13 (RD$ 1.17 M) |
| R06 | 673 | RD$ 4k | 0 |
| R12 | 182 | RD$ 3.29 M | 22 (RD$ 3.10 M) |
| R11 | 130 | RD$ 10.23 M | 58 (RD$ 10.07 M) |
| R10 | 104 | RD$ 432k | 9 (RD$ 313k) |
| R03 | 55 | RD$ 151k | 1 |
| R13 | 44 | RD$ 76k | 1 |
| R02 | 41 | — | 0 |
| **R01** | 37 | **RD$ 13.38 M** | **13 (RD$ 13.32 M)** |
| Otras (R08, R07, R05, R09, R15) | 29 | RD$ 33k | 1 |

**Por almacén:** 101: 1,080; 203: 779; 202: 252; 102: 36.

**El cierre en bloque:**
- Se registra como una decisión del punto 3: «depuración de heredados aprobada el …», con quién la aprobó.
- No se borra nada: los casos pasan a `Justificada` con ese motivo y siguen en el historial.
- Si uno vuelve a aparecer, nace como caso nuevo.

**Antes de pedir la aprobación,** P3 entrega el informe completo: por regla, almacén, monto y edad, con la lista de los 118.

---

## 7. Medir con plan (P4)

- **El plan de conteo ABC**, con el ABC que el cierre ya calcula cada día:
  - **A** (93 códigos): cada semana;
  - **B** (117): cada 4 semanas;
  - solo los que tienen existencia en el almacén.
  - **La lista va al dueño de Inventario de cada almacén el lunes:** lo que toca contar esa semana, y lo que se debía y no se contó.
- **R27 · Cobertura de conteo:** un producto A con existencia que no se cuenta en `cobertura.semanas` (4) es un caso para Inventario. Es la primera auditoría nueva y la única de esta etapa.
- **La exactitud** se informa solo si en la semana se contó la cobertura mínima. Propongo, por almacén, **la mitad de su lista A de la semana**. Si no se llega, se dice «no se contó lo suficiente» en vez de un porcentaje. Hoy la S45 dio 40 % con 5 productos: con esta regla no habría salido.

---

## 8. El tablero de metas

Sale cada semana en el semanal y al Admin. Se calcula solo, con definiciones fijas:

| Meta | Cómo se mide | Línea base (aprox.) | En 4 semanas |
|---|---|---|---|
| Casos cerrados con evidencia en su plazo | De los casos nuevos cuyo plazo venció en la semana: cuántos se cerraron antes del plazo, con evidencia (documento, conteo o justificación aprobada) | 0.6 % (6 de 928) | más del 70 % |
| Abiertos de más de 72 h | Casos nuevos abiertos el viernes a las 18:00, sin lo de política, con más de 72 h hábiles | 217 | menos de 50 |
| Cerrados con causa conocida | De los casos que dejaron de estar abiertos en la semana: cuántos con causa (resueltos con evidencia o justificados) | 1 % (6 de 467) | más del 90 % |
| Productos A contados en 4 semanas | Productos A con existencia, por almacén, contados al menos una vez en las últimas 4 semanas | sin medir (se mide en P1) | 100 % |
| Decisiones en 5 días hábiles o menos | De las decisiones que se tomaron o vencieron en la semana | sin medir | 100 % |

La línea base exacta se calcula en P1 sobre las 7 semanas reales y queda como la primera fila del tablero.

---

## 9. Parámetros (valores iniciales)

| Parámetro | Valor | Para qué |
|---|---|---|
| `dueno.lista_hora` | 08:00 | La lista de cada dueño, días hábiles |
| `aviso.inmediato_rd` | 100,000 | Un crítico de este monto o más avisa en el momento (unos 1.2 por día en total) |
| `aviso.tope_dia` | 4 | Mensajes que suenan por persona por día; lo demás, a la lista de mañana |
| `accion.recuento_dias` | 2 | Días hábiles para que aparezca el recuento |
| `accion.aprobar_rd` | 10,000 | Un crítico de este monto o más necesita al Admin para justificarse |
| `accion.ajuste_dias` | 30 | El ajuste que se cita tiene que ser posterior al conteo y de a lo más 30 días hábiles después |
| Tolerancia del ajuste y del recuento | La de R12 | `residuo.unidades` (1), `residuo.rd` (500) y `r12.referencia_margen_pct` (2) |
| `buzon.cada_min` | 5 | La vuelta del buzón (D3) |
| `decision.plazo_dias` | 5 | Días hábiles para decidir |
| `decision.recordar_dias` | 2 | Recordatorio a gerencia |
| `heredado.revision_rd` | 10,000 | Corte de la depuración |
| `conteo.a_semanas` / `conteo.b_semanas` | 1 / 4 | Frecuencia del plan ABC |
| `cobertura.semanas` | 4 | R27 |
| `exactitud.cobertura_min_pct` | 50 | Porción de la lista A de la semana que hace falta contar para informar la exactitud |
| `auditoria.marcha_blanca_hasta` | 5 días hábiles después de encender | La marcha blanca |

---

## 10. La semana simulada esperada

Es una estimación hecha con lo que nació de verdad entre el 19/10 y el 13/11 (13 días hábiles). La semana simulada de verdad sale en las pruebas.

| Persona | Nacen por día (renglones) | Mensajes por día | Suenan por día |
|---|---|---|---|
| Logística 101 | unos 7 | 1 lista + 1 inmediato | 2 |
| Logística o Compras 203 | unos 7.6 | 1 lista + 0.15 inmediatos | 1 |
| Inventario 101 | 6.5 | 1 lista | 1 |
| Inventario 203 | 5.7 | 1 lista | 1 |
| Inventario 202 | 4.5 | 1 lista + 0.1 inmediatos | 1 |
| Despacho 203 y 101 | 6.2 y 2.5 | 1 lista cada uno | 1 |
| Facturación, Traslados, Sistemas | menos de 1 | 1 lista los días que tienen casos | 0 a 1 |
| Admin | — | 1 resumen + 0.5 por aprobar + el cierre de control | 1 a 2 |
| Gerencia | — | 0 a 1 decisión (4 la primera semana) + el diario y el semanal de siempre | 0 a 1 |

Las respuestas a cada acción editan el mensaje del caso o llegan calladas: no se cuentan en «suenan».

En marcha blanca, el Admin recibe 1 mensaje por mañana con todas las listas, unos 1.2 inmediatos por día y las aprobaciones: 2 a 3 que suenan.

---

## 11. Pruebas

- **Un banco por punto:**
  - `banco_duenos`: el reparto, sin dueño al Admin y el 101 con el 102;
  - `banco_acciones`: ajuste que cuadra y que no, recuento a tiempo y vencido, justificación con y sin aprobación, rechazo;
  - `banco_decisiones`: nace, no se duplica, opciones, tarea y plazo;
  - `banco_perdida`: una sola cifra en el diario y el semanal;
  - `banco_causas`;
  - `banco_depuracion`;
  - `banco_cobertura`.
- **La semana simulada:** dueños, acciones, rechazos, aprobaciones, recuentos vencidos y decisiones de gerencia. Dice cuántos mensajes recibe cada persona y cuántos suenan, como la de la etapa 6.
- **La línea base del tablero** sobre las 7 semanas reales.
- **La regresión del cierre en verde** en cada fase, más los bancos nuevos.
- **Las pruebas de la lectura del SIC por documento:** solo lectura, con el seguro que niega cualquier escritura, como el lector de recepción.

---

## 12. Riesgos

| Riesgo | Qué se hace |
|---|---|
| El flujo de n8n no está en el repositorio | Hay que exportarlo antes de P1 (D1). Sin él, los nodos se pegan a mano, como en la etapa 6 |
| La PC apagada o dormida: las acciones esperan en el buzón | n8n contesta «Recibido» siempre. La PC verifica al despertar. El tablero dice cuántas acciones esperaron más de 1 hora |
| Una justificación sin evidencia cierra casos caros | La aprobación del Admin desde RD$ 10,000. El tablero separa «justificado» de «con evidencia» |
| [Ajustado en el SIC] con el documento equivocado | Se verifica producto, cantidad, edificio y fecha; si no cuadra, se rechaza y dice por qué |
| Un dueño mal asignado, o nadie | Sin dueño va al Admin; la lista de áreas sin dueño sale cada lunes |
| Los estados nuevos rompen lo que cuenta | No hay estados nuevos en la base (sección 2): acción pendiente y causa en columnas aparte |
| El cierre en bloque esconde algo real | Solo lo de menos de RD$ 10,000, con aprobación registrada. Si vuelve, nace nuevo |
| Demasiados mensajes | Lista única por la mañana, inmediatos solo desde RD$ 100,000 y tope diario. Se mide en la semana simulada |
| La causa mal atribuida: un ajuste que «explica» por casualidad | Mismo producto, edificio, signo y cantidad dentro de la tolerancia, y posterior al hecho. El diagnóstico de P2 se revisa con una muestra antes de usarlo |
| La recepción en pausa | R16 a R26 quedan fuera. Cuando vuelvan, sus áreas y acciones se suman al mismo esquema |

---

## 13. Las decisiones que necesito de ti

| # | Decisión | Mi recomendación |
|---|---|---|
| D1 | Exportar el flujo «Cierre Diario DPE» de n8n (lo bajas tú) | Antes de empezar P1 |
| D2 | El reparto de áreas de la sección 1: R01, R11, R13, R15 y R06 | Como lo propongo |
| D3 | La vuelta del buzón cada 5 minutos (una tarea programada más) | Sí |
| D4 | La definición única de pérdida abierta (sección 3) | Total de cualquier fecha, con «nació esta semana» debajo |
| D5 | Los valores de la sección 9, sobre todo `aviso.inmediato_rd` (100,000) y `accion.aprobar_rd` (10,000) | Como están |
| D6 | Los motivos de [Justificar] | Los seis de la sección 2 |
| D7 | Quién aprueba el cierre en bloque del heredado | Victor, como dueño del cierre |
| D8 | Los nombres y chats de los dueños por área y almacén, para `destinatarios.json` (no se versiona) | Tú me los pasas en el archivo, no por chat |
| D9 | El push por fase: el repositorio todavía no tiene remoto, y el primer push espera tu revisión y el correo `…@users.noreply.github.com` | Hacer el primer push al cerrar P1, con tu revisión |
| D10 | La cobertura mínima para informar la exactitud | La mitad de la lista A de la semana, por almacén |

---

## 14. El orden

| Fase | Qué | Etiqueta |
|---|---|---|
| **P0** | El semanal de la 46 (hecho el 13/11) | — |
| **P1** | Conciliar la pérdida y dejar una sola. `ctl.area_tipo` y los dueños. `aud.accion` y `aud.decision`. La vuelta del buzón. El bot con listas, acciones y aprobaciones en marcha blanca. El tablero de metas con su línea base | `etapa8-P1` |
| **P2** | El diagnóstico de los 461 (se entrega antes de seguir). La búsqueda de causas en cada vuelta. Las listas de R12 y los grupos de R04 | `etapa8-P2` |
| **P3** | El informe de segmentación del heredado, la revisión de los 118 y, con la aprobación, el cierre en bloque | `etapa8-P3` |
| **P4** | El plan de conteo ABC, la R27 de cobertura y la exactitud con cobertura mínima | `etapa8-P4` |

Cada fase cierra con sus bancos y la regresión en verde, el commit y la etiqueta. El push sigue lo que decidas en D9.

---

## 15. El visto bueno (13/11/2026): decisiones y ajustes

**Las decisiones:**

| # | Lo decidido |
|---|---|
| D1 | El usuario exporta el flujo «Cierre Diario DPE» antes de P1 y avisa |
| D2 | El reparto como se propuso, salvo que **R01 y el préstamo sin saldar de R11 van a un área nueva, Contabilidad**. La entrada provisional de R11 sigue en Compras. Quedan ocho áreas |
| D3, D4, D5, D6, D10 | Como se recomendaron: vuelta del buzón cada 5 minutos; pérdida total de cualquier fecha con «nació esta semana»; los parámetros de la sección 9; los seis motivos; la mitad de la lista A |
| D7 | **El cierre en bloque de los heredados chicos lleva doble firma**, Victor y gerencia general, en `aud.decision`: no se ejecuta hasta tener las dos |
| D8 | El usuario pasa los dueños en `destinatarios.json` |
| D9 | **El primer push se hace ya**, después de terminar la revisión de secretos del 10/11 y llevársela antes de subir. Después, push por fase |

**Los ajustes:**
1. **Los 118 heredados de RD$ 10,000 o más no van sueltos a las listas.**
   - En P3 salen primero en un informe propio para gerencia, por regla, con los 13 de R01 y los 58 de R11 primero.
   - Para cada uno: qué documento es, desde cuándo y quién debería resolverlo.
   - Después pasan a su dueño con plazo.
2. **Quien justifica un caso no aprueba su propia justificación.** Si el Admin justifica algo de su área, lo aprueba otra persona de `accion.aprobadores` (parámetro con la lista).
3. **Ningún indicador sin su muestra ni sin descontar lo que sigue en plazo.** Va en P1, para el tablero, el semanal y el diario:
   - cada porcentaje lleva su N;
   - lo que todavía está en plazo no cuenta como incumplido;
   - con muestra chica se dice «muestra chica».
   - El 13/11 ya quedó hecho para las compras en el WMS y la exactitud del semanal.
4. **Antes de encender el bot en marcha blanca:** el cruce de las compras del 101 «sin recepción en el WMS» contra las RECs del servicio y del clon, por OC y factura. Lo que se recibió de verdad en la prueba de recepción no puede salir como inmediato a Logística.
5. **Backlog, después de P4:** un tipo nuevo de R10 para el ajuste positivo que sube existencia para despachar (como el 20300736 del 203, «ENTRADA PARA DESPACHO DE CLIENTE»).
