# M2 · Bloque 4, las pantallas — plan corto

**Fecha:** 07/12/2026. **Sin programar:** programo cuando tenga visto bueno.

**Contesta:** el encargo del 01/12 (sección 4, «Pantallas», y sección 9, «Cómo sé que terminaste M2»), el bloque 4 de
`m2-plan.md` y el rediseño del 03/12 (R3: «la bandeja … es donde después caen los botones de M2»).

## Resumen

- **Lo que falta para terminar M2 es casi todo pantalla.** El buzón (bloque 2) y la escalera (bloque 3) ya corren, pero
  nadie puede actuar sobre un caso sin consola.
- **Primero hay que hacer sitio.** La página principal pesa 599 KB y el tope es 600 KB. Antes de dibujar un botón, el
  Centro de mando pasa a cargarse al abrirlo, como el Monitor.
- **Propongo que el cierre publique, por caso, quién puede hacer qué.** Así las reglas viven en un solo sitio (`m2.py`)
  y la pantalla solo enseña los botones de quien entró. El cierre las sigue comprobando al recibir la acción.
- **Seis subidas, una por día,** cada una con su prueba de 5 minutos. Al final, el caso de punta a punta del encargo.
- **Antes de dibujar, una maqueta** de la ventana del caso y de las bandejas, con datos reales.
- Hay 7 preguntas al final.

## 1. Lo que ya está

| Pieza | Dónde | Cómo está |
|---|---|---|
| El cargador | `Main.js` (`MODULOS`, `cargarModulo`) y `Global_JS.html` (`cargarModuloDeVista`) | Funciona desde la 139, solo con el Monitor. Pide sesión y sirve una lista fija |
| El Centro de mando en la página principal | `View_Mando.html` con su estilo, `View_Mando_Guia_CSS.html`, `JS_Mando_Guia.html` y `JS_Mando.html` | **157 KB.** Fuera de la página principal, esta baja de 599 KB a unos 442 KB |
| Las cuatro portadas (niveles 3 a 6) | `GuiaMando`, en `JS_Mando_Guia.html` | La bandeja en tabla y **la ventana del caso** (`ventanaCaso`): ahí van los botones |
| Admin · Repartir | `JS_Mando.html` (el dibujo de antes) | «Quién responde» completo. Dice que «mover un caso de dueño, asignar en bloque y repartir la tanda del rezago» llegan con M2 |
| La puerta del buzón | `mandoAccion`, en `Controller_Mando.js` | Probada (147 y 148). **Ninguna pantalla la llama todavía** |
| Lo que llega de cada caso a la página | `MANDO_GUIA_CAMPOS` | No lleva el dueño ni nada de M2: ni el paso, ni quién lo tiene, ni hasta cuándo |
| Recuento y ajuste del conteo | `Controller_Inventario.js`: `cerrarConRecuento`, `cerrarConAjuste`, `guardarReferenciaSIC` | Solo piden sesión: cualquiera que entró puede llamarlas, de cualquier almacén |

- **El nivel 2 (Asistente) no tiene portada.** M2 no se la da.
- **Al entrar, los niveles 3 a 6 caen directo en el Centro de mando,** y el WMS lo pinta sin esperar. Con el cargador hay
  que esperar a que llegue el módulo: son tres sitios en `Index.html` y `Global_JS.html`, más la prueba en local.

**Con los datos de hoy** (capa de prueba, vuelta de las 12:13 p. m.):

| Bandeja | Quién | Casos |
|---|---|---|
| Sus casos, con su dueño y en plazo | 9 dueños de nivel 3 (uno es la cuenta de prueba de Facturación del 101) | 35 |
| Sus casos de Saldos y Sistemas | Usuario 2 | 23 |
| «Te subieron por vencidos» | Usuario 2 (nivel 4) | 16 |
| «Subieron por vencidos» | Nivel 5: 2034 (203) y A11 (202) | 3 y 1 |
| Esperan una política | Nadie: el Admin registra la decisión | 17 |
| Sin dueño en «Quién responde» | — | 1 |
| Rezago (sin fecha de arranque, no suben) | Sus dueños | 260 |

- Vencen hoy 9 y mañana 6.
- Todavía nadie ha hecho una acción de verdad: no hay casos en visto bueno, firma ni registro en el SIC.

## 2. Las piezas, en orden

### 4.1 · El Centro de mando se carga al abrirlo

- **Qué:** sus cuatro archivos salen de la página principal y entran a la lista fija del cargador, como el Monitor.
  - La página principal baja de 599 KB a unos 442 KB. El tope de 600 KB se queda.
  - Los tres sitios que pintan el Centro de mando sin esperar pasan a esperar al cargador.
  - Las pruebas que dicen que el único módulo es el Monitor pasan a decir «Monitor y Centro de mando».
- **Se ve:** nada nuevo. Al abrir el Centro de mando la primera vez tarda un poco más.
- **Por qué primero:** sin esto no cabe ni un botón.
- **El riesgo:** un nivel 3 a 6 que entra cae directo ahí. Si el módulo no carga, ve «No se pudo cargar esta pantalla» con
  «Intentar de nuevo», como el Monitor. El recorrido lo prueba con las cuatro portadas.
- **Prueba de 5 minutos:** abrir el Centro de mando en las cuatro portadas y en Repartir; ver que todo está como ayer.

### 4.2 · El cierre publica quién puede qué

- **Qué:** por cada caso, el cierre publica las acciones que se pueden hacer ahora y quién puede hacer cada una, por
  número de usuario. Ejemplo: «recontar, justificar, ajustar: el 6», o «devolver con plazo nuevo: el 2».
  - Lo saca con las mismas reglas de `m2.decidir`. Una prueba comprueba que cada acción publicada la aceptaría el motor.
  - Sin montos: solo acciones y números de usuario.
- **En el WMS:** se guarda en `WMS_Alertas` con el paso, quién lo tiene y hasta cuándo (columnas nuevas; esa hoja el
  cierre no la lee). A cada persona el servidor le manda solo sus acciones, y el dueño y el paso de cada caso.
- **También le llega a cada persona** lo que mandó en los últimos 14 días, con su respuesta, para que el caso diga
  «Enviado» o «No entró».
- **Se ve:** nada todavía.
- **Prueba de 5 minutos:** la autoprueba M comprueba que a PRB1 no le llega ninguna acción y que a nadie de nivel 1 a 3
  le llega un monto.

### 4.3 · La ventana del caso con sus botones

- **Qué:** la ventana que ya se abre al tocar un caso gana sus botones, solo los de quien entró.
  - Los que piden un dato abren un cuadro chico: a quién se le pide el recuento, la causa, el motivo o el número del
    documento del SIC.
  - Antes de mandar, una confirmación de una línea.
- **Después de mandar:** el caso dice «Enviado · se confirma en la revisión de las 1:13 p. m.». La hora es la próxima
  vuelta que publica el cierre.
  - Si el cierre la rechaza: «No entró: …», con el porqué.
  - La pantalla no cambia el estado del caso hasta que el cierre lo confirma.
- **Prueba de 5 minutos:** la que quedó pendiente hoy. Devuelves con plazo nuevo uno de tus casos que subieron y, en la
  vuelta siguiente, lo ves volver a su dueño con 3 días.

### 4.4 · Las bandejas por próxima acción

En cada portada, arriba de la bandeja de hoy, lo que espera a esa persona. Cada grupo sale solo si tiene casos.

| Portada | Grupos |
|---|---|
| Encargado de Almacén (3) | «Esperan tu visto bueno» (sin RD$; dice «tu visto bueno basta» o «lleva segunda firma») · «Por resolver» · «Salieron de tus manos» · «En comprobación» |
| Coordinador (4) | «Te subieron por vencidos» · «Investigaciones» · «Por aprobar» (justificaciones) · Saldos · «Firmas vencidas» (solo mirar: el Coordinador no firma) · seguimiento de Logística |
| Encargado de Sucursal (5) | «Subieron por vencidos» (tomarlo o devolver con plazo) |
| Cualquier portada | «Esperan tu firma» (con RD$ y por qué le llegó) · «Esperan su registro en el SIC», si le toca a esa persona |
| Directiva | Lo que se venció arriba, marcado. Sin botones |

- **Rojo** solo para lo que vence hoy o ya venció; **ámbar** para mañana.
- **Los filtros de la bandeja** ganan los de acción, como dejó pendiente el rediseño.
- **Prueba de 5 minutos:** entrar como tú y ver tus 16 casos en «Te subieron por vencidos»; entrar con una cuenta de
  prueba de nivel 3 y no ver ni un monto.

### 4.5 · Admin · Repartir completo

- **La tanda del rezago:** la fecha de arranque de la capa de prueba se pone en Repartir y viaja al cierre con la tabla
  de «Quién responde». Hoy solo se puede poner desde esta PC.
- **La decisión de política** de las compras del 202 (decidido el 03/12): solo el usuario 1, sobre el grupo entero,
  con su texto, eligiendo b (vuelven a su dueño con plazo nuevo) o c (se cierran como aceptadas). Necesita su parte en
  el cierre.
- **Prueba de 5 minutos:** poner la fecha y ver en la vuelta siguiente cuántos casos de rezago empiezan su tanda.

### 4.6 · Recontar y el ajuste, con el conteo del WMS

- **«Recontar»** crea la tarea de recuento del WMS (una «RCT»), asignada a quien eligió el dueño, y deja su acción en
  el buzón.
  - Hoy el WMS solo crea un recuento al cerrar un conteo abierto. Un caso casi siempre sale de un conteo ya cerrado:
    crear el recuento desde ahí es un camino nuevo.
- **«Ajustado en el SIC»** usa la referencia del SIC del conteo. Sin las firmas completas, tampoco en la pantalla del
  conteo se puede escribir.
  - Hoy cualquiera que entró puede cerrar con ajuste o escribir la referencia de cualquier almacén. Con M2 eso pasa a
    pedir las firmas.
- **Es la pieza más delicada:** toca pantallas que el almacén ya usa todos los días (Inventario).
- **Antes de programarla hay que mirar una cosa:** si los conteos del clon son los mismos que los del original. Los
  casos salen del original; si el clon no tiene ese conteo, la tarea no se puede crear ahí.
- **Prueba de 5 minutos:** pedir un recuento desde un caso y ver la tarea en Inventario, asignada a esa persona.

### Al final · El caso de punta a punta (sección 9 del encargo)

- Nace, tiene dueño, otra persona lo recuenta, se pide el ajuste, el Encargado da el visto bueno, se pone la segunda
  firma, se registra «Ajustado en el SIC» con su documento, y el cierre lo comprueba y lo cierra.
- **Hace falta poner, solo en el clon y por un rato:** las cuentas de prueba PRB1 a PRB3 con su nivel, y en
  «Quién responde» como dueño, Encargado y segunda firma de un almacén. Los niveles los pones tú.
- Hoja de 15 minutos.

### El calendario, si todo sale bien

Una subida por día hábil, y solo si la del día anterior pasó su hoja:

| Día | Subida |
|---|---|
| Martes 08/12 | La 148 (ya lista: la puerta conoce «tomarlo» y «devolver con plazo nuevo») |
| Miércoles 09/12 | 4.1 |
| Jueves 10/12 | 4.2 |
| Viernes 11/12 | 4.3, con tu prueba de «devolver con plazo nuevo» |
| Lunes 14/12 | 4.4 |
| Martes 15/12 | 4.5 |
| Miércoles 16/12 | 4.6 |
| Jueves 17/12 | El punta a punta |

La maqueta de 4.3 y 4.4 la hago mientras suben 4.1 y 4.2, y tiene que tener visto bueno antes del viernes 11/12.

## 3. Lo que cambia de M1

- El cuadro «Quién firma qué» sale de «Quién responde», que ya existe.
- La Directiva no tiene «Esperan tu decisión» ni botones (pregunta 4).
- «Esperan a la Directiva» pasa a decir «Esperan una decisión de política».

## 4. Lo que no cambia

- Cada acción entra por la puerta del buzón, que ya existe y ya está probada (147 y 148).
- El cierre decide todo. La pantalla no cierra nada a mano.
- A los niveles 1 a 3 no les llega RD$, topes ni casos de Saldos.
- A 390 px de ancho no hay desplazamiento de lado. Lo que no funciona todavía no se dibuja como botón apagado.

## 5. Preguntas (una por línea)

1. ¿Visto bueno al orden: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6 y al final el punta a punta?
2. ¿El cierre publica quién puede qué, para que las reglas vivan en un solo sitio? Recomiendo que sí.
3. **La lista de causas para «Justificar» y «Causa encontrada» no existe.** ¿La defines tú o propongo una?
4. **Directiva:** el encargo dice «sin "Esperan tu decisión"»; el rediseño la puso arriba. Con la decisión del 03/12
   (la registra el usuario 1), propongo que la Directiva la vea solo para mirar y el botón viva en Repartir.
5. ¿Una maqueta primero, de la ventana del caso y de las bandejas, mientras subo 4.1 y 4.2, que no se ven?
6. ¿Para el punta a punta, PRB1 a PRB3 con nivel y en «Quién responde» del clon, por un rato?
7. **«Mover un caso de dueño» y «asignar en bloque»** (Repartir los anuncia): con «Quién responde», cada caso ya tiene
   su dueño por área y almacén. Propongo dejarlos fuera de M2: para cambiar de dueño, se cambia la tabla. ¿De acuerdo?

## Decidido por la dirección el 07/12/2026 (respuestas a este plan)

Palabra por palabra; el nombre de quien opera va como «quien opera».

1. «Orden: sí. 4.1 → 4.2 → 4.3 → 4.4 → 4.5 → 4.6 → asignación de conteos → punta a punta. Falta en el plan la
   asignación de conteos del Asistente (nivel 2), decidida el 3/12: el plan de cíclicos del día y los recuentos,
   asignados desde el WMS, y el recuento siempre a otra persona. Va después de 4.6, que crea las tareas de recuento.»
2. «El cierre publica quién puede qué: sí. La puerta del WMS rechaza lo que no puede ser, y el cierre vuelve a
   comprobar todo al recibir la acción.»
3. «Causas: propónmelas tú. Fuentes: los 6 motivos de la maqueta, la lista del paquete de entrega y los motivos que la
   gente escribió en los conteos «Cerrado con Ajuste» de los últimos 12 meses, agrupados. Unas 8, más «Otra» con texto
   obligatorio. Para cada causa, si es de registro (no se perdió nada) o física (sí se perdió). Va antes de 4.3.»
4. «Directiva: solo mira. La decisión de política se registra en Repartir (usuario 1).»
5. «Maqueta de la ventana del caso y de las bandejas: sí, con el molde de la guía, mientras suben 4.1 y 4.2. La
   ventana de quien firma lleva la comparación con el conteo anterior, leída al abrirla. [Quien opera] tiene que
   aprobarla antes del viernes 11/12.»
6. «PRB1 a PRB3 con nivel y en «Quién responde» del clon, por un rato: sí. Al terminar, se deja todo como estaba.»
7. «"Mover un caso de dueño" y "asignar en bloque": fuera de M2. Si en las primeras semanas llegan casos mal, se agrega
   para el Admin, con motivo.»

Además:

- «Se aprueba en un solo lugar: las bandejas (4.4). La tabla de «Recepción y conteos» del sábado queda como historia de
  lo cerrado, con un enlace a la bandeja.»
- «4.6: cerrarConAjuste, cerrarConRecuento y guardarReferenciaSIC piden además que el almacén sea de quien entró. Para
  el día del original, anota que desde ahí ningún ajuste se registra en el SIC sin sus firmas: los gerentes tienen que
  estar firmando desde el primer día.»
- «4.6 en el clon: si el conteo de un caso no existe en el clon, el punta a punta se hace con un conteo AUTOPRUEBA,
  marcado como prueba. Dímelo antes de programarlo.»

### Lo que cambia en el plan

| Pieza | Cambio |
|---|---|
| Antes de 4.3 | **La lista de causas:** unas 8 más «Otra» con texto obligatorio, cada una marcada «de registro» o «física». La propongo con las tres fuentes |
| La maqueta | Con el molde de la guía. La ventana de quien firma trae la comparación con el conteo anterior, leída al abrirla. Visto bueno de quien opera antes del viernes 11/12 |
| 4.4 | Las bandejas son el único lugar donde se aprueba. La tabla de «Recepción y conteos» queda como historia de lo cerrado, con un enlace a la bandeja |
| 4.5 | La Directiva solo mira. La decisión de política, en Repartir, solo el usuario 1 |
| 4.6 | Las tres funciones de Inventario piden además que el almacén sea de quien entró. Si el conteo del caso no existe en el clon, se avisa antes de programar y el punta a punta va con un conteo AUTOPRUEBA |
| **4.7 (nueva)** | **La asignación de conteos del Asistente (nivel 2):** el plan de cíclicos del día y los recuentos, asignados desde el WMS; el recuento siempre a otra persona. Va después de 4.6 |
| Punta a punta | Con PRB1 a PRB3 con nivel y en «Quién responde» del clon. Al terminar, todo queda como estaba |
| Fuera de M2 | Mover un caso de dueño y asignar en bloque. Si en las primeras semanas llegan casos mal, se agrega para el Admin, con motivo |

### Para el día del original

- Desde que suba 4.6, **ningún ajuste se registra en el SIC sin sus firmas.** Los gerentes tienen que estar firmando
  desde el primer día: el entrenamiento de los usuarios 10, A2, A11, 2034 y 1 va antes de encender M2 en el original.

### El calendario, al día

| Día | Subida |
|---|---|
| Martes 08/12 | La 148, sola |
| Miércoles 09/12 | 4.1 (se programa el 08/12, después de subir la 148, para no mezclar las dos) |
| Jueves 10/12 | 4.2 |
| Viernes 11/12 | 4.3, si la maqueta y la lista de causas tienen visto bueno |
| Lunes 14/12 | 4.4 |
| Martes 15/12 | 4.5 |
| Miércoles 16/12 | 4.6 |
| Jueves 17/12 | 4.7, la asignación de conteos |
| Viernes 18/12 | El punta a punta |

## La lista de causas: propuesta (07/12/2026; va antes de 4.3)

Para «Justificar» (el dueño) y «Causa encontrada» (el Coordinador). La misma lista en los dos.

### Las tres fuentes

| Fuente | Qué trae |
|---|---|
| Las maquetas | 6 motivos en la del 24/11 (dígito ya corregido, otro código, unidad o empaque, documento en trámite, avería o merma, otro) y 6 en la de «Recepción y conteos» del 03/12 (conteo, captura o unidad, documento, despacho sin factura o sobreventa, avería o merma, faltante del proveedor), más «Sin explicación» |
| El paquete de recepción | 12 motivos (`turnos/sql/005_diferencias.sql`), con «exige investigación» y «Otro» con texto obligatorio |
| Lo que la gente escribió en los conteos «Cerrado con Ajuste» | **Nada.** Los 318 de la copia del WMS dicen «Decisión Usuario»: la pantalla manda ese texto fijo. Solo 14 líneas traen un comentario, y es la marca «extra manual» del sistema |

**Lo que sí escribe la gente es la observación de los ajustes manuales del SIC.** La usé en lugar de la tercera fuente:
285 documentos de clase 17, 18 y 19 en los últimos 12 meses, agrupados con las 24 familias que ya usa la Cartera del WMS
(`CARTERA_MOTIVOS`). 283 traen observación.

### La propuesta: 8 causas y «Otra»

| # | Causa | Tipo | De dónde sale | En el SIC, 12 meses |
|---|---|---|---|---|
| 1 | Error de conteo: el recuento lo corrigió | De registro | Las dos maquetas y el paquete | 13 documentos («resultado de conteo») |
| 2 | Está en el código hermano (cruce de códigos) | De registro | Maqueta del 24/11 y paquete | **110 documentos, RD$ 2.18 M: la causa número uno** |
| 3 | Error de captura: dígito, unidad, empaque o factor | De registro | Las dos maquetas y el paquete | 18 (dígito 5; corrige otro ajuste 13) |
| 4 | Documento sin registrar: compra, devolución o traslado | De registro | Maqueta del 24/11 («documento en trámite») y 4 del paquete | 54 (entrada provisional 10, aparece en almacén 26, fuera de inventario 5, entrada para facturar 5, traslado 4, devolución 4) |
| 5 | Facturado y todavía en el piso | De registro | Paquete | — |
| 6 | Despachado sin factura, o sobreventa | Física | Maqueta del 03/12 | — |
| 7 | Avería, merma o vencido | Física | Las dos maquetas y el paquete | 7 (casi todos de clase 19) |
| 8 | Faltante del proveedor | Física | Maqueta del 03/12 | — |
| — | **Otra** (texto obligatorio, 10 letras o más) | **Física**, hasta que el Coordinador diga otra cosa | Las dos maquetas y el paquete | 83 no caben en las 8 (sin clasificar 58, error de factura 8, promoción 6, no encontrado 5, cambio 4, sin observación 2) |

- **«De registro»:** no se perdió nada; falta o sobra un papel. **«Física»:** la mercancía sí se perdió.
- **«Otra» cuenta como física:** mejor contar de más una pérdida que esconderla. Es la misma regla de la Cartera.
- **«Sin explicación» no es una causa.** Un caso sin explicación no se justifica: el Coordinador lo investiga y, si no
  aparece, «Pérdida confirmada».
- **La lista vive en dos sitios** (la puerta del WMS y `m2.py`), con una prueba que exige que sean iguales, como las
  acciones.

**Visto de paso:** como «Cerrar con ajuste» manda siempre «Decisión Usuario», hoy no se sabe la causa de ningún ajuste
de conteo. Con 4.6, «Cerrar con ajuste» podría pedir esta misma lista. No está pedido: va como pregunta.

### Preguntas sobre la lista

1. ¿Las 8 causas y «Otra», con su tipo?
2. ¿«Otra» cuenta como física?
3. ¿«Cerrar con ajuste», en la pantalla del conteo, pide también la causa de esta lista (en 4.6)?

## La maqueta de 4.3 y 4.4 (07/12/2026; visto bueno de quien opera antes del viernes 11/12)

`m2-maqueta/maqueta.html`, en el molde de la guía. Se abre con doble clic; los datos los arma
`m2-maqueta/armar_datos_m2.py` en esta PC (`datos_m2.js`, fuera de GitHub). Solo lee archivos: el último
`centro_mando.json` de la capa de prueba y «Quién responde».

- **Arriba, «Entrar como»:** Encargado de Almacén 101 (6), Coordinador (2), Encargado de Sucursal 202 (A11) y 203 (2034)
  y Directiva. Cada uno ve solo sus bandejas y sus botones.
- **Las bandejas por próxima acción (4.4)** van arriba de la bandeja de hoy. Cada grupo sale solo si tiene casos.
  Rojo: vence hoy o ya venció. Ámbar: mañana.
- **La ventana del caso (4.3):** «Dónde va», los datos, la comparación con el conteo anterior (en el visto bueno y en
  la firma), «Qué puedes hacer» con un cuadro chico y una confirmación de una línea. Al mandar, «Enviado · se confirma
  en la revisión de las …».
- **Los casos «Ejemplo»** están simulados: hoy ningún caso está en visto bueno, firma ni registro. Salen de los ajustes
  reales de la maqueta del 03/12, con su comparación.
- **Comprobado en el panel:** 82 casos abiertos uno por uno en las cinco personas, cada botón con su cuadro, sin errores;
  a 390 px sin desplazamiento de lado; el nivel 3 no ve un solo RD$.

**Lo nuevo que trae la maqueta y no estaba escrito:**

1. Un grupo «En comprobación» con lo que la persona mandó y todavía no confirma el cierre (o «No entró» y por qué).
2. El Coordinador tiene «Investigar» también en los casos que le subieron.
3. El nivel 5, además de «Tomarlo» y «Devolver con plazo nuevo», tiene los botones del dueño (el motor ya se lo permite).
4. «Pedir recuento» ofrece la gente del almacén sin quienes contaron la línea; eso lo tiene que publicar el cierre en 4.2.

**Visto bueno de quien opera, tal cual: martes 08/12/2026, 8:51 a. m.** Lo revisó en el PDF «Centro de mando - botones
para revisar (07-12-2026).pdf» (7 páginas, se queda en la PC). Quedan aprobados también los cuatro puntos nuevos de
arriba: 4.3 y 4.4 se programan como está la maqueta.

## Decidido por quien opera el 08/12/2026, 11:00 a. m.

1. **La 149 (09/12) lleva 4.1, el arreglo del buzón y 4.2 juntas** (opción b). 4.2 no cambia nada a la vista y la
   autoprueba M la revisa; así se gana un día. Si sale mal, la vuelta atrás a la 148 ya está escrita.
2. **La puerta de 4.3** (la dirección, 07/12: «La puerta del WMS rechaza lo que no puede ser»): rechaza a todos lo que
   no está entre sus acciones publicadas, **salvo PRB1 a PRB3 y solo en el clon** (opción a). Esas tres cuentas pasan
   al cierre, que las rechaza: así la autoprueba M sigue probando el camino entero del buzón (fue la que encontró el
   buzón partido el 08/12). En el original el archivo de la autoprueba no existe y la excepción no corre nunca.

**Cómo se ordena el trabajo:** 4.3 se programa en una rama local aparte (`m2-botones`) para que la 149 suba solo lo
elegido. Se junta con `login-wms` después de publicar la 149.

## 4.3, programada el 08/12/2026 (rama local `m2-botones`, sin subir)

- **La puerta (`mandoAccion`)** deja pasar solo lo que el cierre publicó para esa persona en ese caso (`m2_puede`), también
  al Admin. Sin «quién puede qué» en el caso, no entra nada. El recuento va a alguien activo del almacén que no contó la
  línea. La causa es una de la lista y «Otra» lleva 10 letras o más. PRB1 a PRB3 pasan al cierre solo en el clon.
- **La lista de causas** vive en el WMS (`MANDO_CAUSAS`) y llega a la página con la guía. Es la propuesta del 07/12 tal
  cual; espera el visto bueno de la dirección. El cierre (`m2.py`) acepta cualquier causa no vacía: cuando haya visto
  bueno, la misma lista va al cierre con una prueba que exija que sean iguales.
- **La ventana del caso**, como la maqueta: «Dónde va», el paso y quién lo tiene, «Qué puedes hacer» con sus botones, un
  cuadro chico para el dato y una confirmación de una línea. Al mandar: «Enviado · se confirma en la revisión de las …».
  Si el cierre no lo acepta: «No entró» y por qué. Si en 3 horas no contesta, los botones vuelven. La Directiva solo
  mira.
- **Pruebas:** `mando.test.js` (3 nuevas: la puerta, PRB en el clon, causas y gente) y `mando_guia_local.js` (21
  comprobaciones en Edge con el archivo de verdad: justificar con «Otra», pedir recuento sin quien contó, «Enviado»,
  «No entró», la puerta que rechaza, 390 px y la Directiva). Las nuevas fallan contra el código de antes.

**Lo que falta de la ventana (no cabe sin el cierre):**
1. **«Tu visto bueno basta» o «lleva segunda firma»** para el Encargado de Almacén: el nivel 3 no recibe el monto, así que
   lo tiene que publicar el cierre por caso (un sí o no, sin monto). Va con 4.4, donde está el grupo «Esperan tu visto
   bueno». Hasta entonces, la confirmación dice las dos cosas.
2. **La comparación con el conteo anterior**, leída al abrir la ventana en el visto bueno y en la firma. Hace falta una
   puerta que lea el SIC. Hoy ningún caso llega a esos pasos (llegan con 4.6), así que va antes de 4.6.

## 4.4, programada el 08/12/2026 (rama local `m2-botones`, sin subir)

- **«Lo que espera por ti»**, debajo del semáforo y arriba de la bandeja de hoy, en las portadas de los niveles 3 a 5. Cada
  grupo sale solo si tiene casos, con lo más urgente arriba. Rojo: vence hoy o ya venció. Ámbar: el día hábil siguiente.
  - **Nivel 3:** Esperan tu visto bueno («Tu visto bueno basta» o «Lleva segunda firma») · Por resolver · Salieron de tus
    manos (solo mirar) · En comprobación.
  - **Nivel 4:** Te subieron por vencidos · Esperan tu registro en el SIC · Por aprobar · Investigaciones · Tus casos como
    dueño · Firmas vencidas (solo mirar) · Seguimiento de Logística y Facturación (solo mirar) · En comprobación.
  - **Nivel 5:** Esperan tu firma (con RD$ y por qué le llegó) · Subieron por vencidos · Los que tomaste · En comprobación.
  - A quien le toque un visto bueno, una firma o un registro en el SIC, le sale el grupo aunque no sea de su nivel.
- **Los grupos salen de lo que publica el cierre:** el paso, quién lo tiene y las acciones de esa persona. La pantalla no
  decide nada.
- **La Directiva**, solo para mirar: «La escalera hoy» (cuántos casos hay en cada escalón), «Se vencieron arriba» (los
  marcados; si no hay, lo primero que puede llegar) y «Esperan una decisión de política» (la registra el usuario 1).
- **«Recepción y conteos»** queda como historia de lo cerrado, con «Ir a tu bandeja →». Se aprueba solo en la bandeja.
- **Los filtros de la bandeja:** «Te toca» (niveles 3 a 5). «Tu firma» (nivel 5) cuenta solo la firma que de verdad le
  espera; antes contaba todo lo de más de RD$ 5,000.
- **El cierre publica `m2_segunda`** («no», «tope» o «conto») en los casos que esperan el visto bueno o la segunda firma,
  con la regla del motor. Al nivel 3 el WMS le manda solo «sí» o «no»: el tope es dinero.

**Lo que decidí yo y no estaba en la maqueta:**

1. Lo que el cierre no dejó entrar se queda un día en «En comprobación», contado desde que contestó. Lo enviado sin
   respuesta se queda ahí hasta que conteste.
2. El nivel 5 tiene «Los que tomaste»: en la maqueta no había dónde ver un caso después de tomarlo.
3. «Tus casos de Saldos y Sistemas» se llama «Tus casos como dueño»: sale todo lo que el Coordinador tenga como dueño.
4. Un caso en recuento va a «Salieron de tus manos», como en la maqueta, aunque desde su ventana el dueño todavía puede
   justificarlo o pedir el ajuste.

**Pruebas:** `mando.test.js` (2 nuevas), `mando_guia_local.js` (32 comprobaciones de 4.4 en Edge, con el archivo de
verdad y posiciones de prueba para los cuatro niveles) y `banco_m2_buzon.py` (sección 1c). Las nuevas fallan contra el
código de antes.

**Lo que falta de la ventana:** la comparación con el conteo anterior, antes de 4.6.

## La comparación con el conteo anterior: plan corto (08/12/2026)

**Lo que ya tiene visto bueno** (la maqueta, 08/12 8:51 a. m.): en el visto bueno y en la firma, la ventana del caso
trae «Conteo anterior validado · + Entradas · − Salidas · = Debería haber · Conteo actual · Diferencia de la ventana».
Debajo, los documentos de ese tramo, con el que mueve casi lo mismo que la diferencia marcado, y una conclusión de una
línea. Solo cantidades, sin RD$: el nivel 3 también la ve. **Lo que falta decidir es de dónde se lee.**

### Lo medido hoy (solo lectura; el SIC directo, con freno, entre pulsos)

- **Los casos que llegarán al visto bueno y a la firma son los de conteo (R12).** Hoy son 115, cada uno de un solo
  producto, con el número de su conteo.
- **El clon no tiene esos conteos.** Solo 6 de los 115 están en el clon: su copia del original se quedó atrás. El cierre
  sí los tiene todos, porque lee la copia del original cada 30 minutos.
- **El cierre ya guarda el kárdex del SIC** desde 2019 (DPE) y 2020 (OPT), ventas incluidas, con fecha y hora. Lo lee
  cada 30 minutos para las reglas.
- **Leída del SIC o armada con lo que guarda el cierre, da lo mismo.** Se compararon 112 casos; en 3 el caso no tiene
  producto en la base.

  | | Casos |
  |---|---|
  | Iguales en todo | 107 (en 13 de ellos, ninguno de los dos caminos encuentra un conteo anterior) |
  | Distintos | 5, solo en el saldo de referencia del kárdex (de 0.02 a 5 unidades). El tramo y la conclusión son iguales |

  Directo al SIC tarda unos 4 s por caso (10 consultas). Con lo que guarda el cierre, 0.24 s, sin preguntarle nada al
  SIC.
- **Lo que diría hoy la ventana en esos 112 casos:**

  | Conclusión | Casos |
  |---|---|
  | Nada en el tramo explica la diferencia | 45 |
  | El SIC nunca recogió el conteo anterior | 33 |
  | Un documento mueve casi lo mismo que la diferencia | 13 |
  | No hay un conteo anterior validado | 13 |
  | El tramo cuadra: la diferencia ya venía del conteo anterior | 8 |

  Entre un conteo y el anterior pasan 97 días de mediana (el más largo, 287). En el tramo hay 2 documentos de mediana
  (el que más, 23).
- **Facturas anuladas:** en ninguno de los 112 tramos aparece una, así que no cambian nada. Se cuentan como las tiene el
  SIC y, si aparece una, se marca «anulada». Es la regla del Kárdex (dirección, 02/12: no esconder nada).

### La propuesta: el cierre la arma y la ventana la dibuja

En cada revisión, el cierre arma la comparación de los casos que la llevan y la publica con el caso. La ventana la
dibuja tal cual y dice «Leída del SIC en la revisión de las 12:13».

| | El cierre la arma (propuesta) | El WMS la lee del SIC al abrir la ventana |
|---|---|---|
| En el clon | Funciona con los casos de verdad | Sin los conteos en el clon: casi siempre «no hay conteo anterior» |
| El SIC | Nada nuevo: usa lo que ya lee | Una o dos llamadas al servicio web por cada ventana abierta, de día |
| Frescura | La de la última revisión (30 minutos) | Al segundo |
| Cómo se prueba | Banco en esta PC, de día | Dentro del clon: F y G, después de las 7 p. m. |

La dirección pidió «leída al abrirla» (07/12). En la práctica no se pierde nada: el tramo va de un conteo a otro, los dos
ya pasados, y no cambia entre una revisión y la siguiente. Lo que se gana es no cargar de día el servicio web lento, y
que funcione en el clon con los casos de verdad.

**Cómo iría:**
- **Cierre (`m2_buzon`):** la comparación de cada caso se arma una vez y se guarda. Se rehace solo si cambia su conteo.
  Va en el caso publicado (`m2_cmp`), sin montos ni nombres.
- **WMS:** una columna más en `WMS_Alertas`, y la ventana la dibuja como la maqueta.
- **Pruebas:** un banco del cierre que la coteja con el SIC en unos casos (como la medición de hoy), `mando.test.js` y
  `mando_guia_local.js`. Las nuevas fallan contra el código de antes.
- **Subida:** la 151, después de la 150.

### Para 4.6 (la dirección pidió «dímelo antes de programarlo»)

109 de los 115 conteos de los casos de hoy no existen en el clon. El punta a punta de 4.6 en el clon irá con un conteo
AUTOPRUEBA, marcado como prueba, como dijo la dirección el 07/12.

### Preguntas

1. ¿El cierre arma la comparación y la publica (propuesta), o el WMS la lee del SIC al abrir la ventana?
2. ¿Dónde sale?
   - **(a)** Solo en el visto bueno y en la firma, como la maqueta. Hoy ningún caso llega ahí: la prueba de 5 minutos
     espera a 4.6.
   - **(b)** Además, en la ventana de todo caso de conteo, para quien lo tenga. Al dueño le sirve para decidir entre
     recuento, justificar o pedir el ajuste, y se puede probar en el clon antes de 4.6.

### Decidido por quien opera el 08/12/2026: «a, empieza»

El cierre la arma y la publica con el caso (pregunta 1, la propuesta). Sale en la ventana de todo caso de conteo, para
quien lo tenga (pregunta 2, opción b): se prueba en el clon antes de 4.6.

## La comparación, programada el 08/12/2026 (la 151; el cierre, en vivo desde las 12:48)

**Cierre (en `login-wms`, `9fc9a4e`; corre desde las 12:48 de hoy):**
- `cierre_semanal/m2_comparar.py` hace la cuenta de `armar_recepcion.comparar` con lo que guarda el cierre: el conteo
  anterior validado del mismo producto en el mismo edificio (el 101 y el 102 juntos), el kárdex del tramo con los
  dependientes en unidades del maestro, y el documento que mueve casi lo mismo que la diferencia.
- `m2_buzon.py` la pone en cada caso de conteo (R12) como `m2_cmp`. Sin montos ni nombres.
- Se guarda por día en `logs/m2_comparacion.json`. La primera vuelta del día tarda unos 24 s más; las demás, centésimas.
  Con freno de 60 s: lo que no alcance queda para la vuelta siguiente.
- Si la comparación falla, los casos salen sin ella y la nota de la vuelta dice «comparación: falló».
- `banco_m2_comparar.py`: los escenarios sin base y, contra la base (solo lectura), 112 de 115 casos de hoy en 23 s,
  la copia de los conteos igual a la extracción (1280 de 1280) y 6 de 6 iguales al SIC. También corre en
  `antes_de_subir` (sin el SIC).

**WMS (en `m2-comparar`, sin subir):**
- `WMS_Alertas` guarda la comparación en una columna más (`M2Cmp`, la 38), limpia campo por campo. Si no tiene la
  forma esperada, no se guarda y la ventana no la enseña.
- La ventana del caso la dibuja debajo de los datos y arriba de «Qué puedes hacer», con «Leída del SIC en la revisión
  de las …». El nivel 3 también la ve; no lleva RD$.
- Pruebas: `mando.test.js` (2 nuevas) y `mando_guia_local.js` (una ventana por cada conclusión, el caso sin anterior,
  el caso sin comparación, el nivel 3 y el Coordinador, y 390 px). Las nuevas fallan contra el código de antes.

**Decisiones mías que no estaban en la maqueta:**
1. **«Diferencia del tramo»** en vez de «Diferencia de la ventana»: «ventana» ya es el cuadro que se abre.
2. **Solo los casos de conteo (R12).** Los demás casos no tienen un conteo con qué comparar.
3. **Hasta 5 documentos** y «Y N documentos más en el kárdex de ese tramo». El documento marcado siempre sale entre
   los 5.
4. **Sin conteo anterior validado,** una sola frase: «no hay con qué comparar» y lo que contaron.
5. **Los 3 casos sin producto en la base** salen sin la sección.

**La prueba de 5 minutos (la 151):** abrir en el clon uno de tus casos de conteo y ver la comparación debajo de los
datos.

## 4.5 · Admin · Repartir completo: plan corto (08/12/2026, sin programar)

**Ya decidido:**
- La fecha de arranque de la capa de prueba se pone en Repartir y viaja al cierre con «Quién responde» (plan del
  07/12). La del original se queda vacía hasta ese día (dirección, 03/12).
- La decisión de política la registra solo el usuario 1, sobre el grupo entero, con su texto, eligiendo b o c. El
  texto dice quién decidió y cuándo. Si es c, el monto aceptado sale en el resumen semanal de la Directiva (03/12).
- La Directiva solo mira (07/12).

### Lo medido hoy (revisión de la 1:42 p. m.)

- **La fecha hoy solo se puede poner desde esta PC.** En el clon está vacía: 267 casos del rezago no suben.
- **Lo que hace la fecha (la escalera ya lo hace así desde el bloque 3):** todo caso abierto que se detectó antes de
  esa fecha entra a la tanda, con 20 días hábiles desde ella. No es solo el rezago.
  - Hoy serían 336 casos: 268 del rezago y 68 del día a día.
  - Los 17 que subieron por vencidos (14 al usuario 2) vuelven a su dueño, con sus 20 días.
  - Lo que se detecte después de la fecha va con sus 7 días, como siempre.
  - Con la fecha el 10/12, la tanda vence el lunes 11/01/2027. No cuentan el 25/12, el 01/01 ni el 04/01.
- **Hay otra fecha:** las portadas (el rezago aparte y el avance de la tanda) leen la de M1. Está vacía, y la dirección
  la dejó vacía hasta el día del original. Si solo se pone la de la capa, en el clon la escalera tendría la tanda y las
  portadas seguirían diciendo «La tanda todavía no arranca».
- **Lo que espera política es un solo grupo:** 17 compras del 202 (Logística, R04), RD$ 3.74 M, la más vieja desde el
  02/10. Hoy no son de nadie y su reloj no corre.

### Cómo lo haría

**La fecha de la tanda, en Repartir (solo el Admin):**
- Un campo de fecha con «Guardar». Deja su fila en `WMS_Auditoria` y sale al cierre con la tabla de «Quién responde».
- Debajo, lo que hizo la última revisión. Por ejemplo: «La revisión de las 2:41 p. m. usó el 10/12: 336 casos en la
  tanda, vencen el 11/01».
- Vacía es sin tanda, como hoy. No acepta una fecha antes del 30/09 ni más de 30 días hacia adelante.

**La decisión de política, en Repartir:**
- Cada grupo que espera, con sus casos y su monto. El botón «Registrar la decisión» solo le sale al usuario 1; a los
  demás, «La registra el usuario 1».
- Se elige b o c, se escribe el texto (10 letras o más) y se confirma en una línea. Entra por el buzón y la confirma la
  revisión siguiente, como los botones de 4.3.
- El cierre vuelve a comprobar que sea el usuario 1, que el grupo siga esperando en esa capa y que no tenga ya una
  decisión.
- **b:** cada caso sale de la espera y va al dueño de su área y almacén (hoy, Logística del 202), con plazo nuevo.
- **c:** cada caso termina en M2 como «aceptado por política». El monto queda guardado para el resumen semanal (M3).
- Todo en la capa de M2: no toca `aud.hallazgo` ni la excepción que los aparta.

**Pruebas:** los bancos del cierre (la fecha que llega, b, c y alguien que no es el usuario 1), `mando.test.js` y la
página local. Las nuevas fallan contra el código de antes.

**Subida:** la 152, después de la 151. **La prueba de 5 minutos:** poner la fecha y ver, en la revisión siguiente,
cuántos casos entran a la tanda y cuándo vencen.

**Orden:** al poner la fecha, «Te subieron por vencidos» se vacía por 20 días hábiles. Por eso va después de tu prueba
de la 150 (devolver uno de esos casos).

### Preguntas

1. **¿Una sola fecha por capa?**
   - **(a)** La de Repartir manda en todo lo de esa capa: la escalera y las portadas. La de M1 deja de usarse. En el
     original sigue vacía hasta ese día. *Recomendada.*
   - **(b)** Solo en la escalera. Las portadas siguen con la de M1.
2. **b: ¿cuánto plazo nuevo?**
   - **(a)** 7 días hábiles desde la decisión, como un caso nuevo: nunca estuvieron con su dueño. *Recomendada.*
   - **(b)** 3, como «devolver con plazo nuevo».
3. **La decisión en el clon, ¿quién la prueba?** Solo la registra el usuario 1.
   - **(a)** El usuario 1, en el clon, cuando pueda.
   - **(b)** En el clon, PRB1 a PRB3 también pueden, como en la puerta de 4.3. La pruebas tú con una de ellas,
     eligiendo b. *Recomendada.*
   - **(c)** Solo con las pruebas de esta PC. Se estrena en el original.

### Respuestas de quien opera (08/12/2026, 1:50 p. m.): «a, a, b»

1. **(a)** Una sola fecha por capa: la de Repartir manda en la escalera y en las portadas (el rezago aparte y el avance
   de la tanda). La de M1 (`mando.fecha_arranque`) deja de usarse. En el original sigue vacía hasta ese día.
2. **(a)** La política «b» da 7 días hábiles desde la decisión, como un caso nuevo.
3. **(b)** En el clon, PRB1 a PRB3 también pueden registrar la decisión, como en la puerta de 4.3. La prueba quien
   opera con una de ellas, eligiendo b.

## 4.5, programada el 08/12/2026 (la 152; el cierre, en vivo desde las 2:20 p. m.)

**Cierre (en `login-wms`, `191d9f7` y `3840bab`; la primera revisión con 4.5 fue la de las 2:43 p. m.):**
- `m2_buzon.antes()` corre en cada carpeta antes de poner los dueños:
  - Si la tabla de «Quién responde» trae la fecha de la tanda (`capa.fecha_arranque`), la guarda en `m2.parametro`
    para esa capa. Si no la trae (un WMS de antes), usa la última que llegó.
  - Toma del buzón las decisiones de política, las decide (`m2.decidir_politica`) y las aplica a los casos.
  - Publica `m2.fecha` (la fecha que usó, cuántos casos entraron a la tanda y cuándo vencen) y `m2.politica` (los
    grupos que esperan y las decisiones de 14 días).
- La fecha de la capa manda en la escalera y en las portadas (`mando.con_fecha`). La de M1 (`mando.fecha_arranque`)
  solo cuenta donde no hay capa de M2.
- El cierre vuelve a comprobar que decida el usuario 1 (en la capa de prueba, también PRB1 a PRB3), que el grupo siga
  esperando y que no tenga ya una decisión.
- «b»: cada caso va al dueño de su área y almacén con 7 días hábiles desde la decisión. «c»: termina como «aceptado
  por política» y su monto queda para el resumen semanal.
- La revisión de las 2:43 p. m. ya lo publica: la capa de prueba sin fecha, y un grupo esperando (17 casos).
- `banco_m2_repartir.py`: los escenarios sin base y, contra la base dentro de una transacción que se deshace, la fecha
  que llega, una «b», una «c» y las que no entran. También corre en `antes_de_subir`.

**WMS (en `m2-repartir`, sin subir):**
- En «Repartir», arriba de «Quién responde», la sección **«Tanda y política»** (solo para el Admin; cerrada; pide lo
  suyo al abrirla):
  - **Fecha de la tanda:** un campo con «Guardar» y «Quitar la fecha». Pregunta antes de guardar. Se guarda en una
    propiedad del script (no en una hoja), deja su fila en `WMS_Auditoria` y sale al cierre con la tabla de «Quién
    responde» en la vuelta siguiente del reloj. Debajo: «La revisión de las … usó el …: N casos en la tanda, que vencen
    el …».
  - **Esperan una decisión de política:** cada grupo con sus casos, su monto y su caso más viejo. «Registrar la
    decisión» abre b o c y el porqué (10 a 300 letras), y se confirma en una línea. Entra por el buzón; la respuesta
    llega en la revisión siguiente.
  - **Decisiones:** las de 14 días, con quién, cuándo, casos, monto y porqué; y las mandadas que todavía esperan.
- Puertas nuevas: `mandoPoliticas`, `mandoArranqueGuardar` (solo el Admin) y `mandoPolitica` (el usuario 1; en el clon,
  también PRB1 a PRB3).
- En el menú del libro del clon: «Política: registrar «b» como PRB2», para tu prueba.
- Pruebas: `mando.test.js` (6 nuevas), `publicas.test.js`, `autoprueba.test.js` y la página local (`mando_local.js`,
  19 comprobaciones nuevas, también a 390 px). Las nuevas fallan contra el código de antes.

**Decisiones mías:**
1. **El monto solo por la puerta del Admin** (y nivel 4 o más). Si algún día otra persona registra, no lo ve.
2. **La prueba con PRB2 va por el menú del libro**, no por la página: así no hace falta entrar como PRB2.
3. **El vencimiento de la tanda, como en la ventana del caso:** «vencen el martes 12 de enero».
4. **`ida_y_vuelta.js` lee la tabla sin la fecha.** Corre el cierre de verdad contra la base: con la fecha vacía del WMS
   de mentira le borraría al clon la que pusiste.
5. **Cuatro pruebas viejas aceptan CRLF** (`d11baf1`, en `login-wms`). Con `core.autocrlf=true`, git reescribe los
   archivos con CRLF y esas cuatro daban «NO SUBIR» mañana con la 149.

**La prueba de 5 minutos (la 152), después de la de la 150:**
1. En «Repartir» → «Tanda y política», poner la fecha y guardar. En la revisión siguiente (menos de 40 minutos), ver
   cuántos casos entraron a la tanda y cuándo vencen.
2. En el menú del libro del clon, «Política: registrar «b» como PRB2». En la revisión siguiente, el grupo deja de
   esperar y sus casos salen con su dueño y 7 días hábiles.

## 4.6 · Recontar y el ajuste, con el conteo del WMS: plan corto (09/12/2026, sin programar)

**Ya decidido:**
- «Pedir recuento» crea la tarea de recuento del WMS (una «RCT»), asignada a quien eligió el dueño (plan del 07/12).
- Sin las firmas completas no se registra el número del SIC, tampoco desde la pantalla del conteo (plan del 07/12).
- «Cerrar con ajuste», «Cerrar con recuento» y la referencia del SIC piden además que el almacén sea de quien entró
  (dirección, 07/12).
- Si el conteo de un caso no existe en el clon, el punta a punta va con un conteo AUTOPRUEBA. La dirección pidió que
  se le dijera antes de programarlo (07/12).

### Lo medido hoy (copia del WMS original de las 8:23 a. m. y revisión de las 8:24; solo lectura)

- **El cierre lee los conteos del WMS original, no los del clon.** El original deja su copia cada 10 minutos y el cierre
  la carga en cada vuelta. La del clon sale una vez al día y el cierre no la lee.
  - Un recuento hecho en el original le llega al caso en 10 a 40 minutos.
  - **Un recuento hecho en el clon no le llega nunca.**
- **Hoy hay 116 casos de conteo:** 81 de recepción y 35 de cíclicos. 112 tienen producto; los 4 sin producto no
  pueden pedir recuento.
- **Recontar una recepción ya es costumbre:** de los 616 recuentos del original, 377 vienen de una recepción, 211 de
  un cíclico y 28 de un inventario general.
- **El 41 % de los recuentos no se hace.** En 90 días se crearon 134: 55 los canceló solo el WMS a las 120 horas
  («Cancelado - No Cumplimiento»). Los demás: 37 cerrados con ajuste, 31 reenviados, 6 finalizados y 5 abiertos.
- **Nadie escribe el número del SIC en la pantalla del conteo:** 0 de los 61 conteos «Cerrado con Ajuste» de 90 días
  lo tienen.
- **La regla del almacén no separa el 101 del 102:** los 10 usuarios activos que tienen uno tienen los dos. Los dos
  Admin tienen los cuatro almacenes, y el WMS ya los deja pasar en todo.
- **Hoy, al cerrar con recuento, la tarea queda asignada a quien la pidió,** no a otra persona. Eso lo arregla 4.7.

### Cómo lo haría

**1. «Pedir recuento» crea la tarea.**
- Nace cuando el cierre acepta la acción, en la vuelta siguiente del reloj de 5 minutos (de 5 a 40 minutos después).
  Así no queda una tarea de más si el cierre no la acepta.
- Es una «RCT» de un solo producto: el del caso, en su almacén.
  - Va asignada a la persona elegida, colgada del conteo del caso.
  - Deja su fila en `WMS_Auditoria`, con quién la pidió.
- Un caso tiene como mucho un recuento abierto. No cuenta para el tope de 3 reenvíos del conteo.
- La ventana del caso dice «Recuento pedido al usuario N · abierto» (o cerrado).

**2. El cierre sigue el recuento.** Lo ve en la cadena del conteo: asignado a esa persona y creado después de la acción.
- **Si cuadra,** la revisión cierra el caso, como hoy.
- **Si no cuadra,** el caso vuelve a su dueño: «Recontado: la diferencia sigue». El plazo no se detuvo.
- **Si el WMS lo cancela a las 120 horas,** el caso también vuelve a su dueño: «El recuento no se hizo».

**3. Las tres funciones de Inventario piden el almacén de quien entró.** Los Admin pasan, como en todo el WMS.

**4. El número del SIC de un conteo «Cerrado con ajuste» entra solo desde el caso, con sus firmas.**
- La pantalla del conteo ya no lo acepta. Dice: «Este conteo se ajusta desde el Centro de mando, con sus firmas».
- Cuando el cierre comprueba el documento en el SIC, el WMS lo copia al conteo. El número vive en el conteo, como
  decía el plan de M2.
- Así no queda el hueco de los 40 minutos entre «Cerrar con ajuste» y el caso, en que se podría escribir sin firmas.
- Lo que de verdad atrapa un ajuste hecho en el SIC sin firmas es la R29: ya tiene visto bueno (03/12) y está sin
  programar.

**En el clon:** la tarea se crea igual. Sale del producto y del almacén del caso, aunque su conteo no esté en el clon.
- Lo que no se puede ver en el clon es el recuento terminado moviendo el caso: el cierre no lee los conteos del clon.
- Un conteo AUTOPRUEBA tampoco lo arreglaría: está en el clon, así que el cierre tampoco lo lee.
- Esa parte se prueba en el banco del cierre: con la base de verdad, una tarea de recuento de mentira, dentro de una
  transacción que se deshace. En vivo se ve el día del original.

**Pruebas:** el banco del cierre (cuadra, no cuadra, cancelado, otra persona), `mando.test.js`, la revisión de
Inventario (las tres funciones con y sin el almacén, y la referencia bloqueada) y la página local. Las nuevas fallan
contra el código de antes.

**La prueba de 5 minutos (la 153):**
- Por un rato, PRB1 queda como dueño de Inventario de un almacén en «Quién responde» del clon. Lo aprobó la dirección
  el 07/12 para el punta a punta; lo pone y lo quita una función del menú del clon.
- Como PRB1, «Pedir recuento» a PRB2 en un caso de conteo.
- En la revisión siguiente, la tarea está en Inventario, asignada a PRB2.

### Preguntas

1. **¿Cuándo nace la tarea?**
   - **(a)** Cuando el cierre acepta «Pedir recuento», de 5 a 40 minutos después. *Recomendada.*
   - **(b)** Al pulsar, en la puerta. Es al instante, pero si el cierre no la acepta queda una tarea de más, que solo
     el usuario 1 puede cancelar.
2. **¿Dónde se registra el número del SIC de un conteo «Cerrado con ajuste»?**
   - **(a)** Solo desde el caso, con sus firmas; el WMS lo copia al conteo. *Recomendada:* hoy nadie lo usa en la
     pantalla del conteo (0 de 61).
   - **(b)** También en la pantalla del conteo, cuando el caso tenga sus firmas: dos caminos para lo mismo.
3. **¿Dónde se pide la causa de un ajuste?** Hoy «Cerrar con ajuste» manda siempre «Decisión Usuario», y «Pedir el
   ajuste» del caso no pide causa.
   - **(a)** En «Pedir el ajuste» del caso, con la misma lista de «Justificar». Lo pide el dueño, que ya investigó.
     *Recomendada.*
   - **(b)** En «Cerrar con ajuste», en la pantalla del conteo: cambia una pantalla que el almacén usa todos los días.
   - **(c)** En ninguna, por ahora.
4. **Para la dirección: ¿sin conteo AUTOPRUEBA?**
   - **(a)** Sin él. En el clon la prueba llega hasta «la tarea está en Inventario». Lo de después se prueba en el
     banco y se ve el día del original. *Recomendada.*
   - **(b)** Que el cierre lea también los conteos del clon, para la capa de prueba. Es una carga nueva, y la copia
     del clon sale una vez al día.

### Respuestas de quien opera (09/12/2026, 8:50 a. m.): «a, a, a, a»

1. **(a)** La tarea de recuento nace cuando el cierre acepta «Pedir recuento».
2. **(a)** El número del SIC de un conteo «Cerrado con ajuste» entra solo desde el caso, con sus firmas. El WMS lo copia
   al conteo.
3. **(a)** La causa del ajuste se pide en «Pedir el ajuste» del caso, con la misma lista de «Justificar». «Cerrar con
   ajuste» no cambia. Esto contesta también la pregunta 7 del informe del 07/12 a las 12:55.
4. **(a)** Sin conteo AUTOPRUEBA. **Va a la dirección para que lo confirme:** pidió que se le dijera antes de
   programarlo. Informe: `prompt-informe-2026-12-09-0855.md`.

**4.6 se programa cuando la dirección tenga el informe.** Si contesta (b) en la 4, se agrega después: no cambia lo
demás. La lista de causas sigue esperando su visto bueno (preguntas 5 y 6 del 07/12). «Pedir el ajuste» usa la lista
propuesta, como «Justificar» desde 4.3.

## 4.6, programada el 09/12/2026 (la 153; el cierre, en vivo desde las 10:09 a. m.)

**Cierre (en `login-wms`, `366b942`):**
- `m2.decidir`: un caso tiene un solo recuento pedido a la vez. Mientras está en recuento, «Pedir recuento» no sale
  y, si llega, no entra: «Ya hay un recuento pedido al usuario N: espera a que termine». Un caso sin producto no lo
  admite.
- «Pedir el ajuste» guarda su causa. `AJUSTAR_PIDE_CAUSA = False` hasta que se publique la 153: hasta la 152, el clon
  manda el ajuste sin causa y no se le puede rechazar. El día que se publique, `True`.
- `m2_buzon.trabajos_wms`: la respuesta de cada acción aceptada lleva lo que el WMS tiene que hacer.
  - Para un recuento: la referencia («Centro de mando · CAS-0142»), a quién, el almacén, el producto y el conteo más
    nuevo del caso como padre.
  - Para «Ajustado en el SIC»: el documento y los conteos del caso.
- `m2_buzon.recuentos`: el cierre sigue el recuento en la copia del WMS. Mira las tareas con esa referencia, asignadas a
  esa persona y creadas después de la acción, más las que salieron de reenviarlas.
  - Si se cierra sin cuadrar, el caso vuelve a su dueño: «Recontado por el usuario N: la diferencia sigue».
  - Si el WMS la cancela, el caso también vuelve: «El recuento del usuario N no se hizo: el WMS lo canceló».
  - Si cuadra, la revisión cierra el caso, como hoy.
  - Lo hace con un evento del cierre, sin acción del buzón. La escalera no lo cuenta: el plazo no se detiene.
- Cada caso lleva `m2_recuento` (a quién, en qué va, el texto y desde cuándo). No lleva montos.
- `banco_m2_recontar.py` (nuevo) prueba el motor sin base y, contra la base en una transacción que se deshace, un caso
  R12 de verdad con tareas de mentira en la copia del WMS. También corre en `antes_de_subir`.
- Los bancos de antes cambiaron en dos cosas:
  - sus casos inventados llevan producto;
  - el buzón ya no espera «Pedir recuento» en un caso que está en recuento.

**WMS (en `m2-recontar`, sin subir):**
- La carga de cada revisión hace lo aceptado que le toca (`_mandoTrabajosM2_`), fuera de su candado.
  - Crea la tarea de recuento como cualquier recuento (`crearTareaConteo_`), con su correo de aviso.
  - Copia el número del SIC a los conteos del caso que estén cerrados con ajuste y no tengan uno.
  - Cada cosa deja su fila en `WMS_Auditoria` a nombre de quien la pidió: `recuento_m2` o `referencia_sic`.
  - La columna nueva **Hecho** de `WMS_Mando_Buzon` dice qué hizo: el número de la tarea, a qué conteos copió el
    número, o por qué no pudo. Así cada cosa se hace una sola vez.
- `WMS_Alertas` lleva una columna nueva al final, **M2Recuento**. La ventana del caso la muestra debajo del paso:
  «Recuento: Recuento pedido al usuario 20 · abierto · pedido el …».
- «Pedir el ajuste» pide la causa, con la misma lista de «Justificar». La puerta la exige.
- La pantalla del conteo ya no guarda el número del SIC de un conteo «Cerrado con Ajuste», ni el servidor.
- `cerrarConAjuste`, `cerrarConRecuento` y `guardarReferenciaSIC` piden el almacén del conteo: «Este conteo es del
  almacén N, que no está entre los tuyos». Los Admin pasan.
- En el menú del libro del clon: «Recuento: PRB1 dueño de Inventario del 101 (poner o quitar)», para tu prueba.
- Pruebas:
  - `mando.test.js`: 5 nuevas.
  - `bloque_e.test.js`: el número bloqueado y las tres funciones sin el almacén.
  - `publicas.test.js` y `autoprueba.test.js`: la opción nueva del menú.
  - La página local: 5 comprobaciones nuevas.
  - Las nuevas fallan contra el código de antes; todas pasan (556 y 179).

**Decisiones mías:**
1. **Sin producto no hay recuento.** Hoy son 4 casos de 116. Sin producto no hay qué poner en la tarea.
2. **En el clon el cierre no sigue el recuento.** Solo lo sigue en la capa «original»: la copia que carga es la del WMS
   original, y una tarea igual en ella no es la del clon. En el clon el caso se queda en «Recuento pedido».
3. **Si un recuento se reenvía,** el cierre lo sigue en la tarea nueva. «No se hizo» solo si todas se cancelaron.
4. **El padre de la tarea es el conteo más nuevo del caso,** por su fecha.
5. **Si el caso ya se cerró,** la tarea no se crea: no hay nada que contar. Tampoco si pasa de 20 productos (no hay
   ninguno así hoy).
6. **El WMS hace hasta 5 cosas por carga.** Lo que falla se intenta con la revisión siguiente. Lo que no se puede hacer
   (llegó incompleto) queda escrito en Hecho con su porqué y no se repite.
7. **Hecho no sale en pantalla:** queda en la hoja, para revisar. En el piso no se ven códigos.
8. **El número del SIC no pisa uno que ya esté:** si el conteo ya tenía número, Hecho lo dice.
9. **La tarea va asignada a la persona elegida** y el correo de aviso es el de cualquier recuento. Lo de 4.7 (a quién se
   le asigna al cerrar con recuento en la pantalla del conteo) no cambia aquí.

**La prueba de 5 minutos (la 153), después de la de la 152:** `planificacion/fase-0/version-153-mirar-en-el-clon.md`.
1. En el menú del libro del clon, PRB1 como dueño de Inventario del 101.
2. Como PRB1, «Pedir recuento» en un caso de conteo del 101. En el mismo caso, «Pedir el ajuste» pide la causa (sin
   mandarlo).
3. En la revisión siguiente, la tarea está en Inventario, asignada a esa persona, y el caso dice «Recuento pedido».
4. La misma opción del menú devuelve el dueño de antes.

## 4.7 · A quién se le asignan los conteos: decidida y programada el 09/12/2026 (la 154)

Quien opera pidió el 09/12 «programa la parte de quién se le asignan los conteos». Antes de programar contestó cuatro
preguntas; eligió las cuatro recomendadas.

### Lo que había

- La tarea quedaba a nombre de quien la creaba. «Cerrar con recuento» la dejaba a nombre de quien la pedía: 527 de 607
  recuentos los hizo quien contó.
- «Mis tareas» enseña todos los conteos de tus almacenes; la asignación no impedía nada.
- No había manera de asignar ni de reasignar.

### Lo que decidió quien opera (09/12/2026)

1. **La asignación solo impide el recuento:** quien contó el conteo de origen no cuenta ni finaliza su recuento. Lo demás
   sigue como hoy: la tarea dice de quién es, y en «Mis tareas» salen primero las tuyas.
2. **Se asigna en Inventario («Mis tareas»),** no en una portada nueva del Asistente. La lista de personas no trae a quien
   contó el original.
3. **«Cerrar con recuento» deja la tarea por asignar.** El Asistente elige quién la cuenta.
4. **El plan de cíclicos del día va aparte,** con su propio plan corto.

### Programado (WMS, rama `m2-asignar`; el cierre no cambia)

- **La puerta del conteo:** `guardarAvanceConteo`, `guardarYFinalizar` y `agregarProductoExtraConteo` rechazan al que contó
  el conteo de origen o cualquiera de su cadena: «Este recuento lo cuenta otra persona: tú contaste el conteo de origen.»
  Nada se escribe. La lista se recuerda 6 horas por recuento, cuando todos los de su cadena están cerrados.
- **«Cerrar con recuento»** crea la tarea sin persona y lo dice: «Recuento 1/3 generado, por asignar.» El correo de la tarea
  nueva dice «Responsable: Por asignar».
- **Si nadie la asigna,** la toma quien guarda el primer cambio. Queda su fila en `WMS_Auditoria` («Lo tomó al empezar a
  contar»).
- **Dos puertas nuevas:**
  - `conteoPersonas` dice a quién se le puede asignar.
  - `conteoAsignar` asigna o reasigna, dentro del candado y con su fila de auditoría (antes y después).
  - Contestan a los niveles 2 a 5 y al Admin, en sus almacenes. Las públicas pasan de 134 a 136.
- **«Mis tareas»:**
  - Cada tarea abierta dice «Tuya», «Usuario N» o «Por asignar», con «Asignar» o «Reasignar» para quien puede.
  - Primero las tuyas, después las por asignar, al final las de otras personas.
  - El recuento que no puedes contar dice «Lo cuenta otra persona: tú contaste el original» y se abre solo para leer.
- **La pantalla del conteo,** si el servidor lo rechaza, lo dice una vez por conteo, no una vez por renglón.
- **Pruebas:**
  - `asignar.test.js` (7 nuevas, que fallan contra el código de antes).
  - `bloque_c.test.js`: C6 ahora espera «por asignar», nunca a nombre de quien manda la página.
  - `publicas.test.js` (136).
  - La página local `asignar_local.js` (16 comprobaciones), que también corre en `antes_de_subir`.
  - Suite y recorrido completos.

### Decisiones mías

1. **Asignan los niveles 2 a 5 y el Admin.** La Directiva (nivel 6) solo mira. Un nivel 1 o sin nivel no ve el botón y
   la puerta lo rechaza.
2. **Las personas van por su número,** como en «Pedir recuento» del Centro de mando. Al navegador no llega ningún nombre.
3. **«Quién contó» es toda la cadena:** el recuento de un recuento tampoco va a quien contó el primero. Es lo mismo que
   mira el cierre (`m2_buzon`, «quién contó la línea»).
4. **El recuento pedido desde el Centro de mando (4.6) no se reasigna en «Mis tareas».** El cierre lo sigue por la persona
   a la que se pidió; si se cambiara aquí, lo perdería. Sí lo puede contar otra persona que no contó el original.
5. **Reasignar se puede aunque ya hayan empezado a contar.** La persona nueva sigue donde iba la anterior.
6. **Al asignar no sale correo.** Los avisos a cada persona son del bot (M3).
7. **El recuento de la mini app de recepción no cambia.** Sigue su propio camino y aquí se abre solo para leer, como hoy.

### Para el día del original

- Desde que suba, ningún recuento nuevo queda a nombre de quien lo pidió. Los Asistentes tienen que tener nivel 2 en
  `WMS_Usuarios` antes de ese día. Si no, solo los Encargados (nivel 3) y los Admin pueden asignar.

### La prueba de 5 minutos (la 154), después de la de la 153

`planificacion/fase-0/version-154-mirar-en-el-clon.md`:

1. «Mis tareas» dice de quién es cada tarea.
2. Un cíclico de un producto, con diferencia, a recuento. El recuento sale «Por asignar» y te dice que lo cuenta otra
   persona.
3. «Asignar» no te trae a ti; asignarlo a otra persona.

## 4.8 · El plan de cíclicos del día: plan corto (09/12/2026, sin programar)

Es la otra mitad de la asignación de conteos que pidió la dirección el 07/12: «el plan de cíclicos del día y los
recuentos, asignados desde el WMS». Los recuentos quedaron en 4.7. Quien opera pidió el 09/12 que esto fuera aparte.

Lo que se presentó el 05/12: «El sistema propone los conteos del día (lo que tiene alerta, lo sensible y lo de más valor)
y el asistente los asigna».

### Cómo se cuenta hoy (medido el 09/12/2026 en la base del cierre, solo lectura)

Últimos 90 días, que son 64 días hábiles. Una familia es el código madre con sus presentaciones: así cuenta el WMS, y el
101 y el 102 van juntos (SEDE).

| | SEDE (101+102) | 202 | 203 |
|---|---|---|---|
| Días con algún cíclico | 7 | 9 | 16 |
| Renglones contados en cíclicos | 79 | 48 | 165 |
| Renglones por día, el día que se cuenta | 11 | 5 | 10 |
| Familias A con existencia | 39 | 38 | 35 |
| … sin contar en 30 días | 23 | 30 | 20 |
| Familias B con existencia | 49 | 49 | 43 |
| … sin contar en 90 días | 17 | 27 | 23 |
| De los 20 sensibles, con existencia | 20 | 19 | 20 |
| … sin contar en 7 días | 17 | 19 | 14 |
| Familias con alerta abierta (sobreventa, saldo negativo, decimales, existencia descuadrada) | 30 | 5 | 23 |

**En corto:** el día que se cuenta, se cuenta bien, unos 10 renglones. El problema es que casi nunca se cuenta: 7 a 16
días de 64. La mitad de lo A lleva más de un mes sin contarse.

### Lo que ya existe

- **La regla de la maqueta** (`plan_ciclicos` en `rediseno/armar_recepcion.py`, 03/12): las alertas, los 20 sensibles
  cada semana y los A cada mes.
- **Los 20 sensibles** los decidió la dirección el 03/12: los 20 que más explican el faltante en dinero en 12 meses. El
  cierre ya los publica.
- **El cierre ya tiene todo lo que hace falta:** el ABC, la existencia del día, el último conteo de cada familia y las
  alertas abiertas. El WMS no tiene el ABC.
- **El WMS** ya crea un cíclico por familia y junta 101+102 como un solo edificio. Desde 4.7 la tarea puede nacer por
  asignar.

### La propuesta

1. **La lista la arma el cierre una vez al día,** en la primera vuelta después de las 6:00 a. m. Va en el mismo archivo
   del Centro de mando, como una parte más; no es una hoja nueva. Durante el día no cambia. Lo que salta durante el día
   entra en la de mañana.
2. **Qué entra, en este orden:**
   1. las alertas;
   2. los sensibles sin contar en 7 días;
   3. los A sin contar en 30 días, de más venta a menos;
   4. los B sin contar en 90 días.

   Cada familia va una sola vez. Solo entra lo que tiene existencia, salvo el saldo negativo. No entra lo que ya está en
   una tarea abierta ni lo que se contó hoy.
3. **Un tope por edificio al día.** Primero van las alertas. Lo que no cabe vuelve mañana arriba, porque sigue sin contarse.
4. **En el WMS, en «Mis tareas»:**
   - Una caja «Los cíclicos de hoy», para los niveles 2 a 5 y el Admin.
   - Cada familia dice por qué está: «Alerta: sobreventa», «Sensible», «Clase A» o «Clase B». No lleva montos.
   - Con un botón, «Crear los cíclicos de hoy», nacen las tareas por asignar, de hasta 6 familias cada una («Cíclicos del
     día 10/12 · 1 de 2»).
   - Después se asignan con lo de 4.7.
   - Si ya se crearon, el botón lo dice y no crea otras.
5. **La puerta del WMS lee la lista del archivo que publicó el cierre, no la que manda la página.** Es lo mismo que decidió
   la dirección el 07/12: «el cierre publica quién puede qué».
6. **Medirlo (después):** cuántas familias se propusieron y cuántas se contaron, por edificio y por semana. Va en el
   semanal o en M4.

**Cuánto sale al día, en régimen:** unas 7 familias por edificio (2 A, 1 B y 4 sensibles; muchos sensibles son A).
Además están las alertas de hoy: 30 en SEDE, 23 en el 203 y 5 en el 202. Con un tope de 12, las de SEDE se ponen al día en
una semana.

### Cuánto trabajo es

- **El cierre:** armar la lista y publicarla, con su banco. Va en vivo, con `.nuevo`.
- **El WMS:** una puerta, la caja de «Mis tareas» y sus pruebas. Es una subida, la 155, después de la 154.

### Las preguntas para quien opera

1. **¿Qué entra en la lista?**
   - a) Las alertas, los sensibles cada semana, los A cada mes y los B cada 3 meses. *(mi recomendación)*
   - b) Lo mismo sin los B, como en la maqueta.
   - c) Solo las alertas y los A.
2. **¿Cuántas familias por edificio al día, como tope?**
   - a) 12. Hoy, el día que se cuenta, salen unas 10. *(mi recomendación)*
   - b) 20, como preguntaba la maqueta.
   - c) Sin tope.
3. **¿Cómo nacen las tareas?**
   - a) Con el botón «Crear los cíclicos de hoy». Nacen por asignar, de hasta 6 familias cada una. *(mi recomendación)*
   - b) El WMS las crea solo a las 7:00 a. m.
   - c) Solo la lista. El Asistente las crea a mano en «Conteo Cíclico».
4. **¿Y si un día no se cuenta?**
   - a) Vuelve mañana, arriba. La tarea sin hacer ya cuenta como incumplida cuando se cancela a las 120 horas.
     *(mi recomendación)*
   - b) Además, encender la R27 de cobertura: una familia A sin contar en 4 semanas abre un caso para Inventario.
   - c) Nada: cada día la lista se arma de cero.

### Decidido por quien opera el 09/12/2026: «a, a, a, a»

1. **Qué entra:** las alertas, los sensibles cada semana, los A cada mes y los B cada 3 meses.
2. **Tope:** 12 familias por edificio al día. Las alertas van primero.
3. **Cómo nacen:** con el botón «Crear los cíclicos de hoy», por asignar, de hasta 6 familias cada una.
4. **Si un día no se cuenta:** vuelve mañana, arriba. La R27 de cobertura no se enciende.

Se programa cuando quien opera diga «programa». Va en la 155, después de la 154.

## 4.8 · Programada el 09/12/2026 (la 155; el cierre, en vivo desde las 11:25)

Con el «a, a, a, a» de quien opera. El cierre ya arma la lista; el WMS la enseña cuando suba la 155.

### En el cierre (en vivo)

- **`m2_ciclicos.py`** arma la lista y **`banco_m2_ciclicos.py`** la prueba. Corre dentro de `mando_extra.armar` y va en
  `centro_mando.json` como la parte «ciclicos». No es una hoja nueva del WMS.
- **Qué entra, en este orden, por edificio:**
  1. las alertas abiertas, de la más vieja a la más nueva;
  2. los sensibles sin contar en 7 días (primero los que nunca se contaron);
  3. los A sin contar en 30 días;
  4. los B sin contar en 90 días.

  En 3 y 4 va primero lo de más venta. La lista publicada lleva hasta 30 por edificio; el WMS toma las primeras 12 que
  no estén ya en una tarea suya.
- **Se fija una vez al día.** La guarda la primera publicación de verdad después de las 6:00 a. m., en
  `logs/ciclicos_del_dia.json`. Las vueltas que siguen ese día la repiten igual. Los bancos y `mando.py --salida` o
  `--mostrar` la arman sin guardarla: así una prueba no deja fija la lista del día.
- La lista tarda 0.24 s y pesa unos 14 KB. La del 09/12: el 101 con 9 alertas y 3 sensibles, el 202 con 4 y 8, el 203
  con 6 y 6.

### En el WMS (la 155)

- **`Controller_Ciclicos.js`**, dos puertas nuevas:
  - `ciclicosDelDia(token, almacen)` enseña la lista;
  - `crearCiclicosDelDia(token, almacen)` crea las tareas.

  Las públicas pasan de 136 a 138.
- **Quién la ve:** los niveles 2 a 5 y el Admin, en sus almacenes. El Admin sin almacén ve los tres edificios.
- **La puerta lee la lista de su propia hoja** (`WMS_Mando_Extra`, la llave «ciclicos»), nunca la que manda la página. Si
  la lista no es la de hoy, no enseña ni crea nada.
- **Las tareas:**
  - nacen por asignar, con el nombre «Cíclicos del día dd/mm/aaaa · k de n» y el número `CIC-aaaammdd-hhmmss-D1…`;
  - el nombre y la unidad de cada producto se toman del SIC en una sola consulta; si el SIC no contesta, no se crea nada;
  - todo se escribe dentro del candado, y dentro del candado se vuelve a mirar si alguien ya las creó;
  - cada tarea deja su fila «creacion» en la auditoría;
  - sale un solo correo al almacén por todas.
- **La caja de «Mis tareas»** dice cuántos productos y por qué, trae «Ver la lista» cerrada y el botón. Después de crear,
  dice «ya están creados, N tareas». Sin la lista de hoy, lo dice en una línea. No lleva montos.

### Lo que decidí yo (dímelo si alguno no va)

1. **Alertas que entran:** sobreventa, saldo negativo, saldo con decimales y existencia descuadrada. Las demás reglas no
   piden contar el estante.
2. **Una alerta que ya se contó** después de detectarse no entra: el conteo ya la está atendiendo.
3. **Los conteos de recepción no cuentan como «contado»:** cuentan lo que llegó, no el estante.
4. **Un producto que está en una tarea abierta no entra,** sea cíclico o recuento. Lo que está en una recepción abierta
   sí entra.
5. **No hay ventana de «¿seguro?»** antes de crear: el botón solo funciona una vez al día por almacén.
6. **En el clon, la lista sale de los conteos del original** (el cierre lee el original). Un producto contado hoy en el
   clon puede volver mañana. En el original eso no pasa.

### Las pruebas

- `pruebas_wms/ciclicos_dia.test.js`: 8 pruebas, y las 8 fallan con el código de la 154.
- `pruebas_wms/manual/ciclicos_local.js`: la página en Edge, 16 comprobaciones.
- Las dos van en `antes_de_subir.js`, con `banco_m2_ciclicos.py`.
- La suite completa: 571 de 571.
- La prueba de 5 minutos: `planificacion/fase-0/version-155-mirar-en-el-clon.md`.
- Para volver atrás: `volver-la-v40-a-la-154.md`.

