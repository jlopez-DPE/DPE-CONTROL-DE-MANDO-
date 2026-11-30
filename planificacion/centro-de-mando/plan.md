# Centro de mando en el WMS · plan v2 (24/11/2026)

**Estado al 25/11/2026: el plan, la maqueta y `choques_fase0.md` tienen visto bueno.**

- **M1 «Ver» está en el clon desde el 25/11/2026** (implementación V40, versión 126 desde el 26/11, ya con las decisiones de esa tarde)
  y el cierre de la laptop publica en cada revisión. Falta lo que solo se puede mirar dentro del clon: está en «Cómo
  quedó M1».
- M2, M3 y M4 no están programados. Al original no ha subido nada.
- Lo decidido el 25/11 está al final, en «Decidido el 25/11/2026», «Decidido el 25/11/2026, por la tarde» y «Decidido el
  25/11/2026, al final de la tarde». Lo del 26/11, en «Decidido el 26/11/2026».

| Entregable | Archivo |
|---|---|
| Maqueta con las 7 vistas (se puede tocar; arriba está «Ver como») | [maqueta.html](maqueta.html) |
| Una foto por vista | `maqueta_v2_1_operario.png` a `maqueta_v2_7_repartir.png` |
| De dónde sale cada número y cada lista | [datos_por_vista.md](datos_por_vista.md) |
| Lo que no debe renombrar quien haga la Fase 0, y lo que M1 ya tocó | [choques_fase0.md](choques_fase0.md) |
| M1: las cifras de cada portada contra el cierre de la misma hora | [cotejo_m1.md](cotejo_m1.md) |
| M1: una foto por portada, ancha y de teléfono (con datos reales; fuera de git) | `m1_3_encargado_almacen.png` a `m1_7_repartir.png`, y las mismas con `_390` |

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
| **M1 · Ver** | Yo | El cierre publica. El WMS enseña cinco portadas, solo para mirar (3, 4, 5, 6 y Admin · Repartir): casos por plazo, rezago aparte, cómo se mueven los casos y los indicadores del cierre. La columna «Nivel». **Hecho en esta PC el 25/11; falta subirlo al clon** | 2 semanas |
| **M2 · Dueño y cierre** | Yo | Dueños y «Repartir». Las tres acciones. Firmar. Los casos vencidos suben. El Coordinador investiga. La tanda del rezago. El cierre comprueba y cierra | 3 a 4 semanas |
| **M3 · El bot avisa y reparte** | Yo | Los cuatro avisos, con marcha blanca | 1 semana, más lo de n8n |
| **M4 · Indicadores y Directiva** | Yo | Los indicadores de conteo calculados cada día, con meta e historia. La portada de la Directiva completa. Las muestras semanales del Coordinador | 2 semanas |
| **Transportación** | Se planifica aparte | Vive dentro del Centro de mando, en su propia etapa después de M4. El chofer registra en Pants Móvil. El WMS no tiene vista de chofer | — |

- **M1 se hizo sin esperar a la Fase 0** (D2). No tiene acciones de personas. Valida la sesión con lo que el WMS
  ya usa hoy en el Dashboard y en «Usuarios y roles», y pasa a `_sesion_` el día que exista.
  - **Al original llega solo después de la primera tanda de la Fase 0** (25/11): el original se sirve sin cuenta y M1
    enseña pérdidas caso por caso.
  - Lo único que se escribe en M1: el archivo del cierre, que lo carga un disparador con candado, y el nivel de cada
    usuario, que se guarda con la función que ya existe en «Usuarios y roles» (con su sesión, su candado y su bitácora).
- **M2 espera el contrato de la Fase 0:** `_sesion_`, una línea en `WMS_Auditoria` por cada acción y escritura con
  candado (LockService). Si al llegar a M2 no existe, lo digo y paro.
- **Yo no cierro ni renombro funciones que ya existen.** Toda función nueva nace con ese contrato.
- **Recepción (D9):** una sola regla para todo. El servicio de recepción adopta la misma escala, las mismas firmas y los
  mismos montos. Ese cambio va en otro prompt. Las Fases 1 y 3 del paquete no se construyen en el WMS.
- Las vistas 1 y 2 están dibujadas, pero **no se construyen en el WMS** (25/11): «Mi día», el conteo a ciegas, el recuento
  por otra persona y quién contó viven en la mini app del servicio de recepción. Van en el prompt del servicio.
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

## Decidido el 25/11/2026

Lo decidió la dirección del proyecto. Contesta las 27 preguntas que este plan tenía abiertas el 24/11.

**La escala y los permisos**

| # | La pregunta del 24/11 | Cómo quedó |
|---|---|---|
| 1 | ¿Qué nivel tienen los usuarios 1 y 2? | Son los únicos Admin. Ven «Repartir» y pueden abrir cualquier portada en lectura |
| 2 | Los otros 12 usuarios con rol ADMIN | Los limpia el dueño del WMS en «Usuarios y roles». Yo no lo hago |
| 3 | ¿El Encargado de Almacén ve los topes de firma? | No. Los niveles 1 a 3 no reciben RD$ ni los topes de firma |
| 4 | Los dos Coordinadores | El de Operaciones recibe los vencidos. El de BI, los patrones y las muestras |
| 5 | Almacenes de cada Encargado de Sucursal | Pendiente, con D4. M1 usa la columna de almacenes de `WMS_Usuarios` |
| 6 | ¿Se abre por nivel o por pantallas? | Por nivel. Un usuario sin nivel no lo ve |

**Los dueños**

| # | La pregunta del 24/11 | Cómo quedó |
|---|---|---|
| 7 | Los casos que no son del almacén | El dueño de Logística, Sistemas o Facturación cuenta como nivel 3 de su área: resuelve, no firma ajustes |
| 8 | ¿Seis áreas o siete? | Las 6 del cierre |
| 9 | ¿El Asistente es dueño de casos? | No |

**Los plazos**

| # | La pregunta del 24/11 | Cómo quedó |
|---|---|---|
| 10 | ¿Días hábiles? | Sí: de lunes a viernes |
| 11 | ¿Desde cuándo corre el plazo? | Desde que se detecta el caso. Vencido: más de 7 días hábiles. Lo abierto el día del arranque entra a la tanda del rezago |
| 12 | El plazo de quien recibe un caso que sube | 3 días hábiles cada nivel. La firma, 2 |
| 13 | El plazo de la tanda del rezago | 20 días hábiles |
| 14 | ¿El plazo corre durante un recuento? | Sí: el recuento no detiene el plazo |
| 15 | Lo que la Directiva no decide | Queda marcado y sale en el resumen semanal |

**Los conteos (vistas 1 y 2)**

| # | La pregunta del 24/11 | Cómo quedó |
|---|---|---|
| 16 y 17 | ¿Dónde se cuenta? | En la mini app del servicio de recepción: «Mi día», el conteo a ciegas, el recuento por otra persona y quién contó (recepciones y cíclicos). Las vistas 1 y 2 no se construyen en el WMS |
| 18 | ¿Cuántos recuentos antes de abrir un caso? | Uno, hecho por otra persona |

**Los casos**

| # | La pregunta del 24/11 | Cómo quedó |
|---|---|---|
| 19 | ¿Una sola lista de causas? | Sí: la del paquete más los motivos de la etapa 8 |
| 20 | El aviso «Nuevo crítico» | Va en la lista de la mañana. Al momento, solo si pasa de RD$25,000 |
| 21 | Las 16 compras del 202 sin recepción | Una sola decisión de la Directiva (RD$3.31 M) |
| 22 | La excepción de Optimar | No vuelve |

**Los indicadores**

| # | La pregunta del 24/11 | Cómo quedó |
|---|---|---|
| 23 | Tres indicadores fuera del catálogo | Entran: líneas sin contar (meta 0), críticos vencidos (meta 0) y casos con responsable (meta 100 %) |
| 24 | La merma neta | Los últimos 12 meses |
| 25 | La línea base | Se enseña fija, con su fecha, hasta M4 |

**El trabajo en paralelo**

| # | La pregunta del 24/11 | Cómo quedó |
|---|---|---|
| 26 | Quién sube y quién publica | Un solo publicador del original: el dueño del WMS, o yo cuando él diga «súbelo al original». M1 llega al original después de la primera tanda de la Fase 0 |
| 27 | El título «Análisis» | Sí: el menú tiene «Análisis», con Dashboard y Centro de mando |

## Decidido el 25/11/2026, por la tarde

Lo decidió la dirección del proyecto, con M1 ya en el clon. Contesta las preguntas que salieron al construirlo.

| # | La pregunta | Cómo quedó |
|---|---|---|
| 1 | El nivel 3 ve la merma de su almacén en porcentaje | Se queda. Un porcentaje no revela montos |
| 2 | Los dos Coordinadores ven la misma portada | En M1, sí. En M2 se separan en `WMS_Mando_Areas` (quién recibe los vencidos de cada edificio), no con el nivel |
| 3 | Los niveles 3 a 6 entran directo a su portada | Sí. El menú sigue igual |
| 4 | Los tres botones del cargador | Se quedan, solo para el Admin, abajo, en una sección «Mantenimiento» cerrada. No van en la portada |
| 5 | «Críticos vencidos» con o sin el rezago | **Sin el rezago**, con meta 0. El rezago va aparte, con el avance de su tanda |
| 6 | Quién crea el disparador en el original | El dueño del WMS, a mano, el día que suba M1. Los pasos están en la guía. Antes se prueba en el clon esa vía de la guardia |
| 7 | Los niveles 1 y 2 | No ven el botón: su día está en la mini app |

## Decidido el 25/11/2026, al final de la tarde

Segunda tanda de la dirección, con el informe de M1 en la mano. Lo que cada decisión pide y cómo está.

| # | La decisión | Cómo está |
|---|---|---|
| 1 | **Valoración:** el monto de un faltante es lo que costará su ajuste en el SIC. Antes de cambiar, comparar contra ajustes de verdad. Se revalora lo abierto; lo cerrado queda igual. El primer PDF y el primer mensaje lo avisan | Comparado: el SIC le pone a un ajuste el costo del maestro de artículos (`CostoUltimo`); mi propuesta (el último costo que no sea de una compra) acierta menos que el método de antes y no se usó. **Escrito, probado y apagado** (`valor.costo_fuente`): falta el visto bueno al método y a la línea de aviso. Detalle: `cierre_semanal/DICCIONARIO_DATOS.md`, sección 19 |
| 2 | **Latido:** encenderlo; mientras la recepción esté en pausa, que no la reporte como falla | El latido ya no reporta la recepción en pausa. **No se pudo encender:** faltan el flujo de salud en n8n, sus dos valores en el `.env` y a quién avisar (`destinatarios.json`). La tarea la registra `programar_latido.ps1`, como administrador. Sección 20 del diccionario |
| 3 | **Corte de la escritura:** jueves 26/11, en la vuelta de las 12:38 p. m., con el latido encendido; ese rato, archivo roto y dato de más de una hora | **Hecho el 26/11 sin el latido** (de 11:59 a. m. a 12:36 p. m.): las dos pruebas pasaron (ver «Cómo quedó M1»). Falta el otro corte, con el latido encendido, para ver el aviso |
| 4 | **Tiempo de apertura:** aceptado para M1. No se quita la relectura de usuarios. La medición del tamaño del código, a `choques_fase0.md` | Hecho: sección H de [choques_fase0.md](choques_fase0.md). **La llamada vacía, medida el 26/11: 3.7 y 3.3 segundos** (0.7 y 0.8 en el servidor) |
| 5 | **Repositorio:** revisar toda la historia antes del primer push y sacar lo que no deba ir | Revisado: `planificacion/etapa-08/revision-secretos-2026-11-25.md`. Faltan la dirección del repositorio y la firma (llegaron en blanco) |
| 6 | **«Cifras para el cotejo»** se queda, solo Admin, en «Mantenimiento» | Así está |
| 7 | **`WMS_Diferencias` y `WMS_OC_Enlaces`:** declararlas o excluirlas en el cierre | Excluidas (`extraer_wms.py`, `IGNORAR`) y anotadas en la tabla D de `choques_fase0.md` |

## Decidido el 26/11/2026

Tercera tanda de la dirección, con el informe de la tarde del 25/11.

| # | La decisión | Cómo está |
|---|---|---|
| 1 | **Valoración:** encenderla con el costo del maestro (`CostoUltimo`), hoy, en una vuelta distinta de la del corte | **Encendida el 26/11/2026 a las 9:59 a. m.** (`valor.costo_fuente` = `maestro`). La vuelta de las 10:24 a. m. revaloró: **la pérdida abierta quedó en RD$ 989,346** (al kárdex sería 1,048,424: −59,078, lo esperado) y el paquete del bot salió con la línea de aviso. Quedan 185 renglones abiertos de otro tipo (compras sin recibir, despachos, traslados) con el costo de la última vez que se miraron: RD$ 11 mil en total; las vueltas de media hora no los vuelven a ver. **A las 6:10 p. m. salió el primer gerencial del día con la línea de aviso, pero sin la frase «Solo por eso la pérdida abierta baja RD$ …»:** a esa hora los dos costos daban la misma pérdida abierta (RD$ 989,346). La diferencia de la mañana (59,078; a las 5:54 p. m. todavía 56,375) desapareció al cargarse el kárdex del día: el último movimiento de los 56 artículos con faltante abierto ya traía el costo del maestro. La línea se calcula al armarla y no dice un monto que a esa hora es cero. El aviso sale una sola vez y ya salió. **De los 185 renglones quedan 114** con un costo anterior (R04: 96, R06: 15, R03: 2, R02: 1): los mismos RD$ 11,137; son de semanas que la vuelta de las 6:10 (cinco semanas) no vuelve a mirar |
| 2 | **Valor del inventario:** el mismo criterio, el mismo día. Un solo costo en todo el cierre | Hecho: `dinero.valor_inventario` usa el mismo costo. Con la foto del 26/11: de RD$ 66.9 M a 61.6 M (−7.9 %); el % de merma (faltantes sin resolver sobre el inventario), de 1.94 % a 2.01 %. **Corrección de las 6:25 p. m.: esas cifras eran de las 10:24 a. m. y no duran.** Con el kárdex del día ya cargado, la misma existencia (foto del 25/11) vale RD$ 61.69 M al maestro y RD$ 61.86 M al kárdex: 0.3 % de diferencia, no 7.9 % (con la foto del 26/11: 58.96 M y 59.13 M). El costo del maestro casi no se movió; el del kárdex bajó RD$ 5 M en ocho horas, porque depende de cuál fue el último movimiento de cada artículo (una compra lo sube; la venta siguiente lo devuelve). Eso es lo que el cambio quita: el valor ya no salta. Pero «el inventario baja 7.9 %» no es el efecto del cambio: fue la foto de una mañana |
| 3 | **La línea de aviso,** con las palabras de la dirección | Hecho, palabra por palabra; la fecha y el monto se calculan al armarla. Va en el primer gerencial del día que salga, en su mensaje y, hasta entonces, en lo que contesta el bot. El pie de los gerenciales dice «SIC» |
| 4 | **Corte:** hoy a las 12:38 p. m., aunque el latido no esté. Archivo roto y dato de más de una hora en el clon. Con el latido encendido, otro corte solo para ver el aviso | **Hecho, de 11:59 a. m. a 12:36 p. m.** (se adelantó a pedido de quien opera el WMS). Las dos pruebas pasaron dentro del clon; la vuelta de las 12:24 no publicó y el resto de la vuelta corrió normal. Ver «Cómo quedó M1». Queda el otro corte, con el latido |
| 5 | **Repositorio:** los nombres de pila se quedan en la historia. Confirmar que no hay chats de Telegram, teléfonos ni correos de personas y que `destinatarios.json` está fuera. Después, push | Confirmado sobre 711 versiones de archivos: ningún chat (solo el de ejemplo), ningún correo ni teléfono de una persona, y `destinatarios.json` nunca estuvo en la historia. Sí están el correo y el teléfono de contacto de la empresa (`turnos/parametros/empresa.json`, decidido el 13/11). **Sin push:** la dirección del repositorio y la firma llegaron en blanco por tercera vez |
| 6 | **La PC se suspendió la noche del 25/11:** ¿`energia_pc.ps1` lo impide con el cargador conectado? | Sí lo impide enchufada (ni por tiempo sin uso ni al cerrar la tapa), y nunca se ha corrido en esta PC. Pero esa noche no estaba enchufada: se cerró la tapa a las 7:54 p. m. con batería, y con batería el guion no cambia nada, a propósito |
| 7 | **Latido:** los pasos en n8n y las dos variables del `.env` | Dados: `N8N_SALUD_WEBHOOK` y `N8N_SALUD_TOKEN`. Los pasos, en `cierre_semanal/n8n/README.md`, «Importarlo» |

### La Fase 0 cambió de manos (26/11/2026)

- **Ya no la hace otra persona.** La hago yo, con el dueño del WMS, que es el único que publica en el original.
- **Primera tanda: cerrar la puerta del servidor.** Plan con visto bueno el 26/11 (`planificacion/fase-0/tanda-1-plan.md`).
  Hecha en el repositorio, un commit por cambio. En el clon desde el 26/11 a las 12:01 p. m. (V40; versión 128 desde
  las 12:58 p. m.). La prueba dentro del clon pasó ese día: `planificacion/fase-0/tanda-1-resultados.md`.
- **Qué quedó privado, qué lleva guardia y qué pasa a la segunda tanda:** `choques_fase0.md`, sección I.
  - Privadas: `ejecutarConsultaSQL_`, `getDbConfig_`, `exportarInstantanea_`, `exportarHoja_`, `getEmailsPorAlmacen_`,
    `sincronizarMaestrosDesdeSQL_`, `configurarConexionSIC_` y las 34 `getReporte*_`.
  - Con guardia: `exportarInstantaneaADrive` (su disparador), `wrapperSincronizacionSQL` y `menuConfigurarConexionSIC`
    (el menú del libro), y `getReporteSeguro` (la lista y una sesión viva).
  - A la segunda tanda: `enviarHojaConteoManual`, las funciones de disparador y el resto de las públicas, con la sesión
    que se renueva con cada uso (`planificacion/fase-0/tanda-2-notas.md`).
- **Al original no sube todavía** (ver abajo, mediodía del 26/11): ni la tanda 1 ni M1.

### Decidido el 26/11/2026, al mediodía

| # | La decisión | Qué cambia |
|---|---|---|
| 1 | **Nada sube al original hasta que el Centro de Mando esté completo.** La tanda 1 se queda en el clon; el paquete del original no se arma todavía; las fotos del original ya no corren prisa | Antes: M1 subía al original después de la tanda 1 (decisión 26 del 25/11). Ya no. `tanda-1-plan.md` corregido |
| 2 | **M2 lo prueba una sola persona, sin piloto.** El clon sigue cerrado a la cuenta de su dueño. `prepararClon`, `anonimizarUsuarios` y `olvidarOrigenDelClon` necesitan guardia antes de que alguien más entre al clon | Anotado en `planificacion/fase-0/tanda-2-notas.md` |
| 3 | **El % de margen del Kárdex cuenta como monto:** solo lo ve quien ve montos. Va en la tanda 2 de la Fase 0 | Anotado en `tanda-2-notas.md` |
| 4 | **La prueba de la tanda 1 dentro del clon** (las tres partes) se hace esta semana, y sus resultados llegan después | **Hecha el mismo 26/11: las tres partes pasaron** (`planificacion/fase-0/tanda-1-resultados.md`). Queda mirar la copia a Drive de esa noche |
| 5 | **Después de esa prueba, el plan de la tanda 2:** la sesión que se renueva con el uso, `_sesion_` en todas las funciones públicas, y `WMS_Auditoria` con `CasoID` y candados. Plan primero, sin programar | **Plan escrito el 26/11, para visto bueno:** `planificacion/fase-0/tanda-2-plan.md`. Nada programado |

## Cómo quedó M1 (25/11/2026)

- **El cierre publica** `centro_mando.json` en cada revisión, completo o nada. Si no puede escribir, la vuelta termina con
  error y el latido lo lleva. Detalle: `cierre_semanal/DICCIONARIO_DATOS.md`, sección 18.
- **El WMS lo carga** con un disparador propio (cada 5 minutos) en `WMS_Alertas` y `WMS_KPI_Diario`, y enseña la hora del
  dato. Con un archivo roto o de otra versión se queda con lo último bueno. Con un dato de más de una hora, cada portada
  lo avisa.
- **«Usuarios y roles»** tiene el campo «Nivel» (1 a 6 o vacío), con su bitácora.
- **El menú** tiene «Análisis», con Dashboard y Centro de mando.
- **Cinco portadas de lectura:** 3 Encargado de Almacén, 4 Coordinador, 5 Encargado de Sucursal, 6 Directiva y
  Admin · Repartir. Sin botones de acción: una línea dice en qué etapa llega lo que falta.
- **«Críticos vencidos» no cuenta el rezago** (meta 0): es lo crítico del día a día que pasó su plazo. El rezago va
  aparte en cada portada, con cuántos son críticos y el avance de su tanda. La tanda existe desde que el cierre tiene
  fecha de arranque (`mando.fecha_arranque`): los casos de antes de esa fecha que seguían abiertos ese día. Mientras
  no la tenga, la portada dice «la tanda todavía no arranca». Por ese cambio el archivo es de formato 2.
- **«Mantenimiento»:** solo el Admin, abajo y cerrada. Ahí están el estado del cargador, sus botones («Cargar ahora»,
  instalar o quitar el disparador), la señal del disparador y cuánto tardó en abrir la portada. La portada no trae
  nada de eso: se le pide al servidor al abrir la sección.
- **Las portadas quedan armadas con cada carga** (en la caché del script, con una llave que cambia en cada carga): abrir
  una no vuelve a leer las hojas de casos e indicadores. La hoja de usuarios sí se lee en cada llamada: quién es, si
  sigue activo, su nivel y sus almacenes no salen de lo guardado.
- **«Cifras para el cotejo»** (en «Mantenimiento»): las cuentas de las cinco portadas como las tiene el WMS en ese
  momento, sin casos ni productos, para copiarlas. Con ellas `cotejo_mando.py` compara las hojas de verdad con el
  cierre de la misma revisión. Sirve en el clon y servirá el día del original.
- **Lo que cuida el servidor en cada llamada:** el token, que el usuario siga activo, sus almacenes y su nivel (releídos de
  la hoja). A los niveles 1 a 3 no les manda ningún monto ni los topes.
- **Pruebas:** `pruebas_wms/mando.test.js` (el servidor), `pruebas_wms/manual/mando_local.js` (las portadas en un navegador
  sin ventana, a 1440 y a 390 px), `cierre_semanal/banco_mando.py` y el cotejo de [cotejo_m1.md](cotejo_m1.md).
- **En el clon desde el 25/11/2026:** implementación V40, versión 126 (la 120 fue la primera subida; la 121 lleva las
  decisiones de la tarde, la 122 agrega las cifras para el cotejo, la 123 es un retoque de estilo, la 124 deja las
  portadas armadas con cada carga, la 125 mide una llamada vacía y la 126, del 26/11, saca de la copia las dos hojas
  del módulo de turnos, `WMS_Diferencias` y `WMS_OC_Enlaces`). Antes de subir, el clon era igual, archivo por archivo, a su versión 118. Con M1 subió
  también la línea del exportador del 24/11 (`WMS_Usuarios_Cambios` fuera de la copia), que estaba en el repositorio y
  no en el clon. No hizo falta ningún permiso nuevo de Google.
- **La señal del disparador.** En cada disparo el cargador anota qué dijo la segunda manera de reconocerlo (la del
  sobre: la única que tendrá el original, que no puede listar sus disparadores). «Mantenimiento» lo enseña como «Señal
  del disparador: correcta». Así esa vía queda probada en el clon con un disparador de verdad.
- **Lo que ya se miró dentro del clon** (25/11/2026, con las cifras que copió el Admin desde «Mantenimiento» a las 4:35 y
  a las 5:07 p. m.):
  - La carga entra sin rechazo: las revisiones de las 4:26 y de las 4:56 p. m., 319 casos, sin ninguna falla anotada.
  - El disparador está instalado y corre cada 5 minutos (a las 5:04 p. m. la última vez que se miró). **La señal del
    disparador es correcta:** la manera de reconocerlo que usará el original funcionó con un disparador de verdad.
  - El cotejo con las hojas de verdad, dos veces: 140 cifras, las 140 cuadran ([cotejo_m1.md](cotejo_m1.md)).
  - **El tiempo de apertura no llega a la meta de 3 segundos.** Primera medida (versión 123): 4.8 segundos, 1.8 de
    ellos en el servidor. Con las portadas ya armadas (versión 124): 3.5, 3.8 y 3.9 segundos en tres portadas, con 0.7
    a 0.8 en el servidor. Los casi 3 segundos que quedan pasan fuera de la función del Centro de mando, en la llamada
    al WMS. Desde la versión 125 el texto de las cifras trae la medida de una llamada vacía, para saber cuánto es eso.
    Está como pregunta abierta.
  - **La copia del clon pasa la revisión del cierre** (la del 25/11/2026 a las 7:58 p. m., la primera con un nivel ya
    guardado): 12 hojas y ninguna con reparo. `WMS_Usuarios` trae «Nivel», va al final y no trae la clave.
    `WMS_Alertas` y `WMS_KPI_Diario` no vienen en la copia. Sí vienen `WMS_Diferencias` y `WMS_OC_Enlaces`, que no son
    del Centro de mando: el cierre las ignora desde ese mismo día.
- **El corte del 26/11/2026, dentro del clon: las dos pruebas pasaron.** Era lo último de M1 que solo se podía mirar
  allí. No salió ningún aviso, porque el latido no está encendido.

  | Hora | Qué se hizo o se vio |
  |---|---|
  | 11:59 a. m. | En la carpeta de publicación del clon: un tope que no deja escribir al cierre, y el archivo cambiado por su primera mitad (no es JSON) |
  | 12:04 p. m. | Primeras cifras del clon: «el archivo llegó roto (no se puede leer)». El clon se quedó con lo último bueno, la revisión de las 11:25 a. m. (la de las 11:55 no alcanzó a leerla). Dato de hace 38 minutos: todavía no es viejo |
  | 12:24 p. m. | La vuelta del cierre terminó «MANDO NO PUBLICÓ»: el paso del Centro de mando en 1 y los demás (carga, salud, reglas, mensaje y bot) en 0 |
  | 12:36 p. m. | Segundas cifras: dato de hace 70 minutos, marcado como viejo, y sigue el aviso del archivo roto. En pantalla, las dos bandas: «Datos de las 11:25 a. m.; el cierre no ha publicado desde entonces.» y «El último archivo no se cargó: el archivo llegó roto (no se puede leer). Se enseña lo último bueno.» Arriba: «Revisado a las 11:25 a. m.» |
  | 12:36 p. m. | Corte quitado: el archivo bueno de las 11:55 a. m., de vuelta, y el tope fuera |
  | 12:56 p. m. | El cierre volvió a publicar solo: revisión de las 12:55 p. m. (ejecución 4117), con el paso del Centro de mando en 0 |

  Las cuentas no se movieron entre las dos cifras (19 vencidos, 12 críticos vencidos, 210 de rezago): el clon enseñó
  siempre la misma revisión.
- **Lo que el corte dejó ver de paso: la portada tardó 18.5 y 13.3 segundos en abrir** (el servidor, 1.1 y 0.6). El
  25/11 eran 3.5 a 3.9. Las dos veces fue la primera apertura después de recargar la página.
  - **Medido sin recargar el mismo 26/11 (1:22 p. m.): 3.8, 4.1 y 4.9 segundos** en tres portadas seguidas (el
    servidor, 1.4, 0.8 y 1.2). La llamada vacía de ese momento: 3.3 segundos, con 0.4 en el servidor.
  - **La demora de 13 a 18 segundos es del arranque de la página del WMS recién recargada,** no de la portada: mientras
    la página pide sus datos de inicio, la primera portada espera su turno. Una portada cuesta el piso de cualquier
    llamada (unos 3 segundos) más lo que tarda el servidor (alrededor de 1).

## Preguntas abiertas

No las decido yo. Una por línea.

1. D4: quién es el dueño de cada área en cada almacén, y qué almacenes cubre cada Encargado de Sucursal (sigue pendiente
   del 24/11).
2. **El latido necesita tres cosas que no puedo poner yo:** el flujo de salud importado y activo en n8n, sus dos
   valores en el `.env` y a quién avisar (`destinatarios.json`). Después, `programar_latido.ps1` como administrador.
   Cuando esté encendido, la dirección quiere otro corte solo para ver el aviso.
3. **El repositorio:** su dirección y la firma de los commits (tres veces han llegado en blanco). Los nombres de pila
   se quedan en la historia (decidido el 26/11).
4. **La llamada vacía ya está medida** (26/11, tres veces): 3.7, 3.3 y 3.3 segundos de ida y vuelta, con 0.7, 0.8 y
   0.4 en el servidor. Es el piso de cualquier llamada al WMS del clon. **Y la portada, sin recargar la página, abre
   en 3.8 a 4.9 segundos** (26/11): los 13 a 18 segundos de ese día fueron del arranque de la página recién recargada.
   Lo que queda para decidir no es del Centro de mando: si se quiere bajar el piso de 3 segundos por llamada, o lo que
   tarda la página del WMS en arrancar, es trabajo sobre el WMS entero (`choques_fase0.md`, sección H).

Resueltas el 26/11: la valoración (prendida, con el costo del maestro) y el valor del inventario (el mismo costo).

## Decidido por la dirección el 30/11/2026: dueños, escalera y firmas (D4)

Llegó el 30/11/2026 por la tarde. **Reemplaza la escala de firmas del 24/11.** Aquí las personas van por su función o su
número de usuario; la lista con nombres se entregó aparte a la dirección y no vive en el repositorio.

**1. Dueños por área (101, 202 y 203)**

- Inventario (conteos y ajustes), Almacén (traslados) y Despacho (tránsito): el Encargado de Almacén de cada almacén.
- Los saldos de Inventario: el Coordinador de Operaciones. El Encargado de Almacén no ve esos casos.
- Logística (compras y recepciones): un responsable de Compras por almacén. El Coordinador de Operaciones les da
  seguimiento a los tres.
- Sistemas: el usuario 2, en los tres almacenes.
- Facturación: un responsable por sucursal. El usuario 2 les da seguimiento a las tres.
- «Seguimiento» es nuevo: quien lo tiene ve todos los casos de esa área en los tres almacenes, sin ser dueño. No cambia
  la escalera.

**2. Escalera de los vencidos**

- Dueño → Coordinador de Operaciones (los tres almacenes) → Encargado de Sucursal (uno por almacén) → Directiva.
- Facturación sube igual, al Coordinador.
- La Directiva no decide, solo recibe la información. Lo que se vence en el Encargado de Sucursal se queda con él,
  marcado, y la Directiva se entera.
- El Coordinador de BI sigue con patrones y muestras.
- Sin suplentes: si el dueño no está, el caso sigue su plazo y sube.

**3. Firmas**

- Toda diferencia de un almacén pasa primero por su Encargado de Almacén: visto bueno siempre, sea cual sea el monto,
  sin ver RD$.
- Hasta RD$ 5,000, basta con ese visto bueno.
- Más de RD$ 5,000: firma además el Encargado de Sucursal, sin tope. La Directiva ya no firma.
- Si el ajuste viene de un conteo del propio Encargado de Almacén: él lo ve, pero firma el Encargado de Sucursal, aunque
  sea de menos de RD$ 5,000.
- Un caso de saldos que termina en ajuste: el ajuste pasa por el Encargado de Almacén como cualquier otro, sin RD$.
- El Coordinador sigue sin firmar.
- La Directiva se entera de todo: un resumen semanal con todos los ajustes y casos, y un aviso inmediato de lo que pase
  de RD$ 25,000.

**4. Antes de usarla** (lo que pidió la dirección, y cómo quedó el 30/11; todo fue lectura)

| Lo pedido | Cómo quedó |
|---|---|
| Medir, con tres meses, cuántos ajustes al mes le llegarían al Encargado de Sucursal con RD$ 5,000 y con RD$ 25,000 | **Medido** (abajo) |
| Proponer los nombres desde «Usuarios y roles» del original, por rol y almacén | **Propuesto, a medias:** la hoja solo tiene tres roles (ADMIN, COMPRAS, ALMACEN) y no dice el puesto. Falta que la dirección confirme |
| Guardar la tabla por número de usuario | Así se guardará |
| Decir quién está inactivo, sin ese almacén, con otro nivel o es de los ADMIN de más | **Dicho:** 2 inactivos; ninguno sin su almacén; nadie tiene nivel en el original; 11 ADMIN de más |
| Decir si alguien no tiene usuario | **Facturación no tiene ninguno.** Compras tiene uno por almacén |
| Decir si alguien queda dos veces en una escalera | Pendiente de los nombres. A mirar: el usuario 2, si además fuera el Coordinador de Operaciones |
| Revisar qué dependía de que la Directiva firmara | **Revisado** (abajo). No se tocó nada |

**La medición (del 01/09 al 30/11/2026; el 101 con el 102):**

- Por documento de ajuste manual del SIC (clases 17, 18 y 19; el monto, como lo lleva el cierre): 72 ajustes; 21 pasan
  de RD$ 5,000 y 6 de RD$ 25,000.
- Al mes, al Encargado de Sucursal: con RD$ 5,000 → 101: 3.3, 202: 2.0, 203: 1.7. Con RD$ 25,000 → 1.7, 0.3 y 0.
- Por renglón de conteo que el WMS cerró «con ajuste» y con diferencia (al último costo del maestro): 199 renglones; 30
  pasan de RD$ 5,000 y 13 de RD$ 25,000. El 202 es el de más carga: 7.7 al mes con RD$ 5,000.
- Sin medir: los ajustes que vienen de un conteo del propio Encargado de Almacén (falta saber quién es).

**Qué dependía de que la Directiva firmara o decidiera (sin tocar):**

- **M1:** el cuadro «Quién firma qué» (tres tramos); la portada de la Directiva («Esperan tu decisión»); los «esperan a
  la Directiva» de las portadas del Encargado de Almacén, del Encargado de Sucursal y de «Repartir»; el texto «la firma va
  por monto: aquí solo verás si te toca».
- **El cierre:** los casos por tramo de monto con dos topes de firma (`mando.firma_topes`); lo que espera política
  «espera a la Directiva»; la revaloración («un caso con firma no cambia de valor»: con dos firmas hay que decir cuál);
  y el ajuste que «aprueba gerencia» del servicio de recepción, que está en pausa.
- **Este plan:** la escala de seis niveles y «Quién firma»; el último escalón de «Un caso vencido sube»; «Quien contó o
  recontó la línea no la firma»; «Pérdida confirmada lo pasa a la Directiva»; las 16 compras del 202 («una sola decisión
  de la Directiva»); «Lo que la Directiva no decide»; el plazo de la firma (2 días hábiles, y ahora son dos firmas).
- **Nuevo para el diseño de M2:** se firma el ajuste, no el caso (un caso de saldos es del Coordinador y su ajuste pasa
  por el Encargado de Almacén); y «seguimiento», que no existe en M1.

**Preguntas hechas a la dirección el 30/11:**

1. Los casos que esperan una decisión de política (hoy, las 16 compras del 202): ¿quién decide ahora?
2. «Pérdida confirmada»: ¿a quién pasa el caso?
3. ¿El Encargado de Almacén ve que, después de su visto bueno, firma el Encargado de Sucursal? (Verlo le dice que pasa
   de RD$ 5,000.)
4. ¿Qué firma congela el valor del caso? Propuesto: el visto bueno.
5. El plazo de cada firma: ¿2 días hábiles cada una?

**El repositorio (mismo día):** llegó su dirección; la firma de los commits, en blanco otra vez. Revisado todo lo que
subiría (196 commits, 1,222 versiones de 578 archivos): ningún `.env`, credencial ni copia de datos; ninguna clave real;
`.gitignore` deja fuera lo sensible. Pendiente en la historia: el nombre del servidor de n8n en versiones viejas de tres
documentos, que sale al reescribirla una vez, junto con la firma. Suben solo `main` y `login-wms`, por su nombre.
