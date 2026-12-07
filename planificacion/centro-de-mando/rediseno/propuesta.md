# Rediseño del Centro de mando: propuesta (sin código)

**Fecha:** jueves 3 de diciembre de 2026.
**Estado:** propuesta. No se programa nada hasta el visto bueno.

**De dónde sale:**
- la guía visual (pestaña «Centro de Mando de Operaciones»);
- el diagrama del motor: fuentes → motor proactivo → salidas;
- el formato del documento de Recepción;
- lo que enseña hoy la versión 144 en el clon.

**Qué hay en esta carpeta:**

| Archivo | Qué es | ¿Va a GitHub? |
|---|---|---|
| `propuesta.md` | Este documento | Sí |
| `maqueta.html` | La propuesta, para abrir en el navegador. Una portada por nivel, con datos reales. | Sí |
| `armar_datos.py` | Arma los datos reales de la maqueta en esta PC | Sí |
| `datos_mando.js` | Los datos reales: casos, productos y montos | No (`.gitignore`) |
| `recepcion.html` | La pestaña «Recepción y conteos» de la guía (tercera vuelta): agenda, ajustes por aprobar, comparación con el conteo anterior, asignación y conteo ciego, por sesión | Sí |
| `armar_recepcion.py` | Arma sus datos reales: copia del WMS, base del cierre, citas de turnos y el kárdex del SIC (solo lectura) | Sí |
| `datos_recepcion.js` | Esos datos: productos, proveedores y montos | No (`.gitignore`) |
| `armar_agenda_tv.py` | La agenda de `recepcion.html` con el cálculo de la TV de turnos (`turnos/citas.py`): una lista, dos pantallas | Sí |
| `datos_agenda_tv.js` | Esa agenda: proveedores y OC | No (`.gitignore`) |
| `fotos/` | Antes (144) y después (maqueta), a 1440 y a 390 | No (las imágenes de `planificacion/` no suben desde el 13/11) |

**Cómo abrir la maqueta:**
1. Arma los datos:
   `cierre_semanal\.venv\Scripts\python.exe planificacion\centro-de-mando\rediseno\armar_datos.py`
2. Abre `maqueta.html` con el navegador.

La barra amarilla de arriba cambia el nivel, la sucursal de los niveles 3 y 5, y tapa los productos. Las fotos de la maqueta llevan los productos tapados. Las de la 144 son las de esta mañana, tal como se ven en el clon.

**Datos de esta propuesta:**
- el cierre de las 11:56 a. m. del 03/12 (revisión 4327);
- la línea base del 23/11/2026;
- la copia del WMS de las 11:53 a. m.

Aquí van cantidades y porcentajes. Los montos se quedan en la maqueta y en las fotos, que no suben.

**Tercera vuelta (03/12, por la tarde).** Con las respuestas de la dirección a la segunda:
- `maqueta.html` trae las cuatro portadas en el molde de la guía (`?nivel=6|5|4|3`). La 5 es la 202 y la 3 la 101, como en `recepcion.html`.
- El caso lleva un código corto, CAS-0142, que en R1 asigna el cierre al nacer el caso; en la maqueta, por orden de detección. El documento largo va en Detalle.
- `recepcion.html` es la pestaña de la guía con las reglas de firma del 30/11 (`?ses=3|5|4|2`). Para armarla: `cierre_semanal\.venv\Scripts\python.exe planificacion\centro-de-mando\rediseno\armar_recepcion.py --comparar 6`.
- Lo que encontró con los datos reales:
  - el WMS cierra las diferencias sin firma («Cerrado con Ajuste»), así que la bandeja de ajustes muestra los cerrados en 30 días;
  - 527 de 607 recuentos del último año los hizo quien contó;
  - en 3 de 6 ventanas el SIC nunca recogió el conteo anterior, y el teórico del WMS no siempre es el kárdex.

**Agenda con la lista de la TV (03/12, idea de quien opera).** La agenda de `recepcion.html` deja de armar su propia lista: usa la de la TV del almacén (`turnos/plantillas/pantalla.html`), que sale de `turnos/citas.py`. La TV la muestra hoy y en vivo; el Centro de mando, la semana, con las mismas franjas, colores y palabras.
- Para armarla: `cierre_semanal\.venv\Scripts\python.exe planificacion\centro-de-mando\rediseno\armar_agenda_tv.py` (después de `armar_recepcion.py`). Sin `datos_agenda_tv.js`, la página vuelve a la agenda anterior.
- Lee lo mismo que la TV: `turnos/parametros` (sin escribir), las OC abiertas de la base del cierre como las manda el WMS, y las llegadas de Logística mientras el servicio de turnos siga en pausa.
- Lo que encontró:
  - la TV sabe de 19 proveedores, y solo 1 tiene día habitual (`citas.json` del 05/11);
  - tiene 1 muelle por almacén, y es correcto: con una descarga de ~111 min cabe 1 camión por franja de 2 horas;
  - «por OC» se espera todos los días hasta que llega, así que un atrasado sale «no vino» varios días seguidos;
  - Logística guarda a veces la misma recepción dos veces y escribe «1:00» por la 1 de la tarde.
- «Por OC», medido con 253 OC del último año:
  - todos los días: ~4.7 días por OC, y el 75 % llega dentro de esos días;
  - solo el día más probable: el 13 % llega ese día exacto.
- Decidió quien opera el 03/12 (falta que la dirección confirme):
  - un muelle por almacén;
  - **opción C**: una ficha por OC en su día más probable, con su rango. Cuenta como cita si llega dentro del rango, y «no vino» sale una sola vez, al acabarse el rango. La TV no cambia. Lo hace `una_ficha_por_oc()`;
  - se retira la agenda anterior.
- Para la dirección: que el cierre renueve cada lunes los parámetros de la TV en su propia copia mientras el servicio siga en pausa.
- En serio (después del viernes, con visto bueno): el cierre arma la lista con `citas.py` y la sube al WMS con lo demás. Sin túneles; la TV sigue interna.

---

## 1. Lo que enseña hoy la versión 144 y lo que pide la guía

| | Versión 144 (hoy) | Guía visual | Maqueta (propuesta) |
|---|---|---|---|
| Arriba | Frase y 3 recuadros de casos (vencidos, críticos vencidos, rezago) | Semáforo de 8 indicadores con meta, estado y 12 periodos | Frase y **semáforo de 5 indicadores**, los que piden una decisión a ese nivel, con meta, estado, 12 meses y «Si está fuera:» |
| Los casos | Tarjetas largas, agrupadas por almacén | «Bandeja de casos»: tabla con filtros, responsable, vence y estado | **Tabla compacta**: Vence · Caso · Sucursal · Dif. · Monto · Responsable · Abrir. Filtros: Todos, Vencidos, Vencen hoy, Mañana, Críticos. 8 filas y «Ver los N» |
| El rezago | Su línea aparte, con su dinero (03/12) | No lo separa | Igual que hoy: **«El rezago, aparte»**, debajo de la bandeja |
| La agenda | No hay | «Agenda de hoy» | **Agenda de hoy**: vencen hoy, vencen mañana, conteos abiertos en el WMS, firmas por dar (M2) y citas de recepción (en pausa) |
| Lo nuevo | No hay | «Lo que encontraron los detectores» | **«Lo que encontraron las reglas»**: casos nuevos y cerrados desde el día hábil anterior, por tipo |
| Transporte | No hay | «Transporte hoy» | Un recuadro punteado. Llega con la app de seguimiento de transporte, cuando se entregue |
| Detalle | En la misma página: «Los que más se repiten», «Señales», «Dónde se va el dinero», «Ajuste neto por mes» | No lo dice | **En una ventana al tocar el indicador** (la regla de los reportes: lista corta y ventana al tocar) |

**Largo de la página**, en píxeles de alto:

| Portada | 144 a 1440 | Maqueta a 1440 | 144 a 390 (teléfono) | Maqueta a 390 |
|---|---|---|---|---|
| Coordinador | 2,187 | 1,877 | 4,927 | 3,626 |
| Encargado de Almacén | 1,521 | 1,637 | 3,822 | 3,365 |
| Directiva | 1,535 | 1,733 | 3,550 | 4,066 |

En la Directiva la maqueta queda más larga. Por eso la pregunta 6.

**Fotos** (en `fotos/`, solo en esta PC):

| Portada | Antes (144) | Después (maqueta) |
|---|---|---|
| Coordinador | `antes-4-coordinador-escritorio.png` y `-telefono.png` | `despues-4-coordinador-escritorio.png` y `-telefono.png` |
| Directiva | `antes-6-directiva-…` | `despues-6-directiva-…` |
| Encargado de Sucursal | `antes-5-encargado-sucursal-…` | `despues-5-encargado-sucursal-101-escritorio.png` |
| Encargado de Almacén | `antes-3-encargado-almacen-…` | `despues-3-encargado-almacen-203-…` |

Además, las ventanas: `despues-ventana-exactitud`, `-perdida`, `-criticos` y `-caso`.

## 2. El esqueleto, igual para cada nivel

1. **Cabeza:**
   - las sucursales: Todas, 101 y 102, 202 y 203. Los niveles 3 y 5 ven solo la suya.
   - «Revisado a las HH:MM · cada 30 min».
2. **La frase.** Contesta «qué hago ahora» en una línea. Ejemplo del Coordinador a las 11:56: «18 casos vencieron (6 críticos) y nada vence hoy.»
3. **Semáforo de indicadores**, cinco recuadros. Cada uno lleva:
   - el valor;
   - el estado: En meta, Fuera de meta, o Vencidos (rojo, solo para casos);
   - la meta;
   - la línea de 12 meses, con la meta punteada;
   - «Si está fuera:», que dice qué se hace y quién lo hace.

   Al tocarlo se abre la ventana del indicador. Lleva el indicador por sucursal (12 meses, último mes y estado) y los bloques que hoy están sueltos en la página.

   «Ver los 8 indicadores» abre la tabla con las 8 metas de la línea base. Ahí también está «Casos con responsable»: está en meta y no pide ninguna decisión, así que no ocupa lugar arriba.
4. **Bandeja de casos.** Solo el día a día, lo vencido primero.
   - Al tocar una fila se abre la ventana del caso. Sus botones son los de M2: Responder y Pedir firma.
   - En el teléfono, cada caso ocupa tres renglones: plazo y responsable, qué pasó, y cifras.
5. **«El rezago, aparte»**: cuántos casos, cuántos críticos y su dinero (del nivel 4 para arriba). «Ver el rezago» los lleva a la bandeja.
6. **A la derecha:**
   - la Agenda de hoy;
   - «Lo que encontraron las reglas»;
   - «Transporte hoy».

## 3. Lo que cambia por nivel

| Nivel | Semáforo | Bandeja | A la derecha | Montos |
|---|---|---|---|---|
| 6 · Directiva | Exactitud, Tolerancia, Conteos con recuento, Pérdida neta, Críticos vencidos | **«Por sucursal»** (la comparativa) y, debajo, **solo los críticos vencidos** | Primero **«Esperan tu decisión»** (hoy: compras del 202 sin recepción, 17 casos). Después, las reglas y el transporte | Sí |
| 5 · Encargado de Sucursal | Los mismos cinco, de su sucursal | Los casos de su sucursal. Con M2, primero lo que espera su firma | Agenda, reglas y transporte. Agrega «Por cerrar» en la frase | Sí |
| 4 · Coordinador | Los mismos cinco, con el filtro de sucursal | Todos los casos. A él le llegan los vencidos | Agenda (con «Esperan una decisión de la Directiva»), reglas y transporte | Sí |
| 3 · Encargado de Almacén | Exactitud, Tolerancia, Pérdida neta **en %**, **Recuentos fuera de plazo**, **Tus casos vencidos** | Los casos de su sucursal, sin montos ni columna de sucursal | Agenda, reglas y transporte | No |
| Admin · Repartir | Sin cambio | Sin cambio | Sin cambio | — |

## 4. Los indicadores

| Indicador | Cómo se mide | Meta | Si está fuera, qué se hace y quién (propuesta) | Fuente | Desde cuándo |
|---|---|---|---|---|---|
| Exactitud por valor | 1 − diferencia absoluta ÷ valor del sistema. Primer conteo de recepciones y cíclicos | 98 % | El Encargado de Almacén manda a recontar lo que más pesa en dinero | Conteos del WMS (cierre) | Hoy: línea base. Por día: M4 |
| Líneas en tolerancia | Diferencia de 2 % o menos (o media unidad) y de RD$ 500 o menos | 90 % | El Coordinador revisa las que se salen: casi siempre son los mismos artículos | Conteos del WMS | Igual |
| Conteos con recuento | Originales con al menos un recuento | 20 % o menos | El Encargado de Almacén revisa cómo se cuenta: ubicación, unidad y quién cuenta | Conteos del WMS | Igual |
| Pérdida neta | Faltante menos sobrante, sobre lo contado. Conteos finales cerrados | No más de 0.5 % | El Encargado de Sucursal firma o devuelve los ajustes. Si se repite, la Directiva fija la política | Conteos del WMS | Igual |
| Críticos vencidos | Casos críticos del día a día que pasaron su plazo | 0 | El caso sube un nivel en la escalera. Si el titular no firma, firma el alterno (03/12) | El cierre, cada 30 min | Hoy, en vivo. Historia: M4 |
| Recuentos fuera de plazo (nivel 3) | Recuentos hechos después de su fecha | 0 % | Se cuentan hoy o se pide fecha nueva al Coordinador | Conteos del WMS | Hoy: 12 meses juntos. Por mes: M4 |
| Tus casos vencidos (nivel 3) | Casos del día a día de su sucursal que pasaron su plazo | 0 | Se resuelven hoy o el caso dice por qué no | El cierre | Hoy, en vivo |

**Lo que dicen los 12 meses** (al 23/11, todas las sucursales):

| Indicador | 12 meses | Noviembre | Meta |
|---|---|---|---|
| Exactitud por valor | 90.9 % | 98.3 % (114 líneas) | 98 % |
| Líneas en tolerancia | 51.5 % | 50.9 % | 90 % |
| Conteos con recuento | 61.5 % | 64.4 % | 20 % o menos |
| Pérdida neta | −1.70 % | −0.37 % | no más de 0.5 % |

- **Por sucursal**, en 12 meses:
  - la 101 y 102 está en meta de pérdida: +0.22 %;
  - la 202 está en −6.31 % y la 203 en −7.91 %.
- **Exactitud por sucursal:** 91.8 % en la 101 y 102, 92.9 % en la 202 y 81.1 % en la 203.
- **Los meses con menos de 30 líneas dicen poco.** Salen como puntos blancos en la línea. En noviembre, la 203 contó 17 líneas y la 202, 22.

**Lo que no entra todavía** (la guía los trae, pero no hay de dónde sacarlos):
- **Llegadas con cita:** la recepción por turnos está en pausa desde el 13/11.
- **Entregas confirmadas y Flota al día:** llegan con la app de seguimiento de transporte.
- **El filtro «Artículos sensibles»:** no existe esa lista en el WMS ni en el SIC (pregunta 8).

## 5. Qué pasa con cada bloque de la 144

| Bloque de hoy | Va a |
|---|---|
| Frase de arriba | Se queda, más corta y por nivel |
| 3 recuadros (vencidos, críticos vencidos, rezago) | Los vencidos van en la frase y en los filtros. «Críticos vencidos» pasa al semáforo. El rezago, a su línea aparte |
| Tarjetas por almacén | La bandeja en tabla |
| «Los que más se repiten» y «Señales en los datos» | La ventana de Exactitud (también la de Tolerancia y la de Recuento) |
| «Dónde se va el dinero» y «Ajuste neto por mes» | La ventana de Pérdida neta (nivel 4 para arriba) |
| «Todavía no se puede ver» | Cada recuadro dice desde cuándo se mide. La guía de uso dice lo que falta |
| Directiva: «Por sucursal» | Se queda como comparativa, con el estado de cada meta en color |
| Directiva: «Esperan tu decisión» | Sube a la columna de la derecha, primero |
| «El rezago, aparte» | Se queda igual |
| Repartir (Admin) | Sin cambio |

## 6. Las reglas ya decididas que respeta

1. Una portada por nivel que contesta «qué hago ahora» (24/11).
2. El rojo solo para lo vencido y lo que vence hoy; el ámbar para mañana (24/11). Usar el ámbar también para «Fuera de meta» es nuevo: pregunta 4.
3. Las cifras a la derecha, con números de ancho fijo.
4. Arriba solo el día a día; el rezago en su propia línea, con su dinero, en las cinco portadas (03/12).
5. Se cuentan casos, no renglones; crítico y observación por caso.
6. El nivel 3 no ve montos; la pérdida, en %.
7. Dentro de la barra del WMS, y sin desplazamiento de lado a 390 (comprobado en las 12 fotos).
8. Un solo motor: el cierre publica `centro_mando.json` cada 30 min. El WMS no calcula nada nuevo.
9. Lista corta y ventana al tocar.

**Falta, y llega con M2:** agrupar la bandeja por próxima acción (firmar, resolver, salió de tus manos, en comprobación). En la maqueta, los filtros son por plazo. Con el bloque 3 de M2 se agregan los de acción.

## 7. Lo que encontró la maqueta con los datos reales

- **Conteos abiertos en el WMS:** a las 11:53 había 2, un recuento en la 101 y una recepción en la 203. **No hay ningún cíclico abierto**, así que la agenda de cíclicos sale vacía.
- **Noviembre:** la exactitud por valor llegó a 98.3 %, en meta. Pero la tolerancia se quedó en 50.9 %: lo que se acerca en dinero no se acerca en líneas.
- **Desde el miércoles 2:** las reglas encontraron 30 casos nuevos y se cerraron 28. El que más aparece: «Devolución contra una factura anulada que no salió» (R28, 4 en la 203).
- **Las compras del 202:** 17 casos esperan la política de la Directiva. No cuentan en la bandeja ni en el rezago.

## 8. Plan por bloques (después del visto bueno, y después del viernes)

Cada bloque lleva:
- una prueba de 5 minutos para quien opera;
- `antes_de_subir` y el recorrido;
- una sola subida al clon por día.

Nada va al original hasta que el Centro de mando esté completo (M1 a M4, con C9 y C11).

| Bloque | Qué | Dónde | Se ve en |
|---|---|---|---|
| R1 | El cierre agrega a `centro_mando.json`: las series de 12 meses de los indicadores, la agenda (conteos abiertos de la copia del WMS) y «lo que encontraron las reglas». Con sus pruebas | Cierre (Python) | El JSON y su banco |
| R2 | El semáforo de 5, con su línea de 12 meses, y la ventana del indicador. Los bloques sueltos pasan a la ventana | WMS | Las cinco portadas |
| R3 | La bandeja en tabla, con filtros y la ventana del caso. Es donde después caen los botones de M2 | WMS | Coordinador, Sucursal y Almacén |
| R4 | La columna de la derecha: agenda, lo que encontraron las reglas y transporte (punteado) | WMS | Las cuatro portadas de nivel |
| R5 | Directiva: «Por sucursal» con colores, críticos vencidos y «Esperan tu decisión» arriba a la derecha | WMS | Directiva |

`armar_datos.py` es el ensayo de R1: arma lo mismo que tendría que publicar el cierre.

## 9. Preguntas

1. **¿Visto bueno al esqueleto?** Frase, semáforo de 5, bandeja en tabla, rezago aparte, agenda, lo que encontraron las reglas, y transporte punteado.
2. **Los cinco indicadores de cada nivel (sección 3), ¿de acuerdo?** El nivel 3 cambia «Conteos con recuento» por «Recuentos fuera de plazo» y «Tus casos vencidos».
3. **¿Qué valor va en grande en el semáforo?**
   - Los 12 meses: la línea base, fija hasta M4.
   - El último mes, que hoy es ruidoso: 17 líneas en la 203 en noviembre.

   Propongo los 12 meses hasta M4, con el último mes en la ventana.
4. **¿El ámbar sirve también para «Fuera de meta»?** Hoy el ámbar es solo para «vence mañana». Propongo que sí, y el rojo sigue solo para lo vencido.
5. **Las frases de «Si está fuera:» (sección 4) son mías.** ¿Las confirmas una por una o las corriges?
6. **Directiva:** ¿la bandeja de abajo, solo con los críticos vencidos? En el teléfono, su portada queda más larga que la de hoy (4,066 contra 3,550 px de alto). Si prefieres, los críticos vencidos se quedan solo en la ventana del indicador.
7. **¿Llegadas con cita, entregas confirmadas y flota al día se quedan fuera** hasta que existan sus fuentes (la recepción por turnos y la app de transporte)?
8. **El filtro «Artículos sensibles» de la guía:** esa lista no existe. ¿La quieres? Si sí, ¿quién la define?
9. **¿R1 a R3 van antes del bloque 3 de M2?** Propongo que sí, porque la bandeja es donde caen sus botones.
10. **«Lo que encontraron las reglas»:** ¿desde el día hábil anterior (como en la maqueta) o desde el último pulso? Desde el último pulso casi siempre saldría vacío.
