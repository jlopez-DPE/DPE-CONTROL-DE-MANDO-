# De dónde sale cada dato de la maqueta v2

**Fecha:** 24/11/2026. Acompaña a [maqueta.html](maqueta.html) y a [plan.md](plan.md).

## Cómo leer este documento

- **Real** = el número es de verdad. **Ejemplo** = caso, persona o monto inventado para la maqueta.
- **¿Existe hoy?** dice si el dato ya se calcula en algún sitio:
  - *En el cierre*: lo calcula el cierre, pero todavía no llega al WMS.
  - *Una vez*: lo calculó el guion del paquete sobre una copia del 23/11. No se recalcula solo.
  - *En el WMS*: ya está en el WMS de hoy.
  - *No*: hay que construirlo.
- **Etapa** dice cuándo llegaría a la pantalla: Fase 0, M1, M2, M3, M4 o **sin etapa** (está en las preguntas abiertas).

## Las dos fuentes

| Fuente | Qué es | Corte |
|---|---|---|
| **Cierre** | La base del cierre (`AuditoriaCierre`). Los casos salen de la vista `aud.vw_caso`: abiertos, sin lo heredado de antes del arranque | Revisión del 24/11/2026 a las 16:08 (ejecución 3890). Se revisa cada 30 minutos |
| **Línea base** | `Handoff_CentroMando_WMS/analisis_datos/LINEA_BASE_2026-11-23.md`, hecha con `scripts/recalcular_linea_base.py` sobre la copia de las hojas del WMS | Conteos del 31/12/2025 al 23/11/2026: 1,251 tareas y 5,433 líneas |

El 24/11 repetí la línea base con los CSV del paquete y las mismas reglas. Todas las cifras cuadran.

## Definiciones que usa la maqueta

| Palabra | Qué significa | Cómo se calcula |
|---|---|---|
| Caso | Lo que una acción resuelve: un documento, una recepción o un producto | `aud.vw_caso` |
| Edificio | El 101 y el 102 van juntos; 202; 203 | `almacen_id` |
| Días hábiles | De lunes a viernes, sin feriados | El cierre guarda la edad en horas hábiles (`horas_habiles`): un día hábil son 24 |
| Vencido | Más de 7 días hábiles abierto | `horas_habiles` ≥ 168. **Tomé los 7 días como hábiles: está en las preguntas abiertas** |
| Rezago | Más de 10 días hábiles abierto | `horas_habiles` ≥ 240 |
| Del día a día | Lo que no es rezago | `horas_habiles` < 240 |
| Crítico | Lo que el cierre marca como crítico | `severidad` = B |
| Pérdida abierta | El monto de una diferencia que falta | `naturaleza` = pérdida |
| Por cerrar | Una operación abierta: no es pérdida | `naturaleza` = vigilar |
| En espera | Casos que esperan una decisión de política | `aislado_por` con valor |

## Lo que sale en todas las vistas

| Qué se ve | Valor | De dónde sale | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| «Revisado a las 4:08 p. m.» | Real | Cierre: hora de la última revisión | En el cierre | M1 |
| «Se revisa cada 30 min» | Real | Las revisiones corren a las :08 y a las :38 | En el cierre | M1 |
| «Lo comprueba la revisión de las 4:38 p. m.» | Real | La revisión siguiente | En el cierre | M2 |
| El menú lateral | Real | `Index.html` del WMS de hoy. El título «Análisis» es nuevo: hoy Dashboard va suelto | En el WMS | M1 |
| Selector «Ver como» | — | Solo existe en la maqueta | — | — |

## Vista 1 · Operario

Sin montos y sin casos. Todo lo que cambia de un día a otro es ejemplo.

| Qué se ve | Valor | De dónde saldría | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| «Mi día: 2 conteos pendientes» | Ejemplo | Tareas abiertas de `WMS_Conteos_Header` asignadas a la persona | **No.** La tarea existe, pero «Mis Tareas» (`obtenerMisConteos`) enseña todas las del almacén. `UsuarioAsignado` guarda a quien creó la tarea, no a quien cuenta | Sin etapa |
| «Ahora: Cíclico del 19/11» | Ejemplo | La tarea que vence primero | No | Sin etapa |
| «Se cancela hoy 6:00 p. m.» | Ejemplo | `FechaCreacion` más 120 horas | En el WMS: `verificarVencimientoConteos` cancela a las 120 horas y avisa a las 72 | Sin etapa |
| «14 productos · llevas 0 de 14» | Ejemplo | Líneas de la tarea con `Total_Convertido` | En el WMS | Sin etapa |
| Botón «Empezar a contar» | — | Abre la hoja de conteo de hoy | En el WMS | Sin etapa |
| «No vas a ver lo que dice el sistema» | Texto | — | **A medias.** La pantalla no enseña la existencia, pero el servidor la manda al navegador y al finalizar sale en la ventana de diferencias | Sin etapa |
| «Si no cuadra, recuenta otra persona» | Texto | — | **No.** Hoy puede recontar la misma persona | Sin etapa |
| «Después» y «Terminado hoy» | Ejemplo | Tareas de la persona, abiertas y cerradas hoy | No: no se guarda quién contó | Fase 0 y sin etapa |

## Vista 2 · Asistente

Sin montos.

| Qué se ve | Valor | De dónde saldría | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| «4 conteos esperan persona» | Ejemplo | Tareas sin persona asignada | No: hoy no se asigna a una persona | Sin etapa |
| «1 se cancela hoy» | Ejemplo | Regla de las 120 horas | En el WMS | Sin etapa |
| Sin asignar, En curso, Se cancelan hoy | Ejemplo | Lo mismo | No | Sin etapa |
| Selector que no trae a quien contó el primero | Ejemplo | Quién contó la tarea de origen | **No.** No se guarda quién contó | Fase 0 y sin etapa |
| Avance «4 de 9» | Ejemplo | Líneas contadas de la tarea | En el WMS | Sin etapa |
| Botón «Reasignar» | — | — | No | Sin etapa |
| «Quién tiene qué» | Ejemplo | Tareas por persona | No | Sin etapa |
| «El recuento lo hace otra persona, a ciegas» | Texto | — | No | Sin etapa |
| «Un solo recuento» | Texto | — | No. Hoy el tope es 3 y no se cumple: cada recuento nuevo empieza de cero | Sin etapa |
| «Se cancela solo a las 120 horas» | Texto | `verificarVencimientoConteos` | En el WMS | — |
| Conteos que necesitaron recuento: **61 %** | Real | Línea base, «Recuentos»: 397 de 646 conteos de recepción y cíclicos tuvieron al menos un recuento | Una vez | M4 |
| Meta 20 % | Real | Catálogo de indicadores del paquete | — | M4 |
| Recuentos que vencieron sin hacerse: **21 %** | Real | Línea base: 129 de 603 recuentos quedaron «Cancelado - No Cumplimiento» | Una vez | M4 |
| Meta 0 % | Real | Catálogo del paquete | — | M4 |
| Líneas que nadie contó: **1,349** | Real | Línea base, «Calidad de captura»: líneas con el conteo vacío | Una vez | M4 |
| Meta 0 | De la referencia | **No está en el catálogo del paquete** | — | Pregunta abierta |
| «En el 203»: 59 %, 8 % y 847 | Real | La misma cuenta, solo con el 203: 243 conteos, 246 recuentos, 847 líneas vacías. La hice el 24/11 con los CSV del paquete | Una vez | M4 |

## Vista 3 · Encargado de Almacén (203)

Sin montos.

| Qué se ve | Valor | De dónde saldría | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| «Hoy tienes 2 firmas y 2 casos que vencen» | Ejemplo | `WMS_Casos` y el plazo de cada caso | No | M2 |
| Esperan tu firma | Ejemplo | Ajustes y justificaciones que esperan firma | No | M2 |
| «Dentro de tu firma» o «La firma el Encargado de Sucursal» | Regla | El monto del caso contra los topes, y quién contó. El monto no viaja al navegador | No | M2 y Fase 0 |
| Causa de cada firma | Ejemplo | La causa que escribió quien resolvió | No: hoy ningún caso tiene causa | M2 |
| «Contó… · recontó…» | Ejemplo | Quién contó cada línea | No | Fase 0 |
| Por resolver: 12 | Ejemplo | Casos del almacén (M1) y del dueño (M2) | El caso existe en el cierre; la lista en el WMS, no | M1 la lista, M2 el dueño y los botones |
| Los tipos de caso | Real | Reglas del cierre: conteo que no llegó al SIC (R12), cruce de códigos (R10), recepción contra la compra (R04), saldo negativo (R08), traslado sin recibir (R02) | En el cierre | M1 |
| Plazo de cada fila | Ejemplo | Fecha de detección más 7 días hábiles | La edad sí, en el cierre; el plazo de 7 días, no | M1 |
| «Ajustado en el SIC», «Recontar», «Justificar» | — | Etapa 8, pasada de Telegram al WMS | No | M2 |
| Salieron de tus manos | Ejemplo | Casos que subieron de nivel o esperan otra firma | No | M2 |
| La escalera del caso vencido | Ejemplo | El nivel donde está el caso | No. El cierre ya escala a las 24, 48 y 72 horas; hay que pasarlo a los plazos nuevos | M2 |
| En comprobación | Ejemplo | Casos con una acción que la revisión aún no comprueba | No | M2 |
| Rezago: **73** | Real | Cierre: casos del 203 con más de 10 días hábiles | En el cierre | M1 |
| La pila: Inventario 56, Logística 12, Sistemas 5 | Real | Cierre: el rezago del 203 por área | En el cierre | M1 |
| Conteos de hoy | Ejemplo | Tareas del almacén con su persona | No | Sin etapa |
| Cómo avanza el 203: **69** nacieron | Real | Cierre: casos del 203 detectados del 10/11 al 23/11, que son 10 días hábiles | En el cierre | M1 |
| **63** se cerraron | Real | Cierre: casos del 203 que la revisión dejó de encontrar en esos días, de cualquier edad | En el cierre | M1 |
| **13** de los nuevos siguen abiertos | Real | Cierre: de los 69, los que siguen abiertos | En el cierre | M1 |
| Exactitud del primer conteo: **81 %** | Real | Línea base, 203, 1,098 líneas. Se suman las diferencias en RD$, sin signo, y se dividen entre la existencia contada en RD$. La exactitud es 1 menos eso | Una vez | M4 |
| Líneas dentro de la tolerancia: **47 %** | Real | Línea base, 203: diferencia de hasta 2 % y hasta RD$500 | Una vez | M4 |
| Merma neta sobre lo contado: **−7.9 %** | Real | Línea base, 203: neto −1,573,467 entre 19,893,846 contado | Una vez | M4 |
| Metas 98 %, 90 % y ≤ 0.5 % | Real | Catálogo del paquete | — | M4 |
| Casos críticos vencidos: **35** | Real | Cierre: críticos del 203 con más de 7 días hábiles | En el cierre | M1 |
| Meta 0 | De la referencia | **No está en el catálogo del paquete** | — | Pregunta abierta |
| Quién firma qué | Regla | Decisiones del 24/11. Sin topes en RD$: ver «Diferencias con la referencia» | — | M2 |

## Vista 4 · Coordinador

Con montos. No firma.

| Qué se ve | Valor | De dónde saldría | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| Investigaciones sin causa: 3 | Ejemplo | Diferencias que nadie pudo explicar | **No.** Hoy ningún caso de los 306 tiene causa registrada | M2 |
| «Día 2 de 3» | Regla | 3 días hábiles para investigar | No | M2 |
| Montos de cada caso | Ejemplo | El monto que el cierre calcula para cada caso | En el cierre | M1, para los niveles 4 a 6 |
| «Abrir expediente» | — | El Expediente del producto, que ya existe en el Monitor | En el WMS | M2 |
| «Causa encontrada», «Pérdida confirmada» | — | `WMS_Casos` | No | M2 |
| Te subieron por vencidos: 2 | Ejemplo | Casos que vencieron con su dueño | No | M2 |
| «Devolver con plazo nuevo», «Investigar» | — | `WMS_Casos` | No | M2 |
| Muestras de casos cerrados: 5 | Ejemplo | 5 casos cerrados por una persona, al azar, cada semana | **No.** Hoy ningún caso lo cerró una persona desde una pantalla. De los 367 cerrados desde octubre, casi todos se cerraron solos; 6 renglones se justificaron en bloque el 05/10 | M4 |
| «89 artículos tuvieron diferencia 3 veces o más» | Real | Línea base, «Ajustes» | Una vez | M4 |
| Los que más se repiten: **23, 20, 18, 18 y 18** | Real | La misma cuenta de los 89: líneas con diferencia en conteos finales cerrados, por artículo. La saqué el 24/11 de los CSV | Una vez | M4 |
| «43 líneas · −RD$ 1.22 M» | Real | Línea base: líneas ajustadas contadas en cero con existencia, RD$ −1,220,788 | Una vez | M4 |
| «1,349 líneas» | Real | Línea base: líneas sin contar | Una vez | M4 |
| «13 líneas» | Real | Línea base: 10 cantidades imposibles y 3 posibles errores de punto decimal | Una vez | M4 |
| «−RD$ 1.2 M en febrero» | Real | Línea base: febrero −1,195,326 de un neto de −2,618,402, el 46 % | Una vez | M4 |
| «Todavía no se puede ver» | Texto | Quién contó y quién ajustó | No | Fase 0 |

## Vista 5 · Encargado de Sucursal (202)

Con montos.

| Qué se ve | Valor | De dónde saldría | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| Esperan tu firma: 4, RD$ 43,100 | Ejemplo | Firmas que pasan del Encargado de Almacén o que él no puede firmar | No | M2 |
| «Pasa de la firma del Encargado de Almacén» | Regla | Monto mayor de RD$5,000 | No | M2 |
| «El Encargado de Almacén contó esta línea» | Regla | Quién contó | No | M2 y Fase 0 |
| Subieron por vencidos: 2 | Ejemplo | Casos que vencieron con el dueño y con el Coordinador | No | M2 |
| «Tomarlo», «Devolver con plazo» | — | `WMS_Casos` | No | M2 |
| Esperando a la Directiva: ajuste de RD$ 32,000 | Ejemplo | Firmas de más de RD$25,000 | No | M2 |
| Compras sin recepción en el WMS: **16 casos, RD$ 3.31 M, 53 días** | Real | Cierre: casos en espera de la política «Compras del 202 sin recepción en el WMS». RD$ 3,305,785. La más vieja tiene 53 días de calendario | En el cierre | M1 |
| Pérdida abierta de la 202: **RD$ 948 mil, 25 casos** | Real | Cierre, 202: RD$ 948,068 | En el cierre | M1 |
| Por cerrar: **RD$ 107 mil, 16 casos** | Real | Cierre, 202: RD$ 107,452 | En el cierre | M1 |
| Merma neta: **−6.3 %** | Real | Línea base, 202: neto −1,291,457 entre 20,465,342 contado | Una vez | M4 |
| Exactitud: **93 %** · Tolerancia: **45 %** | Real | Línea base, 202: 364 líneas | Una vez | M4 |
| Casos críticos vencidos: **26** | Real | Cierre: críticos del 202 con más de 7 días hábiles | En el cierre | M1 |
| Casos con responsable: **0 %** | Real | Cierre: ningún caso tiene responsable | En el cierre: el campo existe y está vacío | M2 lo llena |
| Meta 100 % | De la referencia | **No está en el catálogo del paquete** | — | Pregunta abierta |
| Quién firma qué, con topes | Regla | Decisiones del 24/11 | — | M2 |

## Vista 6 · Directiva

Con montos.

| Qué se ve | Valor | De dónde sale | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| «El 202 y el 203 pierden entre 6 % y 8 %… El 101 está en +0.2 %» | Real | Línea base, merma neta: −6.31 %, −7.91 % y +0.22 % | Una vez | M4 |
| Pérdida abierta: **RD$ 989 mil, 71 casos** | Real | Cierre: RD$ 989,346 | En el cierre | M1 |
| Por cerrar: **RD$ 10.7 M, 149 casos** | Real | Cierre: RD$ 10,688,275 | En el cierre | M1 |
| Merma neta del año: **−RD$ 2.62 M** | Real | Línea base: −2,618,402. Son 11 meses, de dic-25 a nov-26 | Una vez | M4 |
| Faltantes −4.70 M · sobrantes +2.08 M | Real | Línea base: −4,703,267 y +2,084,865 | Una vez | M4 |
| Esperan tu decisión: compras del 202, **16 casos, RD$ 3.31 M** | Real | Cierre: casos en espera de política. La dibujé como una sola decisión | En el cierre | M1 se ve; M4 se decide |
| Ajuste de más de RD$25,000 | Ejemplo | Firmas que pasan del Encargado de Sucursal | No | M2 |
| Pérdida confirmada por el Coordinador | Ejemplo | Investigaciones cerradas como pérdida | No | M2 |
| Subió por vencido tres veces | Ejemplo | Casos que vencieron en los tres niveles | No | M2 |
| Por sucursal: merma **+0.2 % / −6.3 % / −7.9 %** | Real | Línea base, tabla por almacén | Una vez | M4 |
| Por sucursal: exactitud **92 % / 93 % / 81 %** | Real | Línea base: 91.8 %, 92.9 % y 81.1 % | Una vez | M4 |
| Por sucursal: en tolerancia **58 % / 45 % / 47 %** | Real | Línea base: 58.1 %, 45.1 % y 46.9 % | Una vez | M4 |
| Por sucursal: pérdida abierta **RD$ 11 mil / 948 mil / 30 mil** | Real | Cierre: 9, 25 y 37 casos | En el cierre | M1 |
| Por sucursal: por cerrar **RD$ 8.7 M / 107 mil / 1.8 M** | Real | Cierre: 105, 16 y 27 casos. Hay un caso más sin almacén, de RD$ 42 mil | En el cierre | M1 |
| Por sucursal: críticos vencidos **54 / 26 / 35** | Real | Cierre: críticos con más de 7 días hábiles | En el cierre | M1 |
| Por sucursal: con responsable **0 %** | Real | Cierre | En el cierre | M2 lo llena |
| Dónde se va el dinero: los 5 artículos | Real | Línea base: neto de las líneas ajustadas, por artículo. «Líneas ajustadas» es el número de líneas | Una vez | M4 |
| «Las 20 líneas más grandes explican el 65 % del faltante» | Real | Línea base | Una vez | M4 |
| Ajuste neto por mes | Real | Línea base: por el mes en que se creó el conteo | Una vez | M4 |
| «Todavía no se mide…» | Texto | Citas, conteo a ciegas y quién aprueba | No | Sus etapas |

## Vista 7 · Admin · Repartir

| Qué se ve | Valor | De dónde sale | ¿Existe hoy? | Etapa |
|---|---|---|---|---|
| **306** casos sin dueño | Real | Cierre: casos abiertos, sin los 16 que esperan política | En el cierre | M1 |
| **100** del día a día y **206** de rezago | Real | Cierre: hasta 10 días hábiles, y más | En el cierre | M1 |
| Celdas sin dueño: **18 de 18** | Real | `WMS_Mando_Areas` no existe: nadie tiene área asignada | No | M2 |
| El cuadro: casos, rezago y el más viejo de cada celda | Real | Cierre: el área de cada caso por edificio | En el cierre | M1 se ve; M2 se asigna |
| Las seis áreas | Real | Las que usa el cierre hoy. La etapa 8 proponía siete: ver preguntas abiertas | En el cierre | M2 |
| Total por edificio: **145 / 63 / 97** | Real | Cierre | En el cierre | M1 |
| Personas del selector | Ejemplo | La lista de dueños, que falta | No | M2 |
| «Asignar en bloque» | — | `WMS_Mando_Areas` y `WMS_Casos` | No | M2 |
| La tanda del rezago: **85, 47, 73 y 1 sin almacén** | Real | Cierre | En el cierre | M2 |
| «Plazo de la tanda: por decidir» | — | Pregunta abierta | — | M2 |
| Nacen **23** por día hábil | Real | Cierre: 234 casos detectados del 10/11 al 23/11, que son 10 días hábiles | En el cierre | M1 |
| Quedan **8** | Real | Cierre: de esos 234, 82 siguen abiertos | En el cierre | M1 |
| Se cierran solos **15** | Real | Cierre: los otros 152. La revisión dejó de encontrarlos | En el cierre | M1 |
| Las barras por día | Real | Cierre: casos que nacieron y casos que se cerraron cada día. Los que se cierran son de cualquier edad: 195 en los 10 días | En el cierre | M1 |
| Esperan a la Directiva: **16** | Real | Cierre | En el cierre | M1 |
| Sin almacén: **1** | Real | Cierre: un préstamo sin saldar que no tiene almacén | En el cierre | M1 |

## Diferencias con la maqueta de referencia

| Qué | La referencia | La maqueta v2 | Por qué |
|---|---|---|---|
| Corte del cierre | 12:08 | 16:08 | Usé la última revisión |
| Casos por atender | 302 | 306 | Cambió entre las dos revisiones |
| Rezago | 204 | 206 | Igual |
| Por cerrar | RD$ 10.6 M en 143 casos | RD$ 10.7 M en 149 casos | Igual |
| Críticos vencidos | 68 / 29 / 36, con más de 72 horas | 54 / 26 / 35, con más de 7 días hábiles | Una sola definición de plazo |
| «Unos 8 casos por día» | Lo que nace | Nacen 23 y quedan 8 | El 8 eran los que seguían abiertos, no los que nacían |
| «Los que más se repiten» | 27, 22, 17, 16 y 13 | 23, 20, 18, 18 y 18 | La referencia tomó las «veces» de la tabla de dinero: líneas ajustadas de los artículos con más faltante. Es otra cuenta |
| Compras de Optimar | «Compras del 202 y de Optimar» | Solo las del 202 | La excepción de Optimar se cerró el 06/10 y hoy no tiene casos |
| Esperan la decisión de la Directiva | 16 filas | 1 fila con los 16 casos | Es una sola política. Está en las preguntas abiertas |
| Quién firma qué, en la vista 3 | Con los topes en RD$ | Sin topes | La lista de cierre pide cero RD$ en las vistas 1 a 3. Está en las preguntas abiertas |
| «Se cancela en 20 h», en rojo | Rojo | «Se cancela hoy 6:00 p. m.», en rojo | Rojo solo para hoy o vencido. Un cíclico del 19/11 a las 6:00 p. m. se cancela el 24/11 a esa hora |
| «Hoy», en gris, en conteos | Gris | «Llega hoy», en gris; «Vence hoy», en rojo | Una llegada no es un plazo |
| «Hoy tienes 3 firmas» | 3 | 2, y «1 más sube a Sucursal» | La tercera no la puede firmar: contó la línea |
| Un caso en la Directiva por vencido | No estaba | Está | La lista de cierre pide ver la cadena completa |
| «Desde hoy se guarda la foto diaria» | Sí | «Empieza en la etapa M4» | Todavía no se guarda |
| Tipografía | IBM Plex | Segoe UI | Es la del WMS |

## Anexo: las tablas completas

Para que cada cifra de la maqueta tenga su fuente escrita.

### El cuadro de «Repartir» (cierre del 24/11 a las 16:08)

Cada celda: casos · de ellos, rezago · días hábiles del más viejo.

| Área | Reglas | 101 y 102 | 202 | 203 |
|---|---|---|---|---|
| Logística | R04 | 76 · 46 · 36 | 10 · 6 · 32 | 15 · 12 · 36 |
| Inventario | R12, R10, R08, R03, R11, R15 | 35 · 18 · 36 | 43 · 37 · 35 | 60 · 56 · 32 |
| Sistemas | R13 | 16 · 8 · 29 | 6 · 2 · 34 | 12 · 5 · 29 |
| Facturación | R06, R07 | 14 · 11 · 32 | 1 · 1 · 22 | 8 · 0 · 5 |
| Despacho | R05 | 3 · 1 · 27 | 2 · 0 · 5 | 1 · 0 · 0 |
| Almacén | R02 | 1 · 1 · 34 | 1 · 1 · 34 | 1 · 0 · 2 |
| **Total** | | **145 · 85** | **63 · 47** | **97 · 73** |

- Las 18 celdas suman 305. El caso 306 no tiene almacén: un préstamo sin saldar, de Inventario, que es rezago.
- Del día a día: 60, 16 y 24. Son 100.
- Rezago: 85, 47, 73 y 1 sin almacén. Son 206.
- Fuente: `aud.hallazgo.area` y `aud.vw_caso` (`almacen_id`, `horas_habiles`).

### Cómo se mueven los casos (cierre, 10 días hábiles completos)

| Día | Nacen | Se cierran ese día |
|---|---|---|
| 10/11 | 15 | 12 |
| 11/11 | 24 | 24 |
| 12/11 | 25 | 24 |
| 13/11 | 26 | 23 |
| 16/11 | 26 | 20 |
| 17/11 | 26 | 16 |
| 18/11 | 20 | 10 |
| 19/11 | 25 | 9 |
| 20/11 | 14 | 3 |
| 23/11 | 33 | 54 |
| **Total** | **234** | **195** |

- De los 234 que nacieron, 82 siguen abiertos: 8 por día. Los otros 152 se cerraron solos: 15 por día.
- Por edificio, nacieron 126, 39 y 69. Siguen abiertos 55, 14 y 13. Se cerraron 99, 33 y 63.
- De los 75 críticos que nacieron, 34 siguen abiertos.
- El viernes 20/11 se cerraron 3 y el lunes 23/11, 54, casi todos en las primeras revisiones de la mañana. No investigué
  por qué el viernes se cerraron tan pocos.
- Fuente: `aud.hallazgo` (`detectado_ts`) y `aud.hallazgo_evento` (`desaparece`). Sin lo heredado ni lo que espera política.

### Dónde se va el dinero (línea base)

| Artículo | Líneas ajustadas | Neto |
|---|---|---|
| PAÑALES CINTURIN #5 (XL) | 8 | −RD$ 566,390 |
| PAÑALES CINTURIN #4 (L) | 9 | −RD$ 480,980 |
| VASOS FOAM #12 40X25 PF | 16 | −RD$ 387,395 |
| BANDEJAS CON DIVISIÓN (C/D) 2X100 PF | 27 | −RD$ 254,886 |
| S-80C WIPES CINTURIN 24X80 | 4 | −RD$ 215,231 |

Fuente: línea base, tabla de «Ajustes»: conteos finales en «Cerrado con Ajuste», sin errores de captura.

### Los que más se repiten (línea base)

| Artículo | Líneas con diferencia |
|---|---|
| BANDEJAS CON DIVISIÓN (C/D) 2X100 PF | 23 |
| BANDEJAS SIN DIVISIÓN (S/D) 2X100 PF | 20 |
| FUNDAS #2 30/1 PAPEL | 18 |
| FUNDAS PAPEL #4 20X100 | 18 |
| SERVILLETAS ANGELES 10X400 | 18 |

Fuente: la misma cuenta de los «89 artículos con diferencia 3 o más veces»: líneas con diferencia en conteos finales
cerrados.

### Ajuste neto por mes (línea base, por el mes en que se creó el conteo)

| Mes | Neto en RD$ |
|---|---|
| Dic 2025 | −4,861 |
| Ene 2026 | −10,052 |
| Feb | −1,195,326 |
| Mar | −148,369 |
| Abr | −216,753 |
| May | −124,379 |
| Jun | −2,973 |
| Jul | −114,728 |
| Ago | +21,513 |
| Sep | −529,589 |
| Oct | −278,216 |
| Nov | −14,669 |
| **Total** | **−2,618,402** |

### Por sucursal (línea base y cierre)

| Dato | 101 y 102 | 202 | 203 | Fuente |
|---|---|---|---|---|
| Merma neta | +0.22 % | −6.31 % | −7.91 % | Línea base |
| Exactitud del primer conteo | 91.8 % | 92.9 % | 81.1 % | Línea base |
| Líneas en tolerancia | 58.1 % | 45.1 % | 46.9 % | Línea base |
| Pérdida abierta | RD$ 11,081 en 9 casos | RD$ 948,068 en 25 | RD$ 30,196 en 37 | Cierre |
| Por cerrar | RD$ 8,709,213 en 105 casos | RD$ 107,452 en 16 | RD$ 1,829,655 en 27 | Cierre |
| Críticos vencidos | 54 | 26 | 35 | Cierre |
| Casos abiertos | 145 | 63 | 97 | Cierre |
| Con responsable | 0 | 0 | 0 | Cierre |

### Los casos por su monto (cierre; está en el plan, no en la maqueta)

| Monto del caso | 101 y 102 | 202 | 203 | Sin almacén | Total |
|---|---|---|---|---|---|
| Sin monto | 45 | 14 | 8 | 0 | 67 |
| Hasta RD$5,000 | 46 | 31 | 76 | 0 | 153 |
| De RD$5,000 a RD$25,000 | 12 | 7 | 3 | 0 | 22 |
| Más de RD$25,000 | 42 | 11 | 10 | 1 | 64 |
