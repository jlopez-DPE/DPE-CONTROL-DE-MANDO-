# Centro de Mando · M2 «Actuar» — plan corto

**Fecha:** 01/12/2026. **Contesta:** el encargo de la dirección de ese día (`prompt-centro-mando-m2.md`).

**Sin programar.** Todo lo de aquí salió de leer el código, la base del cierre y el SIC. Las personas van por su función
o su número de usuario. Programo cuando tenga visto bueno.

## Resumen

- **Cuatro bloques,** en el orden propuesto por la dirección. Los tres primeros son de servidor y de cierre: pueden
  empezar cuando quien prueba termine las pruebas de E y F. El cuarto, las pantallas, espera a que el Monitor cargue al
  abrirlo.
- **El ajuste en dos pasos ya existe en el WMS:** «Cerrar con ajuste» y, después, la referencia del SIC. M2 mete las
  firmas en medio. No se duplica nada (punto 3).
- **El buzón del bot no sirve como está:** hoy es una lista dentro de n8n, solo lleva el toque «Revisado» y está
  apagado. Propongo que el buzón sea una hoja del WMS (punto 4).
- **La medición cambia la pregunta de la segunda firma** (punto 6):
  - Los gerentes de sucursal no crean ni aprueban nada de inventario en el SIC. Tres de cuatro no dejan ningún rastro.
  - **70 de los 72 ajustes de tres meses los creó una sola persona:** el auditor de inventario (usuario 2).
  - En el 202, **59 de 72 renglones ajustados vienen de conteos del propio Encargado de Almacén.**

## 1. Los bloques, en orden

### Bloque 1 · La tabla y la configuración

**Qué nace:**

- `WMS_Mando_Areas`: una fila por área y almacén, con el dueño y el seguimiento, por número de usuario.
- `WMS_Mando_Config`: una fila por almacén: nivel 4, nivel 5 (puede ir vacío), quién pone la segunda firma y desde qué
  monto.
- En «Repartir» (solo los usuarios 1 y 2): ver y cambiar las dos tablas.

**Qué toca de lo que existe:**

| Dónde | Qué |
|---|---|
| `Controller_Mando.js` | Funciones nuevas del Admin: leer las tablas y guardar una celda. Cada una con `_sesion_`, candado corto y su fila en `WMS_Auditoria` |
| `Controller_Mando.js` | Los tres avisos que no bloquean: dueño de nivel 1 o 2, alguien dos veces en una escalera, segunda firma igual al Encargado |
| `extraer_wms.py` (cierre) | Las dos hojas se declaran en el mismo cambio en que nacen: el cierre las necesita para poner dueño |
| `aud.regla` (cierre) | El área nueva «Saldos» (abajo) |
| `mando.py` (cierre) | Cada caso sale con su dueño, su seguimiento y su nivel. Hoy todos salen «nivel 3» fijo |
| `publicas.test.js` | Las funciones nuevas, clasificadas |

**Qué reglas del cierre son «Saldos»:** propongo tres, hoy en Inventario.

| Regla | Qué mira | Abiertos hoy |
|---|---|---|
| R08 | Saldo negativo al corte | 9 |
| R09 | Fracción imposible | 5 |
| R14 | Decimales residuales | 0 |

- **R13 («Saldo guardado descuadrado», 67 abiertos) no entra:** hoy es de Sistemas, y habla de que la existencia
  guardada no cuadra con el kárdex. Va como pregunta.
- Lo demás de Inventario se queda con el Encargado de Almacén: R01, R03, R10, R11, R12 y R15.

**El contenido inicial:** sale de la lista que confirme la dirección. La medición trae una ayuda: la ficha de empleado
del SIC dice el puesto (punto 6).

**Prueba de 5 minutos:** como Admin, poner un dueño y una segunda firma; ver los tres avisos con datos hechos para eso;
ver las filas en `WMS_Auditoria`; como alguien que no es Admin, la consola dice que lo rechazó.

### Bloque 2 · El buzón y los eventos en el cierre

**Qué nace:**

- `WMS_Mando_Buzon`: cada acción es una fila que solo se agrega. Lleva su número, quién, cuándo, el caso, la acción y
  sus datos.
- Las funciones que reciben cada acción: recontar, justificar, ajustar, visto bueno, firmar, devolver, ajustado en el
  SIC, tomar, investigar y sus dos finales.
- En el cierre: leer el buzón, comprobar cada acción, escribir el evento en la historia del caso y publicar la respuesta.

**Qué toca de lo que existe:**

| Dónde | Qué |
|---|---|
| `Controller_Mando.js` | Una función pública por acción. El servidor rechaza de entrada lo que no puede ser: quien contó no recuenta ni firma, el Coordinador no firma |
| `Controller_Inventario.js` | «Recontar» usa la tarea de recuento de hoy. «Ajustado en el SIC» usa la referencia del SIC del conteo (punto 3) |
| `Controller_Exportador.js` | Un archivo chico, solo con las hojas del Centro de mando, que sale a Drive en cuanto hay una acción |
| `extraer_wms.py` y `cargar.py` | Leer ese archivo en cada vuelta |
| `reglas.py` | Los eventos nuevos en `aud.hallazgo_evento`: visto bueno, firma, recontar, justificar, devolver, subió. La firma ya la respeta la revaloración |
| `mando.py` | Publicar, por acción, si entró o por qué se rechazó |

**Lo que propongo y no estaba pedido:** que lo hecho en el clon quede marcado como prueba (punto 5).

**Prueba de 5 minutos:** en un caso, pedir un recuento a quien contó (debe rechazarlo) y a otra persona (debe decir
«Enviado»); esperar la revisión; ver la fila confirmada, la fila en `WMS_Auditoria` y el evento en la historia del caso.

### Bloque 3 · La escalera y los plazos

**Qué nace:** el cierre mueve solo los casos vencidos. Dueño (7 días hábiles) → nivel 4 (3) → nivel 5, si hay (3) →
se queda marcado y la Directiva se entera. Cada firma, 2. La tanda del rezago, 20.

**Qué toca de lo que existe:**

| Dónde | Qué |
|---|---|
| `mando.py` | Ya calcula el plazo, lo vencido y el rezago en días hábiles. Falta el nivel de cada caso, que hoy es fijo |
| `reglas.py` | El evento «subió» y las acciones del Coordinador y del nivel 5: devolver con plazo nuevo, tomarlo, investigar |
| `ctl.parametro` | Los plazos, como parámetros. `mando.fecha_arranque` está vacía: sin ella no hay tanda del rezago |
| El escalamiento de antes | El cierre tiene otro, por horas (24, 48 y 72), con 1,614 eventos «escala». Hay que decir si se apaga |

**Prueba de 5 minutos:** con un caso preparado para vencer, ver que sube al nivel 4, que «Devolver con plazo nuevo» lo
regresa al dueño con 3 días, y que un almacén sin nivel 5 se lo salta.

### Bloque 4 · Las pantallas

**Qué nace:** las secciones de M2 en las portadas de M1, según el punto 4 del encargo.

**Qué toca de lo que existe:**

| Dónde | Qué |
|---|---|
| `Index.html` y `Main.js` | Solo el cargador: pide sesión y sirve una lista fija de archivos. Es el mismo del Monitor |
| `JS_Mando.html` y `View_Mando.html` | Pasan a cargarse al abrirlos. Ganan «Esperan tu visto bueno», «Esperan tu firma», los botones y «Repartir» completo |
| `pagina.test.js` | La página principal solo puede crecer lo que pesa el cargador |
| `recorrido.js` y `mando_local.js` | Recorren las portadas nuevas, también a 390 px |

**Lo que cambia de M1:** el cuadro «Quién firma qué», la portada de la Directiva sin «Esperan tu decisión», y los
«esperan a la Directiva».

**Prueba de 5 minutos:** el caso de punta a punta del punto 9 del encargo, en el clon.

**Plan detallado (07/12/2026, sin programar):** `m2-bloque4-plan.md`.

**Entre bloques,** como está decidido: D, G, H, C9 y C11 de la Fase 0.

## 2. Las dos propuestas de la dirección

| Propuesta | Mi respuesta |
|---|---|
| La justificación la aprueba el Coordinador de Operaciones; si justifica él, el Admin | **De acuerdo.** Un cuidado: el usuario 2 es Admin, dueño de Sistemas y quien hoy hace los ajustes en el SIC. Si además fuera el Coordinador, aprobaría sus propias justificaciones. Depende de la lista de nombres |
| El ajuste va en dos pasos; si el WMS ya tiene uno así, usarlo | **De acuerdo, y ya existe** (punto 3) |

## 3. Cómo encaja el ajuste con lo que el WMS ya hace

**Hoy, al finalizar un conteo con diferencias, el WMS da dos salidas:**

1. **«Cerrar con recuento»:** crea una tarea de recuento con los renglones que no cuadraron.
2. **«Cerrar con ajuste»:** el conteo queda «Cerrado con Ajuste», con su motivo. Después alguien escribe la
   **referencia del SIC** (el número del documento) en ese conteo.

Las dos quedan anotadas en `WMS_Auditoria` desde el bloque E. Nadie firma nada en medio.

**El cierre ya mira eso:** la regla R12 abre un caso cuando un conteo «Cerrado con Ajuste» tiene una diferencia que no
se ve en el SIC.

**Con M2:**

| Paso de M2 | En el WMS es… | Qué cambia |
|---|---|---|
| «Recontar» | La tarea de recuento de hoy | El dueño elige a quién. El servidor rechaza a quien contó |
| «Ajustar» | «Cerrar con ajuste» de hoy | Deja de ser el final: pide el visto bueno y, si toca, la segunda firma |
| Visto bueno y segunda firma | No existen | Nuevos. Son eventos del caso |
| «Ajustado en el SIC» | La referencia del SIC del conteo | Solo se puede escribir con las firmas completas. El número vive en un solo sitio: el conteo |

- **No se duplica el número del documento:** el caso lo lee del conteo y el buzón se lo lleva al cierre para comprobarlo.
- **La pantalla del conteo queda con el mismo candado:** sin firmas, tampoco ahí se escribe la referencia.
- **Un caso que no viene de un conteo** (saldos, un ajuste que no se puede auditar) no tiene conteo donde guardar el
  número: va en la fila del buzón.

## 4. El buzón

**Qué es hoy:**

- Una lista guardada dentro del flujo de n8n del bot de auditoría.
- Solo lleva una cosa: el toque del botón «Revisado» de un mensaje de Telegram.
- La PC la recoge en cada vuelta del cierre y la vacía.
- **Está apagado:** el bot no está encendido y en la base no hay ni un mensaje ni un «revisado».

**Por qué no lo usaría para el WMS:** haría depender cada acción de n8n, que hoy no está instalado para esto, y el WMS
tendría que guardar otra clave.

**Lo que propongo:** el buzón es una hoja del WMS, `WMS_Mando_Buzon`.

- La acción se escribe ahí con `_sesion_`, candado y su fila en `WMS_Auditoria`.
- En ese momento sale a Drive un archivo chico con las hojas del Centro de mando.
- El cierre lo lee en su vuelta, igual que lee hoy la copia del WMS.
- La respuesta vuelve por el archivo que el cierre ya publica.

**Cuánto tarda una acción en confirmarse:**

| Tramo | Cuánto |
|---|---|
| De la acción al archivo en Drive | Segundos |
| Hasta la vuelta siguiente del cierre | De 0 a 30 minutos. Corre cada media hora |
| La vuelta | Unos 2 minutos |
| Hasta que el WMS ve lo publicado | De 0 a 5 minutos. Lo mira cada 5 |

- **En total: de 5 a 40 minutos** con la PC del cierre encendida.
- Con la PC apagada, la acción espera en la hoja. La fila sigue diciendo «Enviado» y M1 ya avisa que el dato es viejo.
- La primera vuelta de la mañana puede no ver Drive todavía: hoy pasó a las 10:00 a. m. y se arregló sola a las 10:30.

**Si el cierre la rechaza:**

- La fila dice por qué: no le tocaba a esa persona, el caso ya no estaba en ese estado, quien contó quiso firmar, el
  documento del SIC no es de ese producto, de ese almacén o de esa cantidad.
- El caso se queda como estaba.
- La acción rechazada no se borra: queda en el buzón y en la historia.

**Una acción no entra dos veces:** cada una lleva su número, y el cierre anota cuáles ya tomó.

## 5. Lo hecho en el clon, ¿es de verdad?

**El problema:** los casos que enseña el clon son los de verdad, porque el cierre los calcula con el WMS original y el
SIC. Si una prueba en el clon «justifica» un caso, ese caso saldría de los reportes de gerencia.

**Lo que propongo:**

- Todo lo que llega del clon se guarda marcado como prueba.
- El dueño, las firmas y los estados de M2 viven en su propia capa, aparte del estado del caso que usan los reportes.
- Los reportes de gerencia no leen esa capa hasta que la dirección lo encienda, el día del original.
- La prueba de punta a punta se puede hacer igual: «Ajustado en el SIC» se comprueba contra un documento que ya existe.

## 6. La medición para la segunda firma

Tres meses: del 01/09 al 30/11/2026. Solo lectura. El 101 va junto con el 102.

**Cómo se hizo:**

- El puesto de cada quien sale de su ficha de empleado del SIC. De la ficha solo se leyó número, sucursal, nombre,
  puesto y si está activa.
- Lo que cada quien hace en el SIC sale del rastro del SIC, que anota quién crea y quién modifica cada documento.
- **El cruce entre una persona y su usuario del SIC es por nombre, y puede fallar.** En el SIC el enlace entre usuario y
  ficha casi no se mantiene.
- **El rastro no tiene «aprobar»:** solo crear y modificar.
- **El WMS original no guarda qué pantalla abre cada quien.** Se ven los conteos a su nombre y las recepciones que
  registró.

### 6.1 Qué hace cada gerente de sucursal

En el SIC no existe el puesto «Encargado de Sucursal». Los que hay son gerentes.

| Quién, por su ficha | Usuario del WMS | En el SIC, tres meses | En el WMS, tres meses |
|---|---|---|---|
| Gerente administrativo del 202 | A11 (todas las pantallas) | Nada: su usuario no deja rastro | Nada: ni conteos ni recepciones |
| Gerente general del 203 | 2034 (todas las pantallas) | No se le reconoce usuario | 6 conteos a su nombre (5 cerrados con ajuste) y 1 recepción |
| Gerente administrativo del 101 | 5 (rol Compras: Dashboard, Monitor y Logística) | 192 renglones de rastro, todos de compras, recepciones y pedidos (abajo) | Nada |
| Gerente general del 101 | 10 (solo Dashboard y Monitor) | Nada: tres usuarios posibles, ninguno con rastro | Nada |

**Lo que crea o modifica el gerente administrativo del 101:**

| Documento | Septiembre | Octubre | Noviembre |
|---|---|---|---|
| Órdenes de compra, creadas | 18 | 22 | 11 |
| Órdenes de compra, modificadas | 3 | 0 | 7 |
| Recepciones de mercancía, creadas | 21 | 1 | 0 |
| Recepciones de mercancía, modificadas | 21 | 1 | 0 |
| Movimientos de inventario, creados | 22 | 1 | 0 |
| Pre-empaques de pedidos, creados | 4 | 16 | 11 |
| Pedidos, creados | 4 | 0 | 1 |
| Pedidos, modificados | 0 | 16 | 10 |
| Devolución a proveedor | 1 | 0 | 0 |

- Lo que más abre: pedidos, el panel de pedidos, reportes de ventas y la orden de compra.
- **Ninguno de los cuatro crea ajustes, anulaciones ni notas de crédito con su usuario.**

**Quién crea hoy los ajustes en el SIC** (los 72 documentos de ajuste manual de esos tres meses):

| Almacén | El auditor de inventario (usuario 2) | Un contador auxiliar (usuario 32) |
|---|---|---|
| 101 | 36 | 0 |
| 202 | 14 | 0 |
| 203 | 20 | 2 |

**Los Encargados de Almacén tampoco:** el del 101 y el del 203 no dejan rastro en el SIC; el del 202 solo hace
requisiciones; el del 102 confirma la carga de los pedidos.

### 6.2 Cuántos ajustes pasan de RD$ 5,000 y de RD$ 25,000

Por documento de ajuste manual del SIC. El monto, como lo lleva el cierre.

| Almacén | Mes | Ajustes | Más de RD$ 5,000 | Más de RD$ 25,000 |
|---|---|---|---|---|
| 101 | Septiembre | 18 | 10 | 5 |
| 101 | Octubre | 9 | 0 | 0 |
| 101 | Noviembre | 9 | 0 | 0 |
| 202 | Septiembre | 4 | 3 | 0 |
| 202 | Octubre | 2 | 2 | 1 |
| 202 | Noviembre | 8 | 1 | 0 |
| 203 | Septiembre | 15 | 4 | 0 |
| 203 | Octubre | 5 | 1 | 0 |
| 203 | Noviembre | 2 | 0 | 0 |

Al mes, en promedio: con RD$ 5,000 → 101: 3.3, 202: 2.0, 203: 1.7. Con RD$ 25,000 → 1.7, 0.3 y 0.

### 6.3 Cuántos vienen de un conteo del propio Encargado de Almacén

Renglones con diferencia de conteos «Cerrado con Ajuste», por quién tenía el conteo. Valorados al costo guardado en el
conteo. Son 210 renglones.

| Almacén | Quién tenía el conteo | Renglones | Más de RD$ 5,000 | Más de RD$ 25,000 |
|---|---|---|---|---|
| 101 | El encargado de almacén del 102 (usuario 7) | 21 | 3 | 1 |
| 101 | El auditor de inventario (usuario 2) | 16 | 1 | 0 |
| 101 | El encargado de almacén del 101 (usuario 6) | 0 | 0 | 0 |
| 202 | **El encargado de almacén (usuario 2021)** | **59** | 15 | 8 |
| 202 | El auditor de inventario (usuario 2) | 13 | 8 | 3 |
| 203 | El auditor de inventario (usuario 2) | 72 | 3 | 0 |
| 203 | Un contador auxiliar (usuario 32) | 23 | 0 | 0 |
| 203 | El gerente general (usuario 2034) | 6 | 0 | 0 |
| 203 | El encargado de almacén (usuario 2031) | 0 | 0 | 0 |

**Lo que le llegaría a la segunda firma con las dos reglas juntas** (pasa de RD$ 5,000, o el Encargado contó):

| Almacén | Renglones en tres meses | Al mes |
|---|---|---|
| 101 | 22 de 37 | 7 |
| 202 | 67 de 72 | 22 |
| 203 | 3 de 101 | 1 |

- **En el 202 casi todo iría a la segunda firma,** porque el Encargado es quien cuenta.
- En el 101 la cuenta supone que el usuario 7 es «el Encargado» del edificio.
- **El auditor de inventario contó 101 de los 210 renglones** y además crea los ajustes en el SIC.

### 6.4 Lo que la ficha dice de la lista de responsables

| Función | 101 (con el 102) | 202 | 203 |
|---|---|---|---|
| Encargado de Almacén (puesto en la ficha) | Usuario 6 (DPE, 101) y usuario 7 (Optimar, 102) | Usuario 2021 | Usuario 2031 |
| Compras (rol en el WMS) | Usuario A6: su ficha dice vendedor | Usuario 2023: su ficha dice caja y facturación | Usuario 60: su ficha dice analista contable |
| Gerente de la sucursal | Usuarios 5 y 10 | Usuario A11 | Usuario 2034 |

- **El edificio del 101 tiene dos encargados de almacén,** uno por empresa. El que cuenta y recibe es el usuario 7.
- En el 202 y en el 203 hay puestos de «caja y facturación». Solo a uno se le reconoce usuario del WMS, y es el de
  Compras del 202.
- En Optimar (102) figuran como gerente general los usuarios 1 y A2.
- Los usuarios 2022 y 2032 (rol Almacén) no aparecen en las fichas por su nombre. Tampoco los usuarios 9, 256 y A15.
- No hay ningún puesto que diga Coordinador.

## 7. Preguntas abiertas

1. ¿Quién registra «Ajustado en el SIC»? Hoy los ajustes los crea el auditor de inventario, no los Encargados de Almacén.
2. ¿Quién pone la segunda firma, si los gerentes de sucursal no usan el SIC y casi no usan el WMS?
3. Si quien pone la segunda firma contó la línea (pasa en el 203), ¿quién firma por él?
4. ¿Se mantiene «si el Encargado contó, va a segunda firma» en el 202, donde serían unos 22 renglones al mes?
5. En el edificio del 101, ¿quién es el dueño: el usuario 6, el usuario 7 o los dos?
6. ¿El auditor de inventario puede seguir contando y haciendo él mismo el ajuste en el SIC de lo que contó?
7. ¿El buzón es una hoja del WMS, como propongo, o el de n8n del bot?
8. ¿Lo hecho en el clon se guarda como prueba, fuera de los reportes de gerencia?
9. ¿«Saldos» son R08, R09 y R14? ¿Y R13, que hoy es de Sistemas?
10. ¿El visto bueno también congela el valor del caso, o solo la segunda firma?
11. Los casos que esperan una decisión de política (las 16 compras del 202): ¿quién decide ahora?
12. ¿Se apaga el escalamiento por horas que el cierre tiene de antes?
13. ¿Cuándo arranca la tanda del rezago? Sin fecha de arranque no hay tanda.
14. ¿Quiénes son el Coordinador de Operaciones, el nivel 5 y el responsable de Facturación de cada sucursal?

## Decidido por la dirección el 01/12/2026 (respuestas a este plan)

**Visto bueno al plan y a sus cuatro bloques,** con esto. Manda sobre lo de arriba donde no coincida.

**Decisiones:**

| # | Decisión |
|---|---|
| 1 | **Buzón:** `WMS_Mando_Buzon`. El archivo a Drive no sale con cada acción: lo saca cada 5 minutos el disparador que ya carga lo publicado, si hay filas nuevas. Misma carpeta y mismo acceso que `centro_mando.json` |
| 2 | **Lo hecho en el clon se guarda como prueba,** en su propia capa. Los reportes de gerencia no la leen hasta el día del original. El origen (clon u original) lo pone el servidor, no la página |
| 3 | **«Saldos» = R08, R09 y R14.** R13 se queda en Sistemas |
| 4 | **El valor del caso se congela con la última firma que necesita:** el visto bueno si basta con él; si no, la segunda firma |
| 5 | **Las 16 compras del 202:** una sola decisión, fuera de los botones. El Admin la registra como un evento |
| 6 | **El escalamiento por horas del cierre sigue igual** hasta el día del original. Ese día se cambia por la escalera nueva |
| 7 | **La tanda del rezago arranca el día del original.** En el clon, con una fecha de prueba dentro de la capa de prueba |
| 8 | **«Ajustado en el SIC» lo registra quien crea el documento en el SIC** (configurable por almacén), nunca quien contó esa línea |
| 9 | **La segunda firma tiene titular y alterno por almacén.** Si el titular contó la línea, firma el alterno |
| 10 | **En el 202 se mantiene:** si el Encargado contó, va a la segunda firma |

**Respuestas a las preguntas:**

- **Segunda firma y nivel 5:** el gerente de cada sucursal. En el 101 hay dos (usuarios 5 y 10) y en Optimar figuran el
  1 y el A2. Hay que proponer el titular y el alterno de cada almacén, junto con la lista de nombres. **El alterno nunca
  es el usuario 2.**
- **Coordinador de Operaciones: el usuario 2.** Audita y sigue creando los ajustes en el SIC. Renglón por renglón:
  - Lo que él contó no lo registra en el SIC (lo registra el usuario 32), no lo audita y no aprueba su justificación
    (va al usuario 1).
  - Nunca firma ajustes.
  - Solo registra en el SIC lo que ya tiene sus firmas, y el cierre comprueba producto, almacén y cantidad.
- **Regla nueva del cierre:** todo documento de ajuste manual del SIC que no corresponda a un caso con sus firmas
  completas abre un caso. Va al usuario 1, y la Directiva lo recibe como información. En el clon se prueba en la capa de
  prueba; con datos reales se enciende el día del original.
- **Cada cambio a la tabla de responsables o a la configuración queda guardado** para el resumen semanal de la Directiva
  (lo envía M3; M2 lo deja listo).
- **Edificio del 101: un dueño por empresa.** Usuario 6, lo del 101 (DPE); usuario 7, lo del 102 (Optimar). En pantalla
  siguen juntos.
- **Facturación de cada sucursal:** proponer los nombres con la lista (la ficha del SIC ayuda). Los confirma la dirección.

**Orden:** los bloques 1 a 3, cuando pasen las pruebas de E y F; el bloque 4, cuando el Monitor se cargue al abrirlo.
D, G, H, C9 y C11 de la Fase 0 van entre bloques.

### Lo que cambia en los bloques

- **Bloque 1:** la configuración por almacén gana tres cosas: el alterno de la segunda firma, quién registra «Ajustado
  en el SIC» y quién lo registra cuando contó el primero. El edificio del 101 lleva un dueño por empresa (el caso trae
  su empresa). Cada cambio de las dos tablas queda guardado para el resumen semanal.
- **Bloque 2:** el archivo del buzón lo saca el disparador de cada 5 minutos, no cada acción. Una acción tarda entonces
  entre 5 y 45 minutos en confirmarse. El origen de cada acción lo pone el servidor. Va la capa de prueba. El evento de
  «la decisión de las 16 compras» lo registra el Admin. La regla nueva del ajuste sin firmas.
- **Bloque 3:** la escalera nueva vive en la capa de prueba; el escalamiento por horas no se toca. El valor se congela
  con la última firma que el caso necesita. La tanda del rezago, con fecha de prueba.

### La propuesta de responsables, por número (01/12/2026)

La lista con nombres se entregó aparte a la dirección. Espera su confirmación.

| Área | 101 (DPE) | 102 (Optimar) | 202 | 203 | Seguimiento |
|---|---|---|---|---|---|
| Inventario, Almacén y Despacho | 6 | 7 | 2021 | 2031 | — |
| Saldos | 2 | 2 | 2 | 2 | — |
| Logística | A6 | A6 | 2023 | 60 | 2 |
| Sistemas | 2 | 2 | 2 | 2 | — |
| Facturación | Sin usuario del WMS | Sin proponer | Sin usuario del WMS | Sin usuario del WMS | 2 |

| Configuración | 101 (DPE) | 102 (Optimar) | 202 | 203 |
|---|---|---|---|---|
| Nivel 4 | 2 | 2 | 2 | 2 |
| Nivel 5 | 10 | A2 | A11 | 2034 |
| Segunda firma, titular | 10 | A2 | A11 | 2034 |
| Segunda firma, alterno | 5 | 1 | 10 | 10 |
| Desde | RD$ 5,000 | RD$ 5,000 | RD$ 5,000 | RD$ 5,000 |
| Registra «Ajustado en el SIC» | 2 | 2 | 2 | 2 |
| Registra lo que contó el usuario 2 | 32 | 32 | 32 | 32 |

- **Facturación:** quien hace las facturas de cada sucursal sale del SIC (del 01/09 al 30/11/2026: 1,567 en el 101,
  2,049 en el 202, 4,756 en el 203 y 39 en el 102). Tres de los cuatro propuestos no tienen usuario del WMS.
- **El usuario 2 queda dos veces en la escalera** de Sistemas y de Saldos: es el dueño y es el nivel 4. Propuesto: cuando
  el dueño es el nivel 4, el caso sube directo al nivel 5.
- **En el 101,** de titular va el gerente general y de alterno el gerente administrativo, porque este crea órdenes de
  compra y recepciones en el SIC.
- **Nadie tiene nivel en el original.** Los niveles los pone la dirección.

## Responsables confirmados por la dirección (01/12/2026)

Visto bueno a la propuesta, con cambios. **Reemplaza la tabla «por número» de arriba.** Las personas van solo por su
número; los nombres quedan en un archivo fuera del repositorio.

| Área | 101 (DPE) | 102 (Optimar) | 202 | 203 | Seguimiento |
|---|---|---|---|---|---|
| Inventario, Almacén y Despacho | 6 | 7 | 2021 | 2031 | — |
| Saldos | 2 | 2 | 2 | 2 | — |
| Logística | 5 y A6, por tipo de caso | 5 y A6, por tipo de caso | 2023 | 60 | 2 |
| Sistemas | 2 | 2 | 2 | 2 | — |
| Facturación | Un usuario nuevo | El mismo del 101 | Un usuario nuevo | Un usuario nuevo | 2 |

| Configuración | 101 (DPE) | 102 (Optimar) | 202 | 203 |
|---|---|---|---|---|
| Nivel 4 | 2 | 2 | 2 | 2 |
| Nivel 5 | 10 | A2 | A11 | 2034 |
| Segunda firma, titular | 10 | A2 | A11 | 2034 |
| Segunda firma, alterno | 1 | 1 | 10 | 10 |
| Desde | RD$ 5,000 | RD$ 5,000 | RD$ 5,000 | RD$ 5,000 |
| Registra «Ajustado en el SIC» | 2 | 2 | 2 | 2 |
| Su alterno (lo que contó el 2, o cuando no esté) | 32 | 32 | 32 | 32 |

**Lo que cambió respecto a la propuesta:**

- **Logística del 101 y del 102 tiene dos dueños:** los usuarios 5 y A6. Cada caso, uno solo (abajo, cómo).
- **El usuario 5 deja de ser alterno** de la segunda firma del 101, porque ahora es dueño de Logística. El alterno es el
  usuario 1.
- **Facturación:** tres personas, ninguna con usuario del WMS. La del 101 lleva también el 102.
- **Cuando el dueño es también el nivel 4, el caso vencido sube directo al nivel 5.** (Pasa con Saldos y Sistemas.)
- **El usuario 32 es también el alterno del usuario 2** para registrar en el SIC cuando él no esté.
- **La Directiva llega aparte.** No frena los bloques 1 a 3.

### Propuesta: cómo se reparte Logística del 101 y del 102 (espera confirmación)

**Quién hace cada cosa** (del 01/09 al 30/11/2026, sucursal 101; el cruce de cada persona con su usuario del SIC es por
nombre):

| Qué | Usuario A6 | Usuario 5 | Otros |
|---|---|---|---|
| Órdenes de compra creadas en el SIC | 37 | 35 | 0 |
| Entradas de compra creadas en el SIC | 86 | 22: 21 en septiembre, 1 en octubre y ninguna en noviembre | 3 |
| El cierre de Compras de una recepción en el WMS | Puede hacerlo | Puede hacerlo | El WMS no guarda quién lo hace |

- En el 102 (Optimar) hubo 5 entradas de compra en tres meses, de un usuario que no se reconoce en el WMS.
- Las recepciones físicas del WMS no las hace ninguno de los dos: las hacen los de almacén.

**Los casos de Logística abiertos hoy en el 101: 86.** En el 102, ninguno.

| Tipo de caso | Casos | Para quién | Por qué |
|---|---|---|---|
| Compra sin recepción en el WMS | 44 | **Usuario 5** | La entrada llegó al SIC sin pasar por la recepción. 40 de esas 44 entradas las registró el usuario A6: si fueran suyas, revisaría sus propias entradas |
| Compra registrada antes de llegar | 3 | **Usuario 5** | Lo mismo: es de cómo se registró la compra |
| Recepción que Logística no confirmó | 29 | **Usuario A6** | Para cerrarla hace falta la entrada del SIC, y desde octubre las registra casi todas el usuario A6 |
| Recepción cancelada con entrada en el SIC | 4 | **Usuario A6** | Hay una recepción del WMS de por medio |
| Recepción que no cuadra con la entrada del SIC | 2 | **Usuario A6** | Igual |
| Recepción sin entrada en el SIC | 2 | **Usuario A6** | Igual |
| Recepción sin la entrada que teclea Compras | 1 | **Usuario A6** | Igual |
| Recepción confirmada en cero | 1 | **Usuario A6** | Igual |

- **La regla, en una línea:** si el caso tiene una recepción del WMS, es del usuario A6; si es una compra que entró al
  SIC sin recepción (o antes de ella), es del usuario 5.
- Hoy quedarían 47 casos para el usuario 5 y 39 para el usuario A6.
- **La otra manera,** si la dirección la prefiere: que cada caso sea de quien registró la entrada en el SIC. Casi todo
  caería en el usuario A6 (44 de los 48 casos con entrada) y nadie más miraría sus entradas.

### Para el día del original: lo que hay que poner (lo pone la dirección)

**Niveles** (la columna «Nivel» de «Usuarios y roles»; hoy nadie tiene):

| Nivel | Usuarios |
|---|---|
| 3 · dueños | 6, 7, 2021 y 2031 (Encargados de Almacén); 5, A6, 2023 y 60 (Logística); los tres usuarios nuevos de Facturación |
| 4 · Coordinador de Operaciones | 2 |
| 5 · gerentes | 10, A2, A11 y 2034 |
| 6 · Directiva | Pendiente: llega aparte |

**Usuarios nuevos:** tres, para Facturación: uno para el 101 y el 102, uno para el 202 y uno para el 203. Con nivel 3 y
sus almacenes.

**El usuario 1** no lleva nivel: es Admin. Firma como alterno del 101 y del 102 porque la configuración lo dice.

**Las dos tablas** (`WMS_Mando_Areas` y la configuración por almacén): las llena el Admin en «Repartir» con lo de arriba.

**Antes de encender M2:** enseñar a firmar a los usuarios 10, A2, A11, 2034 y 1.

**Sigue de antes:** los 11 usuarios con rol ADMIN de más, y los dos inactivos.

### En el clon

- La dirección pidió que los niveles de esta tabla y los usuarios de prueba de Facturación los ponga yo.
- No puedo entrar al clon: lo que puedo hacer es dejar una función, solo del clon, que quien prueba corre una vez desde
  el menú del libro. Pone los niveles, crea los tres usuarios de prueba de Facturación y, cuando existan, llena las dos
  tablas con lo de arriba.
- Va con el bloque 1, que es el que crea esas tablas. Hasta entonces el clon no necesita los niveles nuevos.

## Decidido por la dirección el 01/12/2026 (respuestas a la versión de las 11:57)

| # | Decisión |
|---|---|
| 1 | **Reparto de Logística del 101 y del 102: visto bueno a la regla.** Caso con una recepción del WMS → usuario A6. Compra que entró al SIC sin recepción, o antes de ella → usuario 5. **Con un cambio: el caso nunca es de quien registró la entrada en el SIC.** Si la registró el usuario 5, el caso pasa al A6, y al revés |
| 2 | **La función solo del clon** (niveles, usuarios de prueba de Facturación y llenar las dos tablas): visto bueno, con el bloque 1. Con la guardia de menú. Comprueba que está en el clon y se niega a correr si no. No viaja en el paquete del original (anotado en `choques_fase0.md`). Deja su fila en `WMS_Auditoria` |
| 3 | **La Directiva sigue pendiente.** No frena los bloques 1 a 3 |

**Cómo queda el reparto con el cambio** (los 86 casos abiertos hoy en el 101):

| Tipo de caso | Casos | La regla | Quién registró la entrada | Queda con |
|---|---|---|---|---|
| Compra sin recepción en el WMS | 44 | Usuario 5 | El A6, 40; el usuario 2, 3; el usuario 5, 1 | Usuario 5: 43. **Usuario A6: 1** (la que registró el 5) |
| Compra registrada antes de llegar | 3 | Usuario 5 | No se sabe: el caso no trae la entrada | Usuario 5 |
| Recepción cancelada con entrada en el SIC | 4 | Usuario A6 | El A6, las 4 | **Usuario 5: 4** |
| Recepción que Logística no confirmó | 29 | Usuario A6 | Nadie: todavía no hay entrada | Usuario A6 |
| Recepción que no cuadra con la entrada del SIC | 2 | Usuario A6 | No se sabe: el caso no trae la entrada | Usuario A6, hasta saberlo |
| Recepción sin entrada en el SIC | 2 | Usuario A6 | Nadie | Usuario A6 |
| Recepción sin la entrada que teclea Compras | 1 | Usuario A6 | Nadie | Usuario A6 |
| Recepción confirmada en cero | 1 | Usuario A6 | Nadie | Usuario A6 |

- **Hoy quedarían 50 casos para el usuario 5 y 36 para el usuario A6.**
- **Lo que esto le pide al bloque 1:**
  - El cierre tiene que saber quién registró la entrada de cada caso. Sale del rastro del SIC, solo lectura.
  - Hace falta saber qué usuario del SIC es cada dueño. Hoy lo sé por nombre, y puede fallar: va una columna con el
    número del usuario del SIC de cada persona, por empresa, y la confirma la dirección.
  - Lo que propongo para esa columna, por el cruce de nombres: usuario 5 → el 20 de DPE; usuario A6 → el 10 de DPE y el
    10 de Optimar; usuario 2 → el 47 de DPE y el 22 de Optimar; usuario 32 → el 32 de DPE y el 23 de Optimar.
  - Un usuario de Optimar, el 27, no queda claro: su nombre de usuario parece del usuario 5 y su ficha es la del A6.
  - Si no se puede saber quién registró la entrada, el caso se queda con el de la regla.
- **La misma columna sirve para dos cosas más ya decididas:** que «Ajustado en el SIC» no lo registre quien contó, y la
  regla nueva del ajuste sin firmas.

**La función solo del clon, cómo queda:**

- Vive en `Setup_Clon.js` y su entrada de menú en `WMS_Setup.js`: los dos archivos existen solo en el clon y nunca
  viajan al original.
- Se corre una vez, desde el menú del libro. Si no viene del menú, no hace nada.
- Antes de tocar nada comprueba que el libro es el clon. Si no lo es, se niega y lo dice.
- Pone los niveles de la tabla confirmada, crea los tres usuarios de prueba de Facturación y llena `WMS_Mando_Areas` y
  la configuración por almacén.
- Deja una fila en `WMS_Auditoria` por cada cosa que cambia.
- Correrla dos veces no duplica nada.

## Decidido por la dirección el 01/12/2026 (respuestas a la versión de las 12:51)

| # | Decisión |
|---|---|
| 1 | **Reparto de Logística del 101 y del 102, con el cambio:** visto bueno, como quedó (hoy: 50 casos para el usuario 5 y 36 para el A6) |
| 2 | **Cruce WMS → SIC confirmado:** usuario 5 → el 20 de DPE. Usuario A6 → el 10 de DPE y el 10 de Optimar. Usuario 2 → el 47 de DPE y el 22 de Optimar. Usuario 32 → el 32 de DPE y el 23 de Optimar |
| 3 | **El usuario 27 del SIC de Optimar lo comparten los usuarios 5 y A6.** Mientras siga así: en la columna se marca como compartido por los dos; un caso cuya entrada la registró el 27 no puede ser de ninguno de los dos y va al usuario 2; si «Ajustado en el SIC» o un ajuste sin firmas viene del 27, el cierre lo trata como hecho por los dos. Cuando les den usuario propio, se actualiza la columna y el 27 queda como histórico |
| 4 | **«Repartir» avisa, sin bloquear,** cuando un usuario del SIC queda cruzado con más de una persona |
| 5 | **La lista de usuarios del SIC cuyo nombre de usuario no cuadra con su ficha,** de las dos empresas. Solo lectura. Fuera del repositorio |
| 6 | **La función solo del clon,** como quedó descrita: visto bueno |

**Lo que esto le pide al bloque 1:**

- La columna del usuario del SIC va por persona y por empresa, y **un usuario del SIC puede estar en más de una persona**
  (compartido). El día que deje de estarlo, la fila vieja queda con su fecha de fin: lo que registró antes se sigue
  leyendo como compartido.
- **Tres reglas del usuario compartido:**
  1. Un caso cuya entrada la registró un usuario compartido no es de ninguno de los que lo comparten: va al usuario 2.
  2. «Ajustado en el SIC» hecho por un usuario compartido cuenta como hecho por todos los que lo comparten. Así, si
     cualquiera de ellos contó la línea, el registro no vale.
  3. Un ajuste sin firmas que viene de un usuario compartido se le anota a todos ellos.
- Como el dueño de esos casos pasa a ser el usuario 2, que también es el nivel 4, si se vencen suben directo al nivel 5.
- **El cuarto aviso de «Repartir»** (los otros tres ya estaban): un usuario del SIC cruzado con más de una persona.

**La lista del punto 5** (entregada aparte el 01/12/2026; aquí, solo las cuentas):

| | DPE | Optimar |
|---|---|---|
| Usuarios del SIC | 72 (36 activos) | 37 (35 activos) |
| El nombre de usuario cuadra con su ficha | 2 | 3 |
| Apunta a la ficha de otra persona | 8 (7 activos) | 4 (4 activos) |
| Apunta a una ficha comodín | 56 (24 activos) | 17 (17 activos) |
| No apunta a ninguna ficha | 6 (3 activos) | 13 (11 activos) |

- En DPE, **57 usuarios apuntan a la misma ficha.** Entre ellos están tres de los cuatro del cruce confirmado (el 47, el
  10 y el 32): por la ficha no se puede saber quién es quién; el cruce vale porque lo confirmó la dirección.
- El usuario 27 de Optimar no registró nada en el SIC del 01/09 al 30/11/2026.
- La comparación es de letras entre el nombre de usuario y el nombre de la ficha: con un apodo puede decir «no cuadra»
  y estar bien.

## Bloque 1, hecho (02/12/2026)

**Dónde está:** programado y probado en esta PC; el lado del cierre, puesto desde las 11:48 a. m. El lado del WMS va al
clon sin publicar, y se publica con la autoprueba de la noche. Nada en el original. La prueba de 5 minutos para quien
prueba: `m2-bloque1-prueba-en-el-clon.md`.

**Qué quedó en el WMS:**

- **Tres hojas:** `WMS_Mando_Areas`, `WMS_Mando_Config` y `WMS_Mando_SIC`. Nacen con el primer dato que se guarda.
- **Dos puertas, solo para los usuarios 1 y 2:** `mandoTablas` (mirar) y `mandoTablaGuardar` (guardar una celda). Con
  sesión, candado, y una fila en `WMS_Auditoria` por cambio (quién, qué, cómo estaba y cómo quedó).
- **«Quién responde»,** en «Admin · Repartir»: cerrada; al abrirla pide las tablas. Un almacén a la vez. Cada campo se
  guarda al cambiarlo. Abajo, los cambios de los últimos 7 días (lo que M3 mandará a la Directiva).
- **Los cuatro avisos,** que no bloquean: dueño de nivel 1 o 2; alguien dos veces en una escalera; segunda firma igual
  al Encargado; un usuario del SIC cruzado con más de una persona.
- **El reloj de 5 minutos** deja `mando_wms.json` en la carpeta del Centro de mando cuando la tabla cambió.
- **«Repartir» dice quién es el dueño** de cada celda, por su número, y cuántos casos siguen sin dueño.
- **La función solo del clon** (`clonResponsablesDePrueba`, en `Setup_Clon.js`), como la describió la dirección.

**Qué quedó en el cierre:**

- `mando.py` le pone a cada caso su dueño, su seguimiento y su nivel, con la tabla de cada carpeta.
- Le pregunta al SIC quién registró cada entrada de compra (solo lectura, directo a la base, tope de 20 s) y guarda lo
  ya sabido: solo pregunta por lo nuevo.
- El área «Saldos»: R08, R09 y R14 (`sql/13_saldos.sql`, aplicado). R13 sigue en Sistemas.
- `extraer_wms.py` conoce las tres hojas: no tumban la carga de la copia de la noche.

**Las cifras de hoy** (casos del 02/12 al mediodía, con la tabla confirmada):

| | |
|---|---|
| Casos vivos con dueño | 316 de 317 (el que queda sin dueño no tiene almacén) |
| En espera de política, sin dueño | 17 |
| Logística del 101 y del 102 | 51 para el usuario 5 y 36 para el A6 (ayer: 50 y 36) |
| Cambiaron de dueño por quién registró la entrada | 5 |
| Entradas de las que el SIC dijo quién las registró | 73 de 73, en 1.1 s |

**Lo que decidí al programar y no estaba en el plan** (va en el informe a la dirección, para que lo confirme o lo cambie):

1. **Una tercera hoja, `WMS_Mando_SIC`:** el cruce WMS → SIC va por persona y por empresa, con fecha de fin. No cabía
   como columna de las otras dos.
2. **La tabla llega al cierre por `mando_wms.json`,** no por la copia de la noche: la copia sale una vez al día y es la
   del original; un dueño puesto a las 10 no puede esperar a mañana. Las tres hojas viajan en la copia igual (es su
   respaldo) y el cierre las ignora ahí.
3. **Cada carpeta lleva los dueños de su tabla:** la del clon no decide los del original.
4. **Todo es «de prueba» salvo donde la propiedad `MANDO_ORIGEN` diga `original`.** La pone una persona, una vez.
5. **Además de los cuatro avisos, cosas que sí se rechazan:**
   - Un usuario que no existe o está inactivo; un almacén o un área que no son; un monto que no es número; una fecha
     mal escrita.
   - **El nivel 4 del almacén como titular o alterno de la segunda firma** («el alterno nunca es el usuario 2»; el
     Coordinador «nunca firma ajustes»). Va por el nivel 4, no por el número 2: si el nivel 4 cambia, la regla lo sigue.
   - El alterno de la segunda firma igual al titular; el alterno de quien registra en el SIC igual al titular; los dos
     dueños de un área iguales.
   - **El aviso del dueño es más ancho** que el del plan (nivel 1 o 2): sale también si el dueño no tiene nivel (no ve
     el Centro de mando) o si ya no existe o está inactivo. Tampoco bloquea.
6. **Los tres usuarios de prueba de Facturación** se llaman FAC101, FAC202 y FAC203: sin clave (no pueden entrar),
   rol de almacén, nivel 3.
7. **Un usuario del SIC compartido manda el caso al nivel 4 del almacén.** La decisión dice «va al usuario 2»; hoy es lo
   mismo, y si el nivel 4 cambia, el caso lo sigue.
8. **Área con un solo dueño, y ese dueño registró la entrada:** el caso va al nivel 4 del almacén. No pasa hoy. La
   decisión solo hablaba del 5 y el A6.
9. **Lo que espera una política no tiene dueño.** Antes tampoco contaba como vencido ni como rezago.
10. **La empresa de un caso sale de su almacén:** el 102 es Optimar; los demás, DPE.
11. **«Saldos» cambia también los renglones cerrados** de R08, R09 y R14: uno que desaparece y vuelve se reabre con
    el área que tenía. Y el «negativo al contar» de la recepción del servicio (también es R08; hoy en pausa, sin
    ningún renglón) nacería en «Saldos».
    - **No toqué el reporte del día en PDF:** lleva su propia lista de áreas, del 06/10 («por confirmar»), y ahí
      estas tres reglas siguen como Inventario. Es pregunta a la dirección.
12. **El texto operativo de la R09 y de la R14,** que faltaba: «Saldo con decimales en un producto que no se
    fracciona» y «Ajuste de decimales que no es un residuo».
13. **Con la tabla confirmada salen solos dos de los cuatro avisos:** el usuario 2 está dos veces en la escalera (dueño
    de Saldos y Sistemas, y nivel 4), y el 27 de Optimar está cruzado con dos personas. Los dos son lo decidido.
14. **El usuario 2 queda con nivel 4:** al entrar cae en la portada del Coordinador y llega a «Quién responde» por
    «Admin · Repartir».

**Lo que no se hizo, y por qué:**

- **El usuario A2 y el 2034** van en la tabla confirmada. Si no existen en el libro del clon, la función lo dice y deja
  esos huecos: no crea personas que la dirección no nombró como de prueba.
- **Mover un caso de dueño, asignar en bloque y repartir la tanda del rezago:** son de los bloques siguientes.

**Cómo se prueba solo** (corre con `node pruebas_wms/antes_de_subir.js`):

- `mando.test.js`: las puertas, los avisos, los rechazos, el archivo del reloj y la función solo del clon.
- `mando_local.js`: la sección en la página, a 1440 y a 390 de ancho, como Admin y como alguien que no lo es.
- `banco_mando.py`, secciones 7 y 7b: el dueño de cada caso, con un SIC de mentira y con el de verdad.
- `manual/ida_y_vuelta.js`: el WMS deja la tabla, el cierre la lee, y el mismo WMS carga lo publicado.

## Bloque 2, el buzón: programado y sin juntar (02/12/2026)

**Dónde está:** en esta PC, en la rama `m2-buzon-wms` (commits `27aa4b6` y `606cb9a`; el motor y el buzón del cierre,
`b0e0276` y `b522f0d`, ya están en `login-wms` sin conectar). **No se junta ni sube hasta después del viernes 04/12:**
la subida del 03/12 no lo lleva. La capa `m2` (`sql/15_m2.sql`) no está aplicada en la base; se aplica al juntar.

**El camino de una acción:** la puerta `mandoAccion` deja una fila en `WMS_Mando_Buzon` → el reloj de 5 minutos deja
`mando_buzon.json` → en su vuelta, el cierre la toma, la decide (`m2.py`) y contesta en `centro_mando.json` → el WMS
escribe la respuesta en la fila y el paso de cada caso en `WMS_Alertas`. Detalle: `DICCIONARIO_DATOS.md`, sección 23.

**Lo que decidí al programar** (`m2.DECIDIDO`; para que la dirección lo confirme o lo cambie):

1. El Encargado de Almacén del visto bueno es el dueño del área Inventario de ese almacén (en el 101 y el 102, el de su
   empresa).
2. El visto bueno del Encargado que contó la línea vale, pero el ajuste pasa a la segunda firma, en todos los almacenes
   (la decisión del 01/12 hablaba del 202).
3. «Quién contó la línea» son los asignados a los conteos del caso y a todos sus recuentos.
4. Devolver deja el caso «abierto» con el dueño y borra quién justificó.
5. Investigar, causa encontrada y pérdida confirmada: solo el Coordinador del almacén. «Tomarlo» y «devolver con plazo»
   van con la escalera (bloque 3).
6. Una acción sobre un caso que ya no está abierto, que espera política o que M2 ya terminó, no entra, y dice por qué.
7. «Ajustado en el SIC» no entra sin mirar el documento en el SIC.
8. El documento se compara como la R12: producto y edificio, con su margen, y de una clase de ajuste. Si la revisión
   todavía no lo ve, espera; a las 24 horas sin aparecer, no entra.
9. Las acciones se deciden en el orden en que la gente las hizo, no en el que llegan al cierre.
10. Un almacén sin su propio tope de segunda firma usa el primero del cierre (RD$ 5,000).
11. Una vuelta de M2 que falla no deja nada a medias, y el Centro de mando se publica igual, diciéndolo.
12. El valor congelado viaja como «monto»: a los niveles 1 a 3 no les llega.

## Bloque 2, junto y con su prueba sola (07/12/2026)

- **Junto:** la rama del buzón se juntó con lo de la 144 a la 146 (`d51b115`) y `login-wms` quedó ahí.
- **La capa:** `sql/15_m2.sql` se aplicó en la base el 07/12 a las 9:16 a. m., entre dos pulsos: esquema `m2` con
  `m2.accion`, `m2.caso` y `m2.evento`.
- **La prueba de 5 minutos es la autoprueba M** (con visto bueno de la dirección el 07/12: «dale, haz la autoprueba M»).
  Corre sola en el clon, con PRB1, y es ligera: corre también de día.
  - **Ida:**
    - Sin sesión, o sin portada, la puerta no deja pasar.
    - Una acción que no existe, un recuento sin a quién, un caso que no está en la revisión y un caso de otro almacén
      no entran y no dejan nada.
    - Un recuento de PRB1 a PRB2 deja una fila en `WMS_Mando_Buzon`. Lleva el usuario de la sesión y no el que manda la
      página, y solo el dato que lleva un recuento. Deja también su fila en `WMS_Auditoria`.
    - `mando_buzon.json` sale con origen «prueba».
  - **Vuelta:** se ve en la corrida siguiente de la M, después de una vuelta del cierre. Para pedirla:
    `node pruebas_wms/autoprueba.js pedir M`.
    - PRB1 no es dueño de ningún caso, así que el cierre tiene que rechazar su pedido y escribir el porqué en la fila.
    - Si lo aceptara, es MAL. Si una revisión cargada 15 minutos después de la acción no la contestó, también es MAL.
    - Mientras no se ve una respuesta con el código nuevo, la M deja un «sin dato». Con «sin dato» en código que
      cambió no se publica.
  - **Lo que no prueba:** que el cierre rechace el recuento pedido a quien contó la línea. Para eso habría que entrar
    como el dueño de un caso, que es una persona, y la autoprueba solo entra como PRB1 a PRB3. Eso lo prueba esta PC
    (`cierre_semanal/banco_m2_buzon.py`).
  - **Para pasar la puerta,** PRB1 lleva nivel 3 solo en su sesión de prueba, que dura 2 minutos. La hoja de usuarios
    no se toca.
  - **Como mucho 3 acciones de la M esperan respuesta.** Con la PC apagada no se acumulan filas.

## Bloque 2, lo que falta: propuesta (02/12/2026, 6:30 p. m.; sin programar)

Dos piezas que el plan pone en el bloque 2 y no están hechas. Las dos piden decisiones.

### La regla del ajuste sin firmas

Lo decidido el 01/12: «todo documento de ajuste manual del SIC que no corresponda a un caso con sus firmas completas
abre un caso. Va al usuario 1, y la Directiva lo recibe como información.»

**La medición** (base del cierre, 91 días hasta hoy, solo lectura):

| | |
|---|---|
| Documentos de ajuste manual | 74, unos 6 por semana; RD$ 1.0 millón |
| Por clase | 17 (positivo) 43 · 18 (negativo) 30 · 19 (averías) 1 |
| De más de RD$ 5,000 | 23 |
| Por almacén | 101: 37 · 202: 14 · 203: 23 |
| Tomas físicas (8 y 9) | ninguna |
| Del mismo producto y almacén que un renglón de conteo (R12) | 26 |

**Lo que propongo:**

- Es la **R29** (la R27 está apartada para la cobertura de conteo y la R28 es la de las anuladas).
- **Qué es caso:** un documento de clase 17, 18 o 19 que no es el «Ajustado en el SIC» aceptado de un caso con sus
  firmas completas. Uno por documento, con la llave entera (empresa y documento).
- **Desde cuándo:** solo los documentos con fecha desde el arranque de M2 en esa capa. Si no, los 74 de estos tres
  meses serían casos el primer día.
- **Dónde vive:** en la capa de M2, no en `aud.hallazgo`. Así se prueba en el clon sin que los reportes de gerencia lo
  lean. El día del original se enciende con datos reales.
- **En el clon va a salir casi todo:** nadie firma en el clon todavía, así que cada ajuste real de la semana (unos 6) es
  un caso de prueba. Sirve para ver la regla, no para medirla.

**Preguntas:**

1. ¿Las averías (clase 19) entran? Son manuales, pero no son un conteo.
2. ¿Hay un tope? Por ejemplo, solo los de más de RD$ 200, como el nivel BAJO de las diferencias de conteo.
3. ¿Crítico desde RD$ 5,000 y observación por debajo?

### La decisión de las 16 compras del 202

Lo decidido el 01/12: «una sola decisión, fuera de los botones. El Admin la registra como un evento.» Hoy son 17 casos
en espera de política.

**Lo que propongo:** una acción solo del Admin, «decisión de política», sobre un grupo entero (el texto de «en espera
de»), con el texto de la decisión. M2 deja un evento por caso del grupo, con el mismo número de acción.

**Pregunta 4:** ¿qué pasa con los casos después de la decisión?

- a) Solo queda anotada. Los casos siguen en espera hasta que el dato los cierre.
- b) Salen de la espera y van a su dueño con plazo nuevo.
- c) Se cierran como aceptados por política.

## Bloque 3, la escalera: cómo lo programo (propuesta, 02/12/2026; sin programar)

Lo que ya está decidido (encargo y 01/12): días hábiles; 7 desde que se detecta; 3 en cada nivel al que sube; 2 para
cada firma; 20 para la tanda del rezago; el recuento no para el plazo; dueño → Coordinador → nivel 5 (si hay) → la
Directiva se entera; lo que vence en el último se queda con él, marcado; si el dueño es el nivel 4, sube directo al 5;
la escalera vive en la capa de prueba y el escalamiento por horas de antes no se toca hasta el original.

**Cómo lo haría:**

- **Lo calcula el cierre en cada vuelta,** en la capa de M2, con el mismo calendario de días hábiles que ya usa el
  Centro de mando. Cada subida deja un evento («subió al nivel 4», con la hora), así queda la historia.
- **Los campos de M1 no cambian** (plazo, vencido, nivel). Los de M2 van aparte en cada caso: en qué nivel está, quién lo
  tiene, hasta cuándo, y si está marcado. Las pantallas los enseñan en el bloque 4.
- **El reloj del dueño corre** mientras el caso está «abierto» o «en recuento». Se para mientras espera a otra persona
  (una aprobación, una firma, el SIC o una investigación): ahí corre el plazo de esa persona.
- **«Devolver con plazo nuevo»:** el caso vuelve al dueño con 3 días desde ese momento. Si vuelve a vencer, sube otra
  vez.
- **Un almacén sin nivel 5:** lo que vence en el Coordinador se queda con él, marcado.
- **Lo que espera política no corre.**

**Preguntas:**

5. **Aprobar una justificación:** ¿2 días, como una firma?
6. **Una firma que vence** (visto bueno o segunda firma): ¿sube? Propuesta: le aparece al Coordinador como «firma
   vencida». Él no firma: puede devolver el caso o pedirle a quien firma que lo haga.
7. **«Ajustado en el SIC»** (registrar el documento después de las firmas): ¿2 días?
8. **«Tomarlo»** (nivel 5): ¿el nivel 5 se queda como dueño, con 3 días? Si vence, se queda con él, marcado.
9. **El rezago:** mientras no haya fecha de arranque, ¿no sube? Propuesta: no sube; es la tanda, no el día a día. Con
   fecha de arranque (en el clon, la de prueba), corre su plazo de 20 días y después sube como los demás.

## Decidido por la dirección el 03/12/2026 (respuestas al informe de las 10:12 a. m.)

Las palabras exactas están en la memoria del proyecto; aquí, lo que cambia en cada bloque. Se programa después del
viernes 04/12, salvo las portadas (en la subida del 03/12).

**Portadas (las cinco):** «Pérdida abierta» y «Por cerrar» son solo del día a día. El rezago va en su propia línea, con
su dinero, debajo y aparte. La fecha de arranque se queda vacía hasta el día del original.

**R29, el ajuste sin firmas** (sí al plan), con esto:

- Las averías (clase 19) entran.
- Por documento, por debajo de RD$ 200 no es caso. Pero si en un almacén esos ajustes chicos sin firmas suman más de
  RD$ 5,000 en una semana, se abre **un solo caso por el acumulado**.
- Crítico desde RD$ 5,000; observación por debajo.
- Va al usuario 1; la Directiva lo recibe como información.

**Las compras del 202: «decisión de política»**, una acción solo del Admin sobre el grupo, con su texto:

- Al registrarla se elige **b** (salen de la espera y van a su dueño con plazo nuevo) o **c** (se cierran como aceptados
  por política). La opción a no existe: una decisión mueve los casos.
- El texto dice quién decidió y cuándo.
- **La registra el usuario 1, no el 2:** quien audita no da por aceptada una pérdida.
- Si es c, el monto aceptado sale en el resumen semanal de la Directiva.

**Bloque 3, la escalera:**

- Aprobar una justificación: 2 días hábiles, como una firma.
- **Firma vencida: pasa al alterno, con 2 días**, y el Coordinador la ve como «firma vencida». Si el alterno tampoco
  firma, se queda marcada y la Directiva se entera. **El Coordinador nunca firma.**
- «Ajustado en el SIC»: 2 días.
- «Tomarlo»: el nivel 5 se queda como dueño, con 3 días; si vence, se queda con él, marcado.
- El rezago no sube sin fecha de arranque; con fecha, sus 20 días y después sube como los demás.

**Las 12 decisiones del bloque 2: aprobadas**, con dos precisiones:

- (4) Devolver limpia la justificación vigente; **la historia del caso la conserva.**
- (9) El orden de las acciones lo da **la hora del servidor**, no la del navegador.

**Pendiente de mandar:** las 14 decisiones del bloque 1, una línea cada una, en el próximo informe.

## Bloque 3, la escalera: programado (07/12/2026)

Con lo decidido el 01/12 y el 03/12. Todo en la capa de prueba: no toca `aud.hallazgo`, ni M1, ni el escalamiento por
horas de antes.

**Qué quedó:**

| Dónde | Qué |
|---|---|
| `cierre_semanal/m2_escalera.py` (nuevo) | Saca en cada vuelta dónde está cada caso: el paso, el nivel, quién lo tiene, hasta cuándo, si está marcado y si su firma venció. Lo saca desde el principio, con la historia del caso y el calendario: da lo mismo aunque el cierre se salte vueltas |
| `cierre_semanal/sql/16_m2_escalera.sql` (nuevo) | `m2.escalera` (dónde quedó cada caso), `m2.parametro` (la fecha de arranque de cada capa) y `m2.evento` con eventos del cierre. **Corrido en la base el 07/12 a las 11:26 a. m.** |
| `cierre_semanal/m2.py` | Dos acciones nuevas: «tomar» (nivel 5) y «devolver con plazo nuevo». Con la escalera: quien tiene el caso después de subir puede hacer lo del dueño, y el alterno puede firmar o registrar cuando el plazo del titular ya pasó |
| `cierre_semanal/m2_buzon.py` | En cada vuelta, después del buzón, corre la escalera. Cada caso de `centro_mando.json` lleva `m2_paso`, `m2_nivel`, `m2_tiene`, `m2_vence`, `m2_marcado` y `m2_vencio`, sin montos; el bloque `m2` lleva `escalera` con las cuentas |
| `WMS - CLON/Controller_Mando.js` | La lista de acciones que acepta la puerta suma `tomar` y `devolver_plazo` (con motivo). **Llega al clon en la próxima subida** |
| Bancos | `banco_m2_escalera.py` (nuevo, 77 pruebas); `banco_m2_buzon.py` ya no se confunde con las acciones de verdad de la capa de prueba. Los tres bancos de M2 entran en `antes_de_subir.js` |

**La primera vuelta de verdad** (07/12, 11:43 a. m., código 0 en todos sus pasos): 356 casos con su fila; 59 con su
dueño, 19 subieron (15 al nivel 4, que es el usuario 2; 4 al nivel 5, en el 202 y el 203), 0 marcados; 260 en el rezago
(no suben: la capa no tiene fecha de arranque) y 17 esperan política. Las 19 subidas quedaron en `m2.evento` a la hora en
que vencieron (del 03/12 al 04/12). `centro_mando.json` pasó de 248 a 282 KB. Para mirarlo:
`.venv\Scripts\python.exe m2_escalera.py --mostrar` (solo lee).

**El reloj arranca donde arranca el de M1:** en la detección o, si el caso se reabrió, en la reapertura. Así los vencidos
de la escalera son los mismos 19 que M1 ve vencidos fuera del rezago.

**Lo que decidí al programar** (va al informe para confirmar o cambiar; está en `m2_escalera.DECIDIDO`):

1. Cuando el caso sube, el dueño sigue pudiendo moverlo, y también quien lo tiene ahora. Si el nivel 5 lo toma, solo él.
2. El visto bueno y la aprobación de la justificación no tienen alterno en la configuración: si vencen, se quedan con
   quien los tiene, marcados. El visto bueno vencido también sale como «firma vencida».
3. «Ajustado en el SIC» que vence pasa al alterno de quien registra, con 2 días más, como la firma.
4. Cuando la firma o el registro pasan al alterno, el titular todavía puede hacerlo: lo hace el primero de los dos.
5. La investigación del Coordinador: 3 días; si vence, se queda con él, marcada.
6. Cuando un paso le devuelve el caso al dueño (devolver, causa encontrada), su reloj sigue con lo que le quedaba. Solo
   «devolver con plazo nuevo» le da 3 días desde ese momento.
7. Los plazos cuentan desde la hora en que la persona hizo la acción en el WMS (la del servidor).
8. Un caso sin dueño en «Quién responde» no sube.
9. Sin fecha de arranque en la capa, un caso que cumple los 10 días del rezago pasa al rezago y deja de subir.
10. «Devolver con plazo nuevo» y «tomarlo» piden que el caso esté en manos de su dueño o de quien subió, no a mitad de
    una firma. Devolver pide motivo.
11. Un caso reabierto empieza la escalera de nuevo; lo que subió antes queda en su historia.

**Visto de paso (de antes, no se tocó):** 20 casos de la R13 se cierran y se reabren seguido (88 reaperturas en 7
días). Su reloj vuelve a cero cada vez: nunca vencen, ni en M1 ni en la escalera.

**La prueba de verdad de la escalera (07/12, decisión de quien opera):** que quien tiene un caso que subió lo
devuelva con plazo nuevo y lo vea volver a su dueño con 3 días. Se hace con los botones del bloque 4, no con la consola.
Hasta entonces, la 148 prueba solo la puerta y el rechazo del cierre a PRB1 (autoprueba M).
