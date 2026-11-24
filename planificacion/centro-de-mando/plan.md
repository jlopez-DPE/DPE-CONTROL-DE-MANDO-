# Centro de mando en el WMS · plan v2 (24/11/2026)

**Estado: plan corregido con las decisiones del 24/11. Nada programado en el WMS ni en el cierre.**

| Entregable | Archivo |
|---|---|
| Maqueta con las 7 vistas (se puede tocar; arriba está «Ver como») | [maqueta.html](maqueta.html) |
| Una foto por vista | `maqueta_v2_1_operario.png` a `maqueta_v2_7_repartir.png` |
| De dónde sale cada número y cada lista | [datos_por_vista.md](datos_por_vista.md) |
| Lo que no debe renombrar quien haga la Fase 0 | [choques_fase0.md](choques_fase0.md) |

Los indicadores de la maqueta son reales: línea base del paquete (dic-25 a nov-26) y cierre del 24/11 a las 4:08 p. m.
Los casos, las personas y los montos de cada caso son de ejemplo.

## En una línea

El cierre ya detecta. Lo que falta es que cada caso tenga **un dueño con nombre, un plazo y una firma**.
Hoy hay 306 casos por atender, 115 críticos con más de 7 días hábiles, y ninguno tiene responsable.
El Centro de mando es una portada por nivel que le dice a cada persona qué hacer hoy. El bot solo avisa y reparte.

## Lo que se queda como está

- **Un solo motor (D1).** Las auditorías se calculan en el cierre y se publican al WMS por un archivo en Drive. Sin túneles.
- **Nadie cierra a mano.** La revisión siguiente comprueba lo que se hizo y cierra el caso. Si no cuadra, el caso vuelve
  a la lista y dice por qué.
- **Hojas y columnas nuevas.** Cada una se declara o se excluye en el cierre **en el mismo cambio**. Vale también para una
  columna nueva en una hoja que el cierre ya copia. El 23/11 una hoja sin declarar dejó al cierre 19 horas sin datos.
- **Rezago (D5).** Los casos de más de 10 días hábiles se reparten en una sola tanda, con plazo propio. No disparan avisos
  de vencido. Hoy son 206.
- **El bot.** Solo avisa y reparte.
- **Reportes.** No se hacen nuevos. El caso abre el que ya existe: Expediente del producto, Cómo se cerró cada
  diferencia, Auditoría de recepciones…
- **Publicación (D6).** Todo se prueba en el clon. Al original solo con «súbelo al original».
- **El SIC no se escribe nunca.**

## La escala: seis niveles

| Nivel | Quién | Qué hace en el Centro de mando | ¿Ve RD$? | ¿Firma? |
|---|---|---|---|---|
| 1 | Operarios | Cuenta lo que le asignan | No | No |
| 2 | Asistente de Encargado de Almacén | Asigna y reasigna conteos | No | No |
| 3 | Encargado de Almacén | Resuelve casos y firma | No. Solo ve «Dentro de tu firma» o «La firma el Encargado de Sucursal» | Hasta RD$5,000 |
| 4 | Coordinador de Operaciones / Coordinador de BI | Es el auditor: recibe lo vencido, investiga lo que no tiene causa y revisa muestras | Sí | **No firma** |
| 5 | Encargado de Sucursal | Firma y recibe lo que vence con el Coordinador | Sí | Hasta RD$25,000 |
| 6 | Directiva | Decide lo mayor y ve el dinero | Sí | Más de RD$25,000 |

- Va una columna **«Nivel»** en `WMS_Usuarios`, al final de la hoja.
- El rol de hoy sigue decidiendo las pantallas. El nivel decide la portada del Centro de mando.

**Cómo propongo que conviva el Admin con la escala:**

- El Admin no es un nivel. Es una función del sistema, como hoy en «Usuarios y roles» (usuarios 1 y 2).
- Ser Admin da una sola cosa: la vista «Repartir», para poner dueños y repartir casos.
- El Admin no firma ni resuelve por ser Admin. Si además tiene un nivel, hace lo de su nivel.
- El nivel de cada usuario se cambia en «Usuarios y roles», que solo usan los Admin. Cada cambio queda en su bitácora.
- Un usuario sin nivel no ve el Centro de mando.

Las dudas de esta propuesta están en las preguntas abiertas.

## Quién firma

- Hasta RD$5,000: el Encargado de Almacén.
- Hasta RD$25,000: el Encargado de Sucursal.
- Más de RD$25,000: la Directiva.
- El Coordinador no firma.
- Quien contó o recontó la línea no la firma: pasa al siguiente que firma.
- Quien justifica no aprueba su propia justificación.

Para medir la carga, así están hoy los 306 casos por su monto (cierre de las 4:08 p. m.):

| Monto del caso | Casos | De ellos, pérdida |
|---|---|---|
| Hasta RD$5,000 | 153 | 59 |
| De RD$5,000 a RD$25,000 | 22 | 3 |
| Más de RD$25,000 | 64 | 6 |
| Sin monto | 67 | 3 |

No todo caso termina en una firma: solo los ajustes y las justificaciones.

## Montos

- Operarios, Asistente y Encargado de Almacén **no ven RD$**.
- Coordinador, Encargado de Sucursal y Directiva ven RD$.
- La pérdida y lo que está «por cerrar» van siempre por separado.
- **Los montos se quitan en el servidor.** La función mira el nivel del usuario de la sesión y no manda el monto a los
  niveles 1 a 3. Es lo que ya hace el Dashboard con quien no tiene permiso de dinero. No se esconden en el navegador.
- El bot sigue la misma regla: a los niveles 1 a 3 no les manda montos.

## Plazos: una sola definición

- Asignar en 48 horas. Resolver en 7 días. Se puede configurar por tipo de caso.
- Investigación del Coordinador: 3 días hábiles. Tomo la propuesta.
- Rojo: vence hoy o ya venció. Ámbar: vence mañana. Lo demás, neutro.
- Con el corte de hoy, 220 casos tienen más de 7 días hábiles. 206 son el rezago. Quedan 14 vencidos que no son rezago.

## Un caso vencido sube

**Encargado de Almacén → Coordinador → Encargado de Sucursal → Directiva.**

- Si vence con su dueño, sube al Coordinador. Él lo devuelve con plazo nuevo o lo investiga.
- Si vuelve a vencer con el Coordinador, sube al Encargado de Sucursal. Él lo toma o lo devuelve con plazo.
- Si vuelve a vencer, sube a la Directiva.
- Cada subida queda anotada. El que recibe el caso se entera por el bot.
- Lo calcula el cierre, que ya lleva la edad de cada caso en horas hábiles.

En la maqueta se ve en las vistas 3, 4, 5 y 6: cada caso vencido trae su escalera y, al tocarlo, su historia.

## El Coordinador es el auditor

- Recibe los casos vencidos.
- Investiga las diferencias sin causa. Tiene 3 días hábiles.
  - «Causa encontrada» devuelve el caso al dueño.
  - «Pérdida confirmada» lo pasa a la Directiva.
- Cada semana revisa 5 casos cerrados, elegidos al azar: «Conforme» o «Con observación».
- Ve los patrones: qué artículos se repiten y qué señales hay en los datos.
- Ve RD$. No firma.
- Todavía no puede ver patrones por persona. Llegan cuando la Fase 0 registre al usuario en cada acción.

## El responsable es una persona

- Cada caso tiene un dueño con nombre, no un área.
- La hoja `WMS_Mando_Areas` dice quién es el dueño de cada área en cada almacén.
- La lista de dueños (D4) sigue pendiente. La da el dueño del WMS.

## Las acciones de un caso

Son las de la etapa 8, pasadas de Telegram al WMS:

| Botón | Qué pide | Qué pasa después |
|---|---|---|
| «Ajustado en el SIC» | El número del documento | La revisión siguiente lo busca en el SIC. Si existe y cuadra, el caso se cierra |
| «Recontar» | Quién recuenta | Lo hace otra persona, a ciegas. Si cuadra, el caso se cierra |
| «Justificar» | El motivo | Lo aprueba otra persona, según el monto |

## Las siete vistas

Una portada por nivel. Cada una contesta «qué hago ahora».

| # | Vista | Lo que lleva |
|---|---|---|
| 1 | **Operario** (teléfono) · «Mi día» | Lo que tiene que contar ahora, con su plazo y el botón «Empezar a contar». Lo que sigue y lo que terminó hoy. Sin casos ni montos |
| 2 | **Asistente** | Por asignar, con un selector que no trae a quien contó el primero. En curso, con avance y «Reasignar». Quién tiene qué. Cómo venimos. Sin montos |
| 3 | **Encargado de Almacén** | Esperan tu firma, sin RD$. Por resolver, con plazo y los tres botones. Salieron de tus manos. En comprobación. Rezago. Al lado: conteos de hoy, cómo avanza el almacén, el almacén frente a la meta y quién firma qué |
| 4 | **Coordinador** | Investigaciones sin causa. Te subieron por vencidos. Muestras de casos cerrados. Al lado: los artículos que más se repiten, las señales y lo que todavía no se puede ver. Con RD$ y sin botón de firmar |
| 5 | **Encargado de Sucursal** | Esperan tu firma, con RD$ y el motivo por el que le llegó. Subieron por vencidos. Lo que espera a la Directiva. Al lado: el dinero de la sucursal, la sucursal frente a la meta y quién firma qué |
| 6 | **Directiva** | Una frase con la situación. Pérdida abierta, por cerrar y merma del año, en grande y por separado. Esperan tu decisión. Por sucursal. Dónde se va el dinero. Ajuste neto por mes |
| 7 | **Admin · Repartir** | Un cuadro de área por almacén con cuántos casos, cuánto rezago y el más viejo de cada celda. Asignación en bloque. La tanda del rezago con su plazo. Cómo se mueven los casos. Sin listas largas |

**Cómo está hecha la maqueta:**

1. Arriba, una frase con lo de hoy y tres números que le importan a ese nivel.
2. La bandeja se agrupa por la próxima acción: firmar, resolver, salieron de tus manos, en comprobación. Dentro, por plazo.
3. Cada fila dice qué pasó, el producto o documento, la diferencia, de quién es y qué hacer. El botón va en la fila.
4. El rojo es solo para lo que vence hoy o ya venció.
5. Las cifras van a la derecha, con números del mismo ancho.
6. El rezago va en su propia pila. La portada enseña cómo se mueven los casos.
7. Va dentro del WMS de hoy: su menú lateral y su tipografía (Segoe UI).
8. A ancho de teléfono las columnas se apilan y las tablas se desplazan dentro de su caja. La del Operario está hecha
   para teléfono.
9. «Ver como» solo existe en la maqueta. En el WMS cada usuario entra a la portada de su nivel.

El menú de hoy no tiene un título «Análisis»: Dashboard va suelto, arriba. La maqueta le pone ese título a Dashboard y
a Centro de mando.

## Las auditorías que entran

Son las del cierre. Así las reparte hoy por área (cierre de las 4:08 p. m.):

| Área | Lo que ve la persona | Reglas | Casos | Críticos |
|---|---|---|---|---|
| Inventario | Conteo con diferencia que no llegó al SIC, ajuste tardío, conteo abierto, ajuste que no se puede auditar, cruce de códigos que no cuadra, saldo negativo, préstamo sin saldar, registro con fecha de atrás | R12, R10, R08, R03, R11, R15 | 139 | 60 |
| Logística | Compra sin recepción en el WMS, Logística no confirmó, registrada antes de llegar, recepción cancelada con entrada | R04 | 101 | 54 |
| Sistemas | La existencia no cuadra con el kárdex | R13 | 34 | 15 |
| Facturación | Despacho sin factura, sobreventa, devolución sin reingreso | R06, R07 | 23 | 11 |
| Despacho | Envío de ruta abierto o cerrado sin reverso | R05 | 6 | 2 |
| Almacén | Traslado sin recibir o recibido tarde | R02 | 3 | 1 |
| **Total** | | | **306** | **143** |

- Aparte, **16 casos esperan una decisión de la Directiva**: compras del 202 sin recepción en el WMS, RD$ 3.31 M.
- **206 de los 306 son rezago.** El más viejo es del 02/10.
- **Nacen 23 casos por día hábil. 15 se cierran solos y quedan 8.** «Se cierran solos» quiere decir que la revisión deja
  de encontrar el problema. En mi plan anterior dije «nacen 8»: eran los que quedaban abiertos.
- Las reglas del servicio de recepción (R16 a R26) siguen en pausa.

## Cómo viaja el dato

```text
SIC y WMS ─► Cierre (revisa cada 30 min) ─► archivo en Drive ─► WMS: Centro de mando
                  ▲        │                                        │ dueño, firma y qué se hizo
                  │        └─► Bot: avisa y reparte                 ▼
                  └────────── copia del WMS a Drive (la de siempre, cada 10 min)
```

- **El cierre no escribe en las hojas de trabajo del WMS.** Deja un archivo en Drive y el WMS lo carga en hojas suyas.
- **Lo que hace la gente se guarda en el WMS** y le llega al cierre con la copia de siempre. Con eso el cierre comprueba,
  cierra, sube los vencidos y le dice al bot a quién avisar.
- **Si la laptop está apagada,** la pantalla abre igual y dice de cuándo son los datos.

| Hoja | Qué guarda | Quién la escribe | ¿Sale en la copia a Drive? | Etapa |
|---|---|---|---|---|
| `WMS_Alertas` | Un renglón por caso: qué pasó, almacén, área, plazo, nivel donde está y monto | El WMS, al cargar el archivo | No: es salida del cierre | M1 |
| `WMS_KPI_Diario` | La foto diaria de cada indicador | El WMS, al cargar el archivo | No | M1 la hoja; M4 la historia |
| `WMS_Usuarios` (columna «Nivel») | El nivel de cada usuario | «Usuarios y roles» | Sí. Se declara en el cierre en el mismo cambio | M1 |
| `WMS_Mando_Areas` | Quién es el dueño de cada área en cada almacén | Solo el Admin | Sí, declarada en el cierre | M2 |
| `WMS_Casos` | Dueño, qué se hizo, motivo, firma y subidas | El WMS, con lo que hace la gente | Sí, declarada en el cierre | M2 |
| `WMS_Auditoria` | Quién hizo qué y cuándo. Solo se agrega | El WMS | La crea la Fase 0. Hay que avisar antes de crearla | Fase 0 |

Lo que encontré al leer el cierre: una columna nueva **al final** de una hoja no rompe la carga. En medio, o con otro
nombre, el cierre rechaza la instantánea entera. Está explicado en [choques_fase0.md](choques_fase0.md).

## El bot: solo avisa y reparte

| Aviso | Cuándo | A quién |
|---|---|---|
| Tu lista | Cada mañana | A cada dueño |
| Nuevo crítico | Al nacer | Al dueño, por área y almacén |
| Vence mañana | Un día antes del plazo | Al dueño |
| Te subió un caso vencido | Al vencer | Al que lo recibe: el nivel siguiente |

- A lo más 4 avisos por persona al día. Lo demás espera a la lista de mañana.
- Una semana de marcha blanca: todo le llega solo al Admin.
- Los textos se enseñan antes de encenderlo.
- Los PDF del final del día siguen igual.

## El orden

| Etapa | Quién | Qué queda funcionando | Estimado |
|---|---|---|---|
| **Fase 0 · Seguridad y trazabilidad** | Otra persona del equipo | Nadie llama al servidor sin sesión. Cada acción queda anotada. Las escrituras llevan candado | La pone quien la hace |
| **M1 · Ver** | Yo | El cierre publica. El WMS enseña la portada de cada nivel, solo para mirar: casos por plazo, rezago aparte, cómo se mueven los casos y los indicadores del cierre. La columna «Nivel» | 2 semanas |
| **M2 · Dueño y cierre** | Yo | Dueños y «Repartir». Las tres acciones. Firmar. Los casos vencidos suben. El Coordinador investiga. La tanda del rezago. El cierre comprueba y cierra | 3 a 4 semanas |
| **M3 · El bot avisa y reparte** | Yo | Los cuatro avisos, con marcha blanca | 1 semana, más lo de n8n |
| **M4 · Indicadores y Directiva** | Yo | Los indicadores de conteo calculados cada día, con meta e historia. La portada de la Directiva completa. Las muestras semanales del Coordinador | 2 semanas |
| **Transportación** | Se planifica aparte | Vive dentro del Centro de mando, en su propia etapa después de M4. El chofer registra en Pants Móvil. El WMS no tiene vista de chofer | — |

- **M1 puede empezar sin esperar a la Fase 0** (D2). No tiene acciones de personas. Valida la sesión con lo que el WMS
  ya usa hoy en el Dashboard y en «Usuarios y roles», y pasa a `_sesion_` el día que exista.
  - Lo único que se escribe en M1: el archivo del cierre, que lo carga un disparador con candado, y el nivel de cada
    usuario, que se guarda con la función que ya existe en «Usuarios y roles» (con su sesión, su candado y su bitácora).
- **M2 espera el contrato de la Fase 0:** `_sesion_`, una línea en `WMS_Auditoria` por cada acción y escritura con
  candado (LockService). Si al llegar a M2 no existe, lo digo y paro.
- **Yo no cierro ni renombro funciones que ya existen.** Toda función nueva nace con ese contrato.
- **Recepción (D9):** una sola regla para todo. El servicio de recepción adopta la misma escala, las mismas firmas y los
  mismos montos. Ese cambio va en otro prompt. Las Fases 1 y 3 del paquete no se construyen en el WMS.
- Las vistas 1 y 2 están dibujadas, pero no tienen etapa. Dependen de asignar conteos a una persona y de saber quién
  contó. Está en las preguntas abiertas.
- Los estimados son de trabajo. No cuentan la espera de pruebas ni de decisiones.
- Cada etapa: textos o maqueta primero, pruebas en verde, commit. Al original, solo con «súbelo al original».

## Lo que comprobé del paquete

- **Seguridad: cierto.** El WMS original se sirve sin cuenta de Google y 527 de sus 603 funciones se pueden llamar sin
  sesión. No lo probé contra producción. Proteger el servicio del SIC es de TI.
- **El paquete no conoce el cierre, el bot ni el servicio de recepción.** Por eso el motor no se reescribe en Apps Script.
- **El código de hoy es el del paquete.** El 24/11 bajé el WMS original: es igual a la versión 140 y a la copia del
  paquete. Nadie lo ha cambiado.

## Riesgos

- **Dos manos en el mismo código.** La Fase 0 y M1 a M4 tocan los mismos archivos. La lista está en
  [choques_fase0.md](choques_fase0.md).
- **`WMS_Auditoria` sin declarar.** El día que la Fase 0 la cree, el cierre deja de cargar el WMS si no se avisó antes.
- **Los montos fuera del Centro de mando.** 14 de los 23 usuarios son ADMIN y por su rol ven RD$ en el Dashboard y en
  los reportes.
- **El primer día.** Hay 14 casos vencidos que no son rezago. Según desde cuándo corra el plazo, suben al Coordinador
  el primer día.
- **«Nuevo crítico» avisa de más.** Nacen 7 u 8 críticos por día hábil y más de la mitad se cierra sola.
- **La laptop.** La detección depende de ella hasta que el cierre se mude al servidor. La pantalla dice la hora del dato.
- **El servicio del SIC.** Su protección es de TI. Sin eso, cerrar el WMS deja la puerta de atrás abierta.

## Decisiones tomadas (24/11)

| # | Decisión | Cómo quedó |
|---|---|---|
| D1 | Dónde se calculan las auditorías | En el cierre. Se publican al WMS por un archivo en Drive |
| D2 | Qué va primero | M1 puede empezar sin esperar a la Fase 0. M2 espera su contrato. La Fase 0 la hace otra persona |
| D3 | Quién reparte y quién ve montos | Reparte el Admin (usuarios 1 y 2). Ven RD$ los niveles 4, 5 y 6. No los ven los niveles 1, 2 y 3 |
| D5 | El rezago | Una sola tanda, con plazo propio y sin avisos de vencido |
| D6 | Quién publica en el original | Se prueba en el clon. Al original solo con «súbelo al original» |
| D7 | Si alguien más programa sobre el WMS | Sí: la Fase 0 la hace otra persona del equipo |
| D8 | Plazos y firmas | Asignar en 48 horas y resolver en 7 días, por tipo de caso. Firmas: RD$5,000, RD$25,000 y más. Coordinador: 3 días hábiles |
| D9 | Recepción | Una sola regla. El servicio adopta la escala, las firmas y los montos, en otro prompt |

## Decisiones que necesito

| # | Decisión | Qué falta |
|---|---|---|
| D4 | Quién es el dueño de cada área en cada almacén | La lista, con una persona por celda. La da el dueño del WMS. Hoy son 18 celdas: 6 áreas por 3 edificios |

## Lo que no entra en este plan

- Reportes nuevos.
- Escribir en el SIC.
- Las Fases 1 y 3 del paquete en el WMS (conteo confiable y agenda de recepción).
- Cambiar el servicio de recepción: va en otro prompt.
- Cerrar, renombrar o privatizar funciones que ya existen: es la Fase 0.
- Encender el bot o cambiar sus textos.

## Preguntas abiertas

No las decido yo. Una por línea.

**La escala y los permisos**

1. ¿Qué nivel tienen los usuarios 1 y 2, además de ser Admin?
2. 14 de los 23 usuarios son ADMIN y ven RD$ en el Dashboard y en los reportes. Si uno de ellos es Encargado de Almacén, no verá RD$ en el Centro de mando pero sí en lo demás. ¿Se les cambia el rol, se les quita el permiso de montos o se deja?
3. ¿El Encargado de Almacén puede ver los topes de firma (RD$5,000 y RD$25,000)? La referencia los enseña en su portada. La lista de cierre pide cero RD$ en las vistas 1 a 3, así que los quité.
4. El nivel 4 son dos puestos: Coordinador de Operaciones y Coordinador de BI. ¿Ven y reciben lo mismo, o cada uno lo suyo?
5. ¿Qué almacenes cubre cada Encargado de Sucursal? El 101 y el 102 son un mismo edificio.
6. ¿El Centro de mando se abre a quien tiene un nivel, o además hay que marcarlo en sus pantallas («Usuarios y roles»)?

**Los dueños**

7. 158 de los 306 casos no son del almacén: Logística (101), Sistemas (34) y Facturación (23). ¿Su dueño entra a la escala como nivel 3, o esos casos también son del Encargado de Almacén? ¿A quién le suben cuando vencen?
8. El cierre reparte hoy en seis áreas. La etapa 8 tenía siete, con Compras y Traslados aparte. ¿Cuál lista queda?
9. ¿Un Asistente puede ser dueño de casos, o solo asigna conteos? La referencia le pone casos.

**Los plazos**

10. ¿Los 7 días y las 48 horas son hábiles? El cierre cuenta todo en días hábiles y así saqué las cuentas.
11. ¿Desde cuándo corre el plazo: desde que la revisión detecta el caso, o desde que tiene dueño? Hoy hay 14 casos vencidos que no son rezago.
12. ¿Cuánto plazo tienen el Coordinador, el Encargado de Sucursal y la Directiva cuando les sube un caso? Para investigar son 3 días hábiles. Para lo demás no está dicho.
13. ¿Qué plazo lleva la tanda del rezago?
14. Mientras un caso espera un recuento o una firma, ¿el plazo sigue corriendo?
15. ¿Qué pasa con un caso que la Directiva tampoco decide? Es el último nivel.

**Los conteos (vistas 1 y 2)**

16. Las vistas 1 y 2 necesitan conteos asignados a una persona, saber quién contó y un recuento hecho por otra persona a ciegas. Hoy «Mis Tareas» enseña todas las tareas del almacén y el WMS no guarda quién contó. Eso es la Fase 1 del paquete, que no se construye en el WMS. ¿En qué etapa entra y quién lo hace?
17. ¿«Mi día» del Operario vive en el WMS, o en la mini app del servicio de recepción? Las recepciones se van a contar en la mini app.
18. ¿Cuántos recuentos antes de abrir un caso? La referencia dice uno. El paquete dice dos. Hoy el WMS permite tres y el tope no se cumple.

**Los casos**

19. «Justificar» pide un motivo, con la lista de la etapa 8. Las firmas enseñan una causa, con la lista del paquete. ¿Es una sola lista?
20. «Nuevo crítico» avisa al nacer, pero más de la mitad de los críticos se cierra sola. ¿El aviso espera a que el caso siga abierto unas horas?
21. Las 16 compras del 202 que esperan política: ¿es una sola decisión para las 16, como la dibujé, o una por caso?
22. La referencia dice «compras del 202 y de Optimar». La excepción de Optimar se cerró el 06/10 y hoy no tiene casos. ¿Vuelve?

**Los indicadores**

23. Tres indicadores de la referencia no están en el catálogo de 20 del paquete: líneas que nadie contó, casos críticos vencidos y casos con responsable. ¿Entran, con las metas 0, 0 y 100 %?
24. «Merma neta del año» son 11 meses, de dic-25 a nov-26. ¿Se enseña el año calendario, 12 meses corridos o desde el arranque?
25. Los indicadores de conteo los calculó una vez un guion del paquete. Propongo que el cierre los calcule cada día en M4. ¿Hasta entonces se enseña la línea base fija?

**El trabajo en paralelo**

26. La Fase 0 y M1 a M4 tocan los mismos archivos. ¿Quién sube primero y quién publica cada subida? Mi propuesta está en `choques_fase0.md`. Falta el acuerdo.
27. ¿El menú lleva el título «Análisis»? Hoy no existe: Dashboard va suelto.
