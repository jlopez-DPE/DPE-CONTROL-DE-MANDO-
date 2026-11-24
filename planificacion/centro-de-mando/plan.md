# Centro de mando en el WMS (plan, 24/11/2026)

**Estado: borrador para el visto bueno. Nada programado.** Maqueta que se puede tocar: [maqueta.html](maqueta.html)
(las cuentas son las del cierre del 24/11 a las 12:08; los documentos, proveedores y cantidades de cada caso son de
ejemplo). Fotos: `maqueta_1_casos.png` a `maqueta_7_gerencia.png`.

## Lo que pidió el usuario

«Vamos a hacer un control de mando en el WMS; en él se incluirán muchas auditorías del bot, y ya el bot pasará solo a
ser de alertas y reparto de responsabilidades.» El contexto es el paquete `Handoff_CentroMando_WMS/` (del dueño del WMS,
23/11/2026) y el análisis de recepción del 09/10.

## En una línea

El cierre ya detecta: 26 reglas, una revisión cada 30 minutos. Lo que no pasa es que alguien se haga cargo.
**Hoy hay 302 casos por atender, 133 críticos vencidos y ninguno tiene responsable.** El Centro de mando es la
pantalla del WMS donde cada caso recibe dueño y se cierra. El bot solo avisa y reparte.

## Lo que trae el paquete, comprobado

| Lo que dice el paquete | Lo que encontré |
|---|---|
| El WMS original está abierto a cualquiera que tenga el enlace | **Cierto.** La página se sirve sin cuenta de Google: lo muestran las descargas que hice antes y después de cada subida. El clon no: está cerrado a su cuenta |
| 527 de 603 funciones del servidor se pueden llamar sin sesión, entre ellas la que ejecuta SQL contra el SIC | **Cierto.** Las conté y dan las mismas. Ninguna pantalla llama a `ejecutarConsultaSQL` (94 usos, todos del servidor): se puede cerrar sin romper nada. No lo probé contra producción |
| `getDbConfig` entrega la dirección del servicio del SIC | **Cierto, y es lo más serio:** quien ya la tenga puede consultar el SIC sin pasar por el WMS. Cerrar el WMS no basta; TI tiene que proteger ese servicio |
| El correo de ajustes del día nunca sale y el de packing sale vacío | **Cierto**, los dos: los nombres de los campos no coinciden |
| Hay que construir un motor que revise solo, guarde indicadores y abra casos | **El paquete no conoce el cierre ni el bot.** No menciona Telegram, n8n ni el cierre. Ese motor ya existe |
| No hay agenda, conteo a ciegas, recuento por otra persona, causa obligatoria ni aprobación por monto | **El paquete no conoce el servicio de recepción** (turnos y mini app). Eso ya está construido ahí, aunque no está en producción |

El paquete analizó solo el proyecto de Apps Script y su libro. Su diagnóstico del WMS es bueno. Su plan propone
construir de cero dos cosas que ya tenemos. De sus 10 detectores, 5 ya los calcula el cierre: ajuste del WMS sin
ajuste del SIC, recepción contra la compra, saldos y descuadres, sobreventa y despacho sin factura, y registros con
fecha de atrás. Los otros 5 (diferencia sin causa, pérdida escondida en ajustes repetidos, citas, recuento por vencer
y contador fuera de patrón) son nuevos y van después.

## Qué es el Centro de mando

Una pantalla nueva en «Análisis», debajo de Dashboard. Tres pestañas:

1. **Casos.** Tres tarjetas (por atender, vencidos, sin responsable), botones por tipo y una lista corta: qué pasó,
   almacén, hace cuánto está abierto y quién lo tiene. Al tocar un caso se abre su ventana.
2. **Mi día.** Lo de cada persona: sus casos, los conteos de su almacén con su plazo y, para quien aprueba, lo que
   espera su firma.
3. **Indicadores.** Los del paquete, por almacén, con su meta y su color. Cada día se guarda la foto para ver la
   tendencia.

**La ventana de un caso** tiene cuatro pasos:

1. **Detectado.** Lo pone el sistema.
2. **Responsable.** «Tomarlo» o, para el Admin, «Asignar a…». Por su tipo, cada caso ya trae a quién le toca.
3. **Qué se hizo.** Tres botones: «Ya se corrigió en el SIC» (pide el número del documento), «Mandar a contar» y
   «No es un problema» (pide el motivo; lo aprueba otra persona).
4. **Comprobado.** Nadie cierra a mano. La revisión siguiente comprueba el documento o deja de encontrar el problema,
   y entonces el caso se cierra. Si no cuadra, vuelve a la lista y dice por qué.

Desde la ventana se abre el reporte que ya existe para investigar (Auditoría de recepciones, Cómo se cerró cada
diferencia, Expediente del producto…). No se hacen reportes nuevos.

**Quién ve qué:**
- **Admin** (usuarios 1 y 2): todo, reparte y aprueba.
- **Encargado:** su almacén y su área, sin montos.
- **Gerencia:** todo, con montos, y lo que espera su decisión. Pérdida y «por cerrar» siempre van separadas.

## Las auditorías que entran

Son las del bot, con las palabras del reporte operativo. Cuentas del 24/11 a las 12:08:

| Botón | Lo que ve la persona | Regla | Casos | Críticos | Le toca a |
|---|---|---|---|---|---|
| Compras | Compra sin recepción en el WMS, Logística no confirmó, registrada antes de llegar, recepción cancelada con entrada | R04 | 101 | 54 | Logística y Compras |
| Conteos | Conteo con diferencia que no llegó al SIC, ajuste tardío, conteo abierto | R12 | 115 | 52 | Inventario |
| Existencias | La existencia no cuadra con el kardex; saldo negativo | R13, R08, R09 | 37 | 18 | Sistemas y Despacho |
| Ajustes | Ajuste manual que no se puede auditar, cruce de códigos que no cuadra | R10, R14 | 20 | 6 | Inventario |
| Despacho | Despacho sin factura, sobreventa, packing abierto con mercancía reservada | R05, R06 | 19 | 11 | Facturación y Despacho |
| Devoluciones | Devolución sin reingreso o con otra cantidad | R07 | 4 | 2 | Facturación |
| Traslados | Traslado sin recibir o recibido tarde | R02, R03 | 4 | 1 | Traslados |
| Otros | Préstamo sin saldar, registro con fecha de atrás, documento abierto | R11, R15, R01 | 2 | 1 | Inventario |

- Aparte, **16 casos esperan una decisión de gerencia** (compras del 202 y de Optimar).
- **204 de los 302 tienen más de 10 días hábiles.** El más viejo es del 02/10.
- Nacen unos **8 casos por día hábil**, 3 de ellos críticos.
- Las reglas de recepción por el servicio (R16 a R26) siguen en pausa. Entran cuando el cierre lea el servidor.
- El reparto por área es el de la etapa 8, que ya tenía visto bueno.

## Cómo viaja el dato

```text
SIC y WMS ─► Cierre (revisa cada 30 min) ─► archivo en Drive ─► WMS: Centro de mando
                  ▲        │                                        │ quién lo tiene y qué se hizo
                  │        └─► Bot: avisa y reparte                 ▼
                  └────────── copia del WMS a Drive (la de siempre, cada 10 min)
```

- **El cierre no escribe en las hojas de trabajo del WMS.** Deja un archivo en Drive y el WMS lo carga en hojas
  suyas. Es el mismo camino de la copia de cada 10 minutos, al revés. Sin túneles y sin servicios expuestos.
- **Lo que hace la gente se guarda en el WMS** y le llega al cierre con la copia de siempre. Con eso el cierre
  comprueba, cierra y le dice al bot a quién avisar.
- **Si la laptop está apagada,** la pantalla abre igual y dice de cuándo son los datos. Es lo que ya hace el Dashboard.
- **Toda función nueva nace con las reglas del paquete:** el usuario sale de la sesión y nunca del navegador, se
  escribe con candado y cada acción queda anotada.

**Hojas nuevas**, con los nombres del paquete para que sea un solo plan:

| Hoja | Qué guarda | Quién la escribe | ¿Sale en la copia a Drive? |
|---|---|---|---|
| `WMS_Alertas` | Lo que detectó el cierre: un renglón por caso | El WMS, al cargar el archivo | No: es salida del cierre |
| `WMS_KPI_Diario` | La foto diaria de cada indicador | El WMS, al cargar el archivo | No |
| `WMS_Casos` | Responsable, qué se hizo, motivo, aprobación | El WMS, con lo que hace la gente | Sí, declarada en el cierre |
| `WMS_Auditoria` | Quién hizo qué y cuándo. Solo se agrega | El WMS | Sí, declarada en el cierre |
| `WMS_Mando_Areas` | A quién le toca cada área en cada almacén | Solo el Admin | Sí, declarada en el cierre |

Cada hoja nueva se excluye o se declara en el cierre **en el mismo cambio**, con su banco. El 23/11 una hoja sin
declarar dejó al cierre 19 horas sin datos del WMS.

## El bot: solo avisa y reparte

| Aviso | Cuándo | A quién |
|---|---|---|
| Tu lista | Cada mañana | A cada responsable: «Inventario 203 · 12 casos · 4 críticos · el más viejo: 9 días» |
| Nuevo crítico | Al nacer | Al que le toca por área y almacén |
| Vence mañana | Un día antes del plazo | Al responsable |
| Sin atender | Al vencer | Al Admin, para repartir |

- Cada aviso lleva un botón que abre el caso en el WMS.
- A lo más 4 avisos por persona al día. Lo demás espera en la lista de mañana.
- El bot deja de mandar las listas largas y los menús de auditorías. Los PDF del final del día siguen igual.
- Se enciende con una semana de marcha blanca: todo le llega solo al Admin.
- Los textos se enseñan antes de encenderlos.

## El orden

| Etapa | Qué queda funcionando | Estimado |
|---|---|---|
| **A · Cerrar la puerta** | Nadie consulta el SIC ni saca datos del WMS sin sesión. Primera tanda: las 7 funciones más peligrosas. Después, el resto de la Fase 0 del paquete | 3 días la primera tanda; 2 semanas el resto |
| **M1 · Ver** | La pantalla con los casos y los indicadores, solo para mirar | 1 semana |
| **M2 · Dueño y cierre** | Tomar, asignar, decir qué se hizo; el cierre comprueba y cierra; «Mi día» | 2 semanas |
| **M3 · El bot avisa y reparte** | Los cuatro avisos, con marcha blanca | 1 semana, más lo de n8n |
| **M4 · Indicadores y gerencia** | Indicadores con meta e historia; las decisiones de gerencia | 1 a 2 semanas |
| **Después** | Lo demás del paquete: conteo confiable, agenda, cíclicos automáticos y Transportación | Se planifica aparte |

- A y M1 pueden ir a la vez: A toca el WMS que ya existe; M1 es una pantalla nueva y un archivo del cierre.
- Todo se prueba en el clon. Al original solo con «súbelo al original».
- Cada etapa: maqueta o textos primero, pruebas en verde, commit.
- Los estimados son de trabajo; no cuentan la espera de pruebas ni de decisiones.

## Lo que cambio del paquete, y por qué

1. **El motor no se reescribe en Apps Script.** Ya existe, con 42 bancos de prueba. Pasar 26 reglas a Apps Script
   tomaría meses y chocaría con el tope de 6 minutos: el propio paquete anota consultas de 45 a 198 segundos.
2. **La pantalla se adelanta.** El paquete la deja para febrero–marzo porque primero construye el motor. Como el
   motor ya está, puede salir en diciembre.
3. **Las acciones del caso van en el WMS, no en Telegram.** Es lo aprobado en la etapa 8, cambiado de lugar.
4. **Lo de recepción (Fases 1 y 3 del paquete) se decide aparte.** Ya hay un servicio que hace conteo a ciegas,
   recuento por otra persona, motivos, aprobación y turnos. Hay que elegir un solo camino.
5. **Transportación** queda como la plantea el paquete. Sus indicadores y avisos caerán en este mismo Centro de mando.

## Riesgos

- **La laptop.** La detección depende de ella hasta que el cierre se mude al servidor. La pantalla siempre dice la
  hora del dato y avisa si es viejo.
- **302 casos de golpe abruman.** Si el bot se enciende sin más, salen 133 avisos de «vencido» el primer día.
- **La cuenta que ejecuta el WMS original** tiene que poder leer la carpeta donde el cierre deja el archivo. Se
  prueba primero en el clon.
- **Dos manos en el mismo código.** El paquete invita a clonar el proyecto y programar. Si alguien más sube, se pisan
  los cambios.
- **Más pasos para el personal.** Por eso el tope de avisos y la lista corta.
- **El servicio del SIC.** Su protección es de TI. Sin eso, cerrar el WMS deja la puerta de atrás abierta.

## Decisiones que necesito

| # | Decisión | Lo que recomiendo |
|---|---|---|
| D1 | ¿Dónde se calculan las auditorías? | En el cierre, como hoy, y se publican al WMS |
| D2 | ¿Qué va primero? | A y M1 a la vez |
| D3 | ¿Quién reparte y quién ve montos? | Reparten los usuarios 1 y 2; encargados sin montos; gerencia con montos |
| D4 | ¿Quién es el responsable de cada área en cada almacén? | Necesito la lista: Logística, Compras, Inventario, Facturación, Despacho, Traslados y Sistemas, por 101, 202 y 203 |
| D5 | ¿Qué se hace con los 204 casos de más de 10 días? | Entran a la lista, pero se reparten en una sola tanda con plazo propio y no disparan avisos de vencido |
| D6 | ¿Quién publica en el original? El paquete dice que el dueño del proyecto | Seguir como hasta hoy: publico yo cuando digas «súbelo al original», con el dueño enterado |
| D7 | ¿Alguien más va a programar sobre el WMS con este paquete? | Que todo cambio pase por un solo camino (el clon y la subida de siempre) |
| D8 | Plazos y montos de aprobación: hay dos propuestas (etapa 8 y paquete) | Los del paquete: asignar en 48 h, resolver en 7 días; hasta RD$ 5,000 el supervisor, hasta RD$ 25,000 el gerente de operaciones, más de eso gerencia. Los valida gerencia |
| D9 | Recepción: ¿por el WMS, como dice el paquete, o por el servicio? | No hace falta hoy. Antes de la Fase 1 |

## Lo que no entra en este plan

- Reescribir reportes: los 31 quedan como están; el caso abre el que le sirve.
- Escribir en el SIC: nunca.
- Citas de proveedores, conteo a ciegas en el WMS, cíclicos automáticos y Transportación: después, cada uno con su plan.
